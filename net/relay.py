"""房间中继：MQTT（公共 broker）或进程内回环（测试 / 单机演示）。

消息都是小 JSON 字典，带一个 ``t`` 字段表示类型、一个 ``from`` 字段表示
发送方。双方各自订阅同一个房间主题，收到自己的消息就丢掉。

``Relay.take(types)`` 只取指定类型的消息、其余原样留在队列里——握手消息和
对局消息共用一条通道，靠这个分流。
"""
import json
import queue
import random
import threading
import time
import uuid

DEFAULT_BROKER = "broker.hivemq.com"
DEFAULT_PORT = 8883
TOPIC_ROOT = "witchgame/v1"
ROOM_LENGTH = 6
ROOM_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
RECV_TIMEOUT = 0.0


# 作用：生成一个 6 位房间码（去掉容易看混的字符）。
# 输出：字符串。
# 输入：无。
def new_room_code():
    return "".join(random.choice(ROOM_ALPHABET)
                   for _ in range(ROOM_LENGTH))


# 作用：把房间码规范成大写（输入框里小写也能进）。
# 输入：code 房间码。
# 输出：字符串。
def normalize_code(code):
    return "".join(char for char in str(code).upper()
                   if char in ROOM_ALPHABET)


# 作用：消息通道基类：收件箱 + 按类型取消息。
# 输入：无。
# 输出：_RelayBase实例。
class _RelayBase:
    # 作用：初始化消息来源标识、收件箱和互斥锁。
    # 输入：无。
    # 输出：无。
    def __init__(self):
        self.me = uuid.uuid4().hex[:8]
        self._inbox = queue.Queue()
        self._lock = threading.Lock()

    # 作用：把一条消息放进收件箱（由网络线程或对端调用）。
    # 输入：消息（message）。
    # 输出：无（返回 None）。
    def _push(self, message):
        if message.get("from") == self.me:
            return
        with self._lock:
            self._inbox.put(message)

    # 作用：取一条指定类型的消息；没有就返回 None。
    # 输入：types 类型集合；timeout 最多等多久（秒）。
    # 输出：dict 或 None。
    def take(self, types, timeout=RECV_TIMEOUT):
        types = tuple(types)
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            with self._lock:
                pending = []
                found = None
                while True:
                    try:
                        message = self._inbox.get_nowait()
                    except queue.Empty:
                        break
                    if found is None and message.get("t") in types:
                        found = message
                    else:
                        pending.append(message)
                for message in pending:
                    self._inbox.put(message)
            if found is not None:
                return found
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.01)

    # 作用：取任意一条消息（调试 / 测试用）。
    # 输入：timeout（timeout）。
    # 输出：对应操作的结果；无显式结果时为 None。
    def try_recv(self, timeout=RECV_TIMEOUT):
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            try:
                return self._inbox.get(timeout=0.0)
            except queue.Empty:
                if time.monotonic() >= deadline:
                    return None
                time.sleep(0.01)

    # 作用：关闭中继；基类无资源需要释放。
    # 输入：无。
    # 输出：无。
    def close(self):
        pass


# 作用：定义Relay对象及其状态。
# 输入：code（code）、broker（broker）、port（port）、timeout（timeout）。
# 输出：Relay实例。
class Relay(_RelayBase):
    """公共 MQTT broker 上的一个房间。"""

    # 作用：连上 broker 并订阅房间主题。
    # 输入：code 房间码；broker / port broker 地址；timeout 连接超时。
    # 输出：无（初始化对象状态）。
    def __init__(self, code, broker=DEFAULT_BROKER, port=DEFAULT_PORT,
                 timeout=15.0):
        super().__init__()
        try:
            import paho.mqtt.client as mqtt
        except ImportError as error:
            raise RuntimeError(
                "联机需要 paho-mqtt：python -m pip install paho-mqtt"
            ) from error
        self.code = normalize_code(code)
        self.topic = f"{TOPIC_ROOT}/{self.code}"
        self.connected = False
        version = getattr(mqtt, "CallbackAPIVersion", None)
        if version is not None:
            self._client = mqtt.Client(
                version.VERSION2, client_id=self.me,
                protocol=mqtt.MQTTv311)
        else:
            self._client = mqtt.Client(
                client_id=self.me, protocol=mqtt.MQTTv311)
        self._client.tls_set()
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message
        self._client.connect(broker, port, keepalive=30)
        self._client.subscribe(self.topic, qos=1)
        self._client.loop_start()
        deadline = time.monotonic() + timeout
        while not self.connected and time.monotonic() < deadline:
            time.sleep(0.02)

    # 作用：连接成功回调（paho 1.x / 2.x 参数不同，统一吞掉）。
    # 输入：*_args（*_args）。
    # 输出：无（返回 None）。
    def _on_connect(self, *_args):
        self.connected = True

    # 作用：收到消息回调。
    # 输入：_client（_client）、_userdata（_userdata）、消息（message）。
    # 输出：无（返回 None）。
    def _on_message(self, _client, _userdata, message):
        try:
            data = json.loads(message.payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return
        if isinstance(data, dict):
            self._push(data)

    # 作用：发一条消息（自动带上 ``from``）。
    # 输入：payload 键值对，至少含 t。
    # 输出：无（返回 None）。
    def send(self, **payload):
        payload["from"] = self.me
        self._client.publish(self.topic, json.dumps(payload), qos=1)

    # 作用：停止 MQTT 网络循环并断开连接。
    # 输入：无。
    # 输出：无。
    def close(self):
        try:
            self._client.loop_stop()
            self._client.disconnect()
        except Exception:
            pass


# 作用：定义LoopbackHub对象及其状态。
# 输入：无。
# 输出：LoopbackHub实例。
class LoopbackHub:
    """进程内回环：一对 relay 互发消息，用于测试和同机双开演示。"""

    # 作用：创建用于本地互通的中继集线器。
    # 输入：无。
    # 输出：无。
    def __init__(self):
        self.links = []

    # 作用：接入一个新的端。
    # 输出：LoopbackRelay。
    # 输入：无。
    def connect(self):
        relay = LoopbackRelay(self)
        self.links.append(relay)
        return relay


# 作用：定义LoopbackRelay对象及其状态。
# 输入：本地中继集线器（hub）。
# 输出：LoopbackRelay实例。
class LoopbackRelay(_RelayBase):
    """不联网的 relay：send 直接把消息塞进对端的收件箱。"""

    # 作用：初始化绑定到本地集线器的中继端点。
    # 输入：hub 所属 LoopbackHub。
    # 输出：无。
    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.code = "LOOP"

    # 作用：把消息发送给集线器中的其他端点。
    # 输入：payload 消息字段，至少包含类型 t。
    # 输出：无。
    def send(self, **payload):
        payload["from"] = self.me
        for other in list(self.hub.links):
            if other is not self:
                other._push(dict(payload))
