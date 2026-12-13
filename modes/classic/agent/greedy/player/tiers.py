"""玩家难度分层。

站在魔女一侧看：难度越高，玩家越强、回合数越少。

* **地狱**：新 AI（残局才赌 XXY，对搜索魔女正好打到理论界 V），不遗忘；
* **困难**：新 AI 去掉 XXY 优化——XXY 全开、排回 XYXY 之后 XYXZ 之前，
  不遗忘；
* **休闲 / 简单 / 普通**：和困难同样的策略，只是加不同强度的遗忘
  （``a`` 越大、``b`` 越大，记得越久）。休闲用 ``b = 0``（立刻忘，只剩前
  ``a`` 个槽），实战里等价于“只靠记得的一两张牌硬配”。

单次配对的难度只靠遗忘分档（``new`` / ``old_xxy`` 不起作用）：固定
``a = 2``（只有最早的两条记忆受保护），``b`` 取 2 / 3 / 4 / 6 —— 五尺寸
（n=4/8/12/16/22）平均 11.51 / 11.03 / 10.75 / 10.26，不遗忘的地狱 9.20
（正好是理论界 ``(n+1)//2 + 3`` 在五个尺寸上的平均，见 README 的 single 表）。
"""
from dataclasses import dataclass

from .forgetting import make_curve
from .full import FullClearGreedy, HardFullGreedy
from .single import SinglePairGreedy


@dataclass(frozen=True)
# 作用：保存玩家策略及遗忘参数。
# 输入：name 名称；policy 策略名称；a 永久记忆槽数；b 必遗忘年龄；k 曲线形状；forget 遗忘开关
# 输出：PlayerTier 实例。
class PlayerTier:
    name: str
    policy: str          # "new" 新 AI / "old_xxy" 去掉 XXY 优化
    a: int               # 前 a 个记忆槽永不遗忘
    b: int
    k: float
    forget: bool = True


FULL_PLAYER_TIERS = (
    PlayerTier("休闲", "old_xxy", 2, 2, 1.2),
    PlayerTier("简单", "old_xxy", 2, 3, 1.2),
    PlayerTier("普通", "old_xxy", 2, 4, 1.2),
    PlayerTier("困难", "old_xxy", 0, 12, 1.2, forget=False),
    PlayerTier("地狱", "new", 0, 12, 1.2, forget=False),
)

SINGLE_PLAYER_TIERS = (
    PlayerTier("休闲", "old_xxy", 2, 2, 1.2),
    PlayerTier("简单", "old_xxy", 2, 3, 1.2),
    PlayerTier("普通", "old_xxy", 2, 4, 1.2),
    PlayerTier("困难", "old_xxy", 2, 6, 1.2),
    PlayerTier("地狱", "new", 10 ** 9, 12, 1.2, forget=False),
)

PLAYER_TIERS = {
    "full": FULL_PLAYER_TIERS,
    "single": SINGLE_PLAYER_TIERS,
}


# 作用：取某个模式的难度分层。
# 输入：mode 游戏模式
# 输出：该模式的难度配置元组。
def player_tiers(mode):
    try:
        return PLAYER_TIERS[mode]
    except KeyError:
        raise ValueError(f"未知模式：{mode}") from None


# 单次配对只有一套 case 规则（``new`` / ``old_xxy`` 只影响完全配对）， 难度分层只靠遗忘强度分档。
# 作用：按难度造一个玩家 agent。
# 输入：tier 难度配置；n 卡牌对数；seed 随机种子；mode 游戏模式
# 输出：玩家 agent 实例。
def make_player_agent(tier, n, seed=None, mode="full"):
    if mode == "single":
        agent_class = SinglePairGreedy
    else:
        agent_class = (FullClearGreedy if tier.policy == "new"
                       else HardFullGreedy)
    curve = (None if not tier.forget
             else make_curve(tier.a, tier.b, tier.k, 2 * n))
    return agent_class(n, seed=seed, forget_probability=curve)
