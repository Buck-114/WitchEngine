"""主游戏常量：窗口、可选规模、观察时间、难度。

难度直接映射到新引擎的魔女档位（``WITCH_DIFFICULTIES``）：休闲 / 简单是
plain 型号（只在回合末按概率换牌），普通 / 困难 / 地狱是 search 型号
（评估搜索 + 犯错率 blunder）。
"""
from modes.classic.agent.greedy.witch import WITCH_DIFFICULTIES

FPS = 60
DEFAULT_W, DEFAULT_H = 1440, 900

# 可选卡牌对数与观察时间（秒）。
N_CHOICES = (2, 3, 4, 5, 6, 7, 8, 9, 12, 15, 18, 20, 22)
OBS_TIMES = (0.1, 0.3, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0)

# 魔女模式的可选反应时间（秒）。
REACTION_TIMES = (1, 2, 3, 5, 10, 20, 30)

# 联机的反应时间档位：在上面基础上翻倍（双方通用）。
NET_REACTION_TIMES = tuple(value * 2 for value in REACTION_TIMES)

# 难度名（按 WITCH_DIFFICULTIES 的顺序）。
DIFFICULTY_NAMES = tuple(difficulty.name
                         for difficulty in WITCH_DIFFICULTIES)
