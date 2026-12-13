"""把引擎两侧的端口换成网络代理。

玩家端：``MainGame`` 的 ``witch`` 换成 ``RemoteWitchPort``——发 ``pick``、
收 ``arrays``。
魔女端：``WitchGame`` 的 ``player`` 换成 ``RemotePlayerPort``——收 ``pick``、
发 ``arrays``。

两边都**不阻塞**：拿不到就返回 ``None``，由场景的“等待对手”相位下一帧
继续问。判定机仍然在两边各自跑，收到数组就用 ``judge.submit`` 校验——
不同步会当场抛错。

房间里有多个玩家时，端口消息会带上 ``to``（对手 mid）和 ``match``（这一场
的 id），只收自己这一场的，避免串台。构造时既可以传 relay（旧用法 / 测试），
也可以直接传 ``NetSession``。
"""


# 作用：保存远端玩家可见的牌值与配对状态镜像。
# 输入：size 牌位数量。
# 输出：镜像对象。
class MirrorAgent:
    """玩家端只读镜像：给 ``MainGame`` 提供 values / active()。"""

    # 作用：初始化牌值和配对数组。
    # 输入：size 牌位数量。
    # 输出：无。
    def __init__(self, size):
        self.size = size
        self.values = [0] * (size + 1)
        self.par = [0] * (size + 1)

    # 作用：列出镜像中尚未移除的牌位。
    # 输入：无。
    # 输出：活动牌位列表。
    def active(self):
        return [position for position in range(1, self.size + 1)
                if self.par[position] != -1]

    # 作用：判断牌位是否全部移除。
    # 输入：无。
    # 输出：布尔值。
    def finished(self):
        return not self.active()


# 作用：从“relay 或 session”里拆出通道和会话。
# 输出：(relay, session 或 None)。
# 输入：relay 或会话来源（source）。
def _split(source):
    if hasattr(source, "relay") and hasattr(source, "my_mid"):
        return source.relay, source
    return source, None


# 作用：这条消息是不是我这一场的。
# 输入：session（session）、消息（message）。
# 输出：布尔结果。
def _addressed(session, message):
    if session is None:
        return True
    return session._mine(message)


# 作用：定义RemoteWitchPort对象及其状态。
# 输入：relay 或会话来源（source）、牌位数（size）、玩法或模式（mode）。
# 输出：RemoteWitchPort实例。
class RemoteWitchPort:
    """玩家端的魔女端口：请求发出去，数组收回来。"""

    # 作用：初始化玩家侧远程魔女端口。
    # 输入：source relay 或联机会话；size 牌位数；mode 配对模式。
    # 输出：无。
    def __init__(self, source, size, mode="full"):
        self.relay, self.session = _split(source)
        self.size = size
        self.mode = mode
        self.agent = MirrorAgent(size)
        self._pick_sent = None

    # 作用：给对手发消息（房间模式带上目标和对局 id）。
    # 输入：**payload（**payload）。
    # 输出：无（返回 None）。
    def _send(self, **payload):
        session = self.session
        if session is not None:
            if session.match_peer is not None:
                payload.setdefault("to", session.match_peer)
            if session.match_id is not None:
                payload["match"] = session.match_id
        self.relay.send(**payload)

    # 作用：回合头：等对手推来的开局数组。
    # 输出：(values, par) 或 None（还没到）。
    # 输入：无。
    def open_turn(self):
        return self._take_arrays()

    # 作用：玩家选位：把位置发给对手，等它换完牌后的数组。
    # 输入：position 位置。
    # 输出：(values, par) 或 None。
    def after_pick(self, position):
        if self._pick_sent != position:
            self._send(t="pick", pos=position)
            self._pick_sent = position
        arrays = self._take_arrays()
        if arrays is not None:
            self._pick_sent = None
        return arrays

    # 作用：回合结束：本地镜像也把配成的一对划掉（和本地魔女一致）。
    # 输入：verdict 判定；pair 两张位置。
    # 输出：无（返回 None）。
    def close_turn(self, verdict, pair):
        if self.mode != "full" or not verdict:
            return
        first, second = pair
        for position in (first, second):
            partner = self.agent.par[position]
            if partner not in (0, -1, position):
                self.agent.par[partner] = partner
            self.agent.values[position] = -1
            self.agent.par[position] = -1

    # 作用：判断牌位是否全部移除。
    # 输入：无。
    # 输出：布尔值。
    def finished(self):
        return self.agent.finished()

    # 作用：从收件箱里取一条发给我的 arrays。
    # 输出：(values, par) 或 None。
    # 输入：无。
    def _take_arrays(self):
        while True:
            message = self.relay.take(("arrays",))
            if message is None:
                return None
            if not _addressed(self.session, message):
                continue
            values = list(message.get("values") or [])
            par = list(message.get("par") or [])
            if len(values) == self.size + 1:
                self.agent.values = values
            if len(par) == self.size + 1:
                self.agent.par = par
            return self.agent.values, self.agent.par


# 作用：定义RemotePlayerPort对象及其状态。
# 输入：relay 或会话来源（source）、牌位数（size）。
# 输出：RemotePlayerPort实例。
class RemotePlayerPort:
    """魔女端的玩家端口：接对手的 pick，把换完牌的数组推回去。"""

    # 作用：初始化魔女侧远程玩家端口。
    # 输入：source relay 或联机会话；size 牌位数。
    # 输出：无。
    def __init__(self, source, size):
        self.relay, self.session = _split(source)
        self.size = size
        self.last_verdict = None

    # 作用：给对手发消息（房间模式带上目标和对局 id）。
    # 输入：**payload（**payload）。
    # 输出：无（返回 None）。
    def _send(self, **payload):
        session = self.session
        if session is not None:
            if session.match_peer is not None:
                payload.setdefault("to", session.match_peer)
            if session.match_id is not None:
                payload["match"] = session.match_id
        self.relay.send(**payload)

    # 作用：接对手的第一张 / 第二张。
    # 输出：位置或 None（还没来）。
    # 输入：无。
    def first(self):
        return self._take_pick()

    # 作用：接收对手发送的下一张选位。
    # 输入：无。
    # 输出：位置编号或 None（消息尚未到达）。
    def second(self):
        return self._take_pick()

    # 作用：人类玩家的记忆在它自己那边，这里啥也不用做。
    # 输入：value（value）。
    # 输出：无（返回 None）。
    def observe(self, value):
        self.last_verdict = None

    # 作用：判定也由对方自己算，这里只留个记录。
    # 输入：本回合判定（verdict）。
    # 输出：无（返回 None）。
    def result(self, verdict):
        self.last_verdict = bool(verdict)

    # 作用：把魔女当前的数组推给玩家端。
    # 输入：values 牌值；par 配对状态。
    # 输出：无（返回 None）。
    def push_arrays(self, values, par):
        self._send(t="arrays", values=list(values), par=list(par))

    # 作用：取一条发给我的 pick。
    # 输出：位置或 None。
    # 输入：无。
    def _take_pick(self):
        while True:
            message = self.relay.take(("pick",))
            if message is None:
                return None
            if not _addressed(self.session, message):
                continue
            position = message.get("pos")
            if isinstance(position, int):
                return position
