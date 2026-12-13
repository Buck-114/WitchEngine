"""经典模式评测机：棋盘、判定、端口与对局循环。

``ports`` 会引用 ``modes.classic.agent``，而 agent 又要引用
``modes.classic.judge.info_state``。为了让两边都能正常导入，这里只做**惰性**
导出：真正用到端口时再 import，包初始化阶段不拉 ``ports``。
"""
from .judge import Board, IllegalInput, Judge
from .loop import run_game

__all__ = [
    "Board",
    "IllegalInput",
    "Judge",
    "PlayerPort",
    "WitchPort",
    "create_player",
    "create_witch",
    "run_game",
]


# 作用：惰性导出端口对象，避免包初始化时的循环导入。
# 输入：name 公开对象名称。
# 输出：对应端口对象；未知名称抛 AttributeError。
def __getattr__(name):
    if name in ("PlayerPort", "WitchPort", "create_player", "create_witch"):
        from . import ports
        return getattr(ports, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
