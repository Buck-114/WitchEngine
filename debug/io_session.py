"""Small UI-free adapter used by the all-mode I/O debug panel."""
import json

from modes.protocol import Command
from modes.registry import FACTORIES, create_session
from modes.session import COMMANDS


# 作用：以 JSON 命令驱动无界面玩法会话并保留交互历史。
# 输入：mode 玩法标识；options 构造参数字典。
# 输出：调试会话对象。
class PureIODebugSession:
    # 作用：创建指定玩法的无界面会话。
    # 输入：mode 玩法标识；options 构造参数字典。
    # 输出：无。
    def __init__(self, mode='classic', options=None):
        self.mode = mode
        self.options = dict(options or {})
        if 'seed' not in self.options:
            self.options['seed'] = 0
        self.session = create_session(mode, **self.options)
        self.history = []

    # 作用：解析并校验 JSON 对象文本。
    # 输入：text JSON 文本；label 错误信息中的字段名。
    # 输出：解析后的字典；非对象时抛出 ValueError。
    @staticmethod
    def parse_object(text, label):
        value = json.loads(text or '{}')
        if not isinstance(value, dict):
            raise ValueError(f'{label} must be a JSON object')
        return value

    # 作用：从 JSON 构造参数创建调试会话。
    # 输入：cls 会话类；mode 玩法标识；text JSON 参数文本。
    # 输出：PureIODebugSession 实例。
    @classmethod
    def create_from_json(cls, mode, text):
        return cls(mode, cls.parse_object(text, 'constructor options'))

    # 作用：获取玩法会话的状态快照。
    # 输入：debug 是否包含仅供本地调试的隐藏状态。
    # 输出：状态字典。
    def snapshot(self, debug=False):
        return self.session.snapshot(debug=debug)

    # 作用：列出当前玩法支持的命令类型。
    # 输入：无。
    # 输出：命令名元组。
    def supported_commands(self):
        if hasattr(self.session.game, 'handle'):
            return ('tick', 'fire', 'guard_down', 'guard_up',
                    'ultimate', 'restart')
        return tuple(sorted(
            kind for kind in COMMANDS
            if callable(getattr(self.session.game, kind, None))))

    # 作用：解析并执行单条 JSON 命令，同时记录交互历史。
    # 输入：text 命令 JSON 文本。
    # 输出：包含结果和状态快照的字典。
    def dispatch_json(self, text):
        raw = json.loads(text)
        command = Command.from_dict(raw)
        result = self.session.dispatch(command)
        if hasattr(result, 'to_dict'):
            output = result.to_dict()
        else:
            output = {'value': result, 'events': [],
                      'snapshot': self.session.snapshot()}
        self.history.append({'command': command.to_dict(), 'result': output})
        return output

    # 作用：将当前快照序列化为格式化 JSON。
    # 输入：debug 是否包含隐藏调试状态。
    # 输出：JSON 字符串。
    def snapshot_json(self, debug=False):
        return json.dumps(self.snapshot(debug=debug), ensure_ascii=False,
                          indent=2, default=_json_default)

    # 作用：将命令及执行结果历史序列化为 JSON。
    # 输入：无。
    # 输出：JSON 字符串。
    def history_json(self):
        return json.dumps(self.history, ensure_ascii=False, indent=2,
                          default=_json_default)


# 作用：转换标准 JSON 编码器不支持的集合类型。
# 输入：value 待转换对象。
# 输出：集合的列表形式；不支持时抛出 TypeError。
def _json_default(value):
    if isinstance(value, (set, frozenset, tuple)):
        return list(value)
    raise TypeError(f'not JSON serializable: {type(value).__name__}')


__all__ = ['FACTORIES', 'PureIODebugSession']
