"""魔女：只换牌的 plain 型号 + 评估搜索型号。"""
from .base import WitchAgent
from .heuristic import HeuristicWitch
from .tiers import (
    WITCH_DIFFICULTIES,
    WITCH_DIFFICULTY_BY_NAME,
    WitchDifficulty,
)


# 作用：按参数创建魔女实例。
# 输入：size 卡牌总数；swap_probability 回合末换牌概率；seed 随机种子；mode 游戏模式；weights 评估权重；kind 代理类型；top_k 高分候选数；depth 搜索深度；blunder 失误概率；temperature 采样温度
# 输出：WitchAgent 实例。
def create_witch_agent(size, swap_probability=0.0, seed=None, mode="full",
                       weights=None, kind="plain", top_k=1, depth=1,
                       blunder=0.0, temperature=0.0):
    if kind == "search":
        return HeuristicWitch(size, seed=seed, mode=mode, top_k=top_k,
                              weights=weights, depth=depth,
                              blunder=blunder, temperature=temperature)
    if mode not in ("full", "single"):
        raise ValueError(f"mode 必须是 full / single：{mode}")
    return WitchAgent(size, swap_probability, seed, mode)


# 作用：按完整参数造魔女（n / 模式 / 是否评估搜索 / 换牌概率 / 前 k 名 / 展开回合数 / 难度旋钮）。
# 输入：n 卡牌对数；mode 游戏模式；search 搜索开关；p_swap 回合末换牌概率；top_k 高分候选数；seed 随机种子；weights 评估权重；depth 搜索深度；blunder 失误概率；temperature 采样温度
# 输出：WitchAgent 实例。
def make_witch(n, mode="full", search=True, p_swap=0.5, top_k=1, seed=0,
               weights=None, depth=1, blunder=0.0, temperature=0.0):
    size = 2 * n
    if search:
        return HeuristicWitch(size, seed=seed, mode=mode, top_k=top_k,
                              weights=weights, depth=depth,
                              blunder=blunder, temperature=temperature)
    return create_witch_agent(size, p_swap, seed, mode=mode)


__all__ = [
    "HeuristicWitch",
    "WITCH_DIFFICULTIES",
    "WITCH_DIFFICULTY_BY_NAME",
    "WitchAgent",
    "WitchDifficulty",
    "create_witch_agent",
    "make_witch",
]
