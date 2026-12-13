"""玩家贪心：完全配对与单次配对。"""
from .forgetting import MemorySlots, make_curve, release, touch
from .full import FullClearGreedy, HardFullGreedy
from .single import SinglePairGreedy
from .tiers import (
    FULL_PLAYER_TIERS,
    PLAYER_TIERS,
    SINGLE_PLAYER_TIERS,
    PlayerTier,
    player_tiers,
)

__all__ = [
    "FULL_PLAYER_TIERS",
    "FullClearGreedy",
    "HardFullGreedy",
    "MemorySlots",
    "PLAYER_TIERS",
    "PlayerTier",
    "SINGLE_PLAYER_TIERS",
    "SinglePairGreedy",
    "make_curve",
    "make_player",
    "player_tiers",
    "release",
    "touch",
]


# 作用：按完整参数造玩家（配对类型 / 新旧 / 遗忘全在这里传）。
# 输入：n 卡牌对数；mode 游戏模式；new 新版策略开关；forget 遗忘开关；a 永久记忆槽数；b 必遗忘年龄；k 曲线形状；seed 随机种子；forget_probability 遗忘概率函数
# 输出：玩家 agent 实例。
def make_player(n, mode="full", new=True, forget=False, a=2, b=2, k=1.2,
                seed=0, forget_probability=None):
    agent_class = FullClearGreedy if mode == "full" else SinglePairGreedy
    return agent_class(n, seed=seed, new=new, forget=forget, a=a, b=b, k=k,
                       forget_probability=forget_probability)
