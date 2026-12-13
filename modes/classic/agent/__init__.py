"""可插到端口上的 agent：贪心（现在）、手操占位、AI（后续）。

玩家侧实现 ``choose_first / choose_second / observe / end_turn``；
魔女侧实现 ``open_turn / after_pick / close_turn / finished``。
"""
from .greedy import FullClearGreedy, HardFullGreedy, SinglePairGreedy
from .greedy.witch import WitchAgent
from .manual import ManualInputRequired, ManualPlayer, ManualWitch

__all__ = [
    "FullClearGreedy",
    "HardFullGreedy",
    "ManualInputRequired",
    "ManualPlayer",
    "ManualWitch",
    "SinglePairGreedy",
    "WitchAgent",
]
