"""UI-independent commands and results shared by mode runners and adapters."""
from dataclasses import dataclass, field
from typing import Any


# 作用：表示传给玩法会话的命令及其参数。
# 输入：kind 命令类型；payload 命令参数字典。
# 输出：不可变命令对象。
@dataclass(frozen=True)
class Command:
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)

    # 作用：校验并解析命令字典。
    # 输入：data 含字符串 kind 和可选 payload 的字典。
    # 输出：Command 对象；格式错误时抛出 ValueError。
    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or not isinstance(data.get('kind'), str):
            raise ValueError('command requires a string kind')
        payload = data.get('payload', {})
        if not isinstance(payload, dict):
            raise ValueError('command payload must be an object')
        return cls(data['kind'], dict(payload))

    # 作用：将协议对象编码为可序列化字典。
    # 输入：无。
    # 输出：包含协议字段的字典。
    def to_dict(self):
        return {'kind': self.kind, 'payload': dict(self.payload)}


# 作用：表示玩法状态变化产生的事件。
# 输入：kind 事件类型；payload 事件数据。
# 输出：不可变事件对象。
@dataclass(frozen=True)
class Event:
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)

    # 作用：将协议对象编码为可序列化字典。
    # 输入：无。
    # 输出：包含协议字段的字典。
    def to_dict(self):
        return {'kind': self.kind, 'payload': dict(self.payload)}


# 作用：封装命令执行结果、事件和状态快照。
# 输入：value 命令返回值；events 事件序列；snapshot 执行后状态。
# 输出：不可变状态转换对象。
@dataclass(frozen=True)
class Transition:
    value: Any
    events: tuple[Event, ...]
    snapshot: dict[str, Any]

    # 作用：将协议对象编码为可序列化字典。
    # 输入：无。
    # 输出：包含协议字段的字典。
    def to_dict(self):
        return {'value': self.value,
                'events': [event.to_dict() for event in self.events],
                'snapshot': self.snapshot}
