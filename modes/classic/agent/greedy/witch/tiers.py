"""魔女难度分档。

难度是站在玩家一侧看的：难度越高，魔女越会拖。

两个型号：

* **plain**（休闲 / 简单）：只做回合末的换牌，按 ``swap_probability`` 把
  玩家刚翻的两张随机对换——没有评估搜索。
* **search**（普通 / 困难 / 地狱）：每步枚举合法对换、展开评估，按
  max-min 挑最拖的；它**不做回合末换牌**，难度靠“犯错率” ``blunder``：
  按这个概率直接乱走一步，其余时候取最优。

档位（对不遗忘玩家的实测均值，n=8/12 两档，括号里是 full/single）：

    ======  ==============  ==============  ==================
    档位    型号            旋钮            均值（full / single）
    ======  ==============  ==============  ==================
    休闲    plain           swap 0.0        13.95 / 3.81
    简单    plain           swap 0.5        14.78 / 3.88
    普通    search          blunder 0.50    16.66 / 4.59
    困难    search          blunder 0.20    17.92 / 5.65
    地狱    search          blunder 0.00    19.00 / 7.00
    ======  ==============  ==============  ==================

``blunder`` 是单调、连续的旋钮；``top_k``（前 k 名随机）和 ``temperature``
（softmax 温度）也能调，但 top_k 跳变大、temperature 要很大才起作用。
"""
from dataclasses import dataclass


@dataclass(frozen=True)
# 作用：保存魔女类型及随机决策参数。
# 输入：name 名称；kind 代理类型；swap_probability 回合末换牌概率；top_k 高分候选数；blunder 失误概率；temperature 采样温度
# 输出：WitchDifficulty 实例。
class WitchDifficulty:
    name: str
    kind: str                    # "plain" 只换牌 / "search" 评估搜索
    swap_probability: float = 0.0
    top_k: int = 1
    blunder: float = 0.0         # search 型号：完全乱走的概率
    temperature: float = 0.0     # search 型号：softmax 采样温度


WITCH_DIFFICULTIES = (
    WitchDifficulty("休闲", "plain", 0.0),
    WitchDifficulty("简单", "plain", 0.5),
    WitchDifficulty("普通", "search", blunder=0.50),
    WitchDifficulty("困难", "search", blunder=0.20),
    WitchDifficulty("地狱", "search"),
)

WITCH_DIFFICULTY_BY_NAME = {
    difficulty.name: difficulty for difficulty in WITCH_DIFFICULTIES
}
