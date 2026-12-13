"""命运对战：玩家侧记忆（U / P / D）。

具体实现是共享的 ``game.card_memory.CardMemory``；这里保留 ``FateMemory``
这个名字给命运模块和测试用。辅助记忆开启后，画面直接照着这份记忆标注。
"""
from modes.memory import CardMemory

FateMemory = CardMemory

__all__ = ["FateMemory"]
