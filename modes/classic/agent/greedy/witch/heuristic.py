"""评估 + 有限展开的魔女：每步“和场上一张合法牌对换”，挑最拖的那个。

魔女的行为只有一个动作：玩家点了位置 ``p``，她可以选一张合法的牌 ``q``
与 ``p`` 对换（也可以不换）。合法的 ``q`` 只看 ``par``：确定牌不能动，
配对组只能组内换，第二张时第一张和它的组被冻结——所以一步至多 ``2n``
个目标。

对每个目标（含“不换”）展开到“玩家第二张 → 魔女第二张 → 结算”，叶子上用
线性打分 ``h(状态)``，按 ``max_q min_a2 max_r2`` 挑目标；``depth`` 控制
展开几个回合（1 = 只展开本回合）。这个型号不做回合末的随机换牌。

打分权重来自精确最小最大的最小二乘拟合：
完全配对用 n=4..9 的 V（`analysis/heuristic_witch.py` 已删，结论固化在
``WEIGHTS_FULL``）；单次配对用 n=2..6 的精确 V（``fit_single.py`` 可重新
拟合并写回 ``WEIGHTS_SINGLE``）。特征是计数类，所以外推到更大的 n 仍然准。

难度旋钮：``top_k``（前 k 名随机）、``blunder``（完全乱走的概率）、
``temperature``（softmax 采样温度）。0 表示关闭。
"""
import math

from modes.classic.judge.info_state import (
    first_actions,
    first_reveals,
    mid_state,
    resolve,
    second_actions,
    second_reveals,
    state_from_board,
    unknown_values,
)

from .base import WitchAgent
from .single import WEIGHTS_SINGLE, features_single

# 完全配对的打分（用贪心对局反推：见 fit_score.py）：
# [常数, 确定牌数, 组数, 未知牌数, 成对确定, 挨确定牌的组]
WEIGHTS_FULL = (-0.532, 0.213, 1.489, 1.184, 0.575, 0.106)


# 作用：完全配对的打分特征（与牌值标签无关）。
# 输入：state 玩家信息状态
# 输出：六项浮点特征元组。
def features(state):
    alive, dets, edges = state
    leftover = unknown_values(alive, dets, edges)
    det_values = set(dets)
    twins = sum(1 for value in det_values if dets.count(value) >= 2)
    touching = sum(1 for first, second in edges
                   if first in det_values or second in det_values)
    return (1.0, float(len(dets)), float(len(edges)),
            float(sum(leftover.values())), float(twins), float(touching))


# 作用：每次玩家选一张，魔女在场上找一张合法牌与它对换（也可以不换）。
# 输入：size 卡牌总数；seed 随机种子；mode 游戏模式；top_k 高分候选数；weights 评估权重；depth 搜索深度；blunder 失误概率；temperature 采样温度
# 输出：HeuristicWitch 实例。
class HeuristicWitch(WitchAgent):
    """每次玩家选一张，魔女在场上找一张合法牌与它对换（也可以不换）。

    对换目标 ≤ ``2n`` 个；每个目标展开 ``depth`` 回合（玩家第二张 → 魔女
    第二张 → 打分），按最坏情况挑。``depth = 1`` 就是只展开本回合。

    这个型号**不做回合末的随机换牌**（``swap_probability = 0``）：换牌本身
    就是它的动作，回合末再随机换两张只会把刚算好的结果弄乱。休闲 / 简单
    那种“只换牌、不搜索”的行为就是基类 ``WitchAgent``，见 ``tiers.py``。

    难度旋钮（都作用在 ``_pick_top``，0 表示关闭）：
    ``top_k`` 前 k 名随机、``blunder`` 完全乱走的概率、``temperature`` 按
    softmax 采样（温度越高越随机）。
    """

    # 作用：初始化实例状态及配置。
    # 输入：size 卡牌总数；seed 随机种子；mode 游戏模式；top_k 高分候选数；weights 评估权重；depth 搜索深度；blunder 失误概率；temperature 采样温度
    # 输出：无。
    def __init__(self, size, seed=None, mode="full", top_k=1,
                 weights=None, depth=1, blunder=0.0, temperature=0.0):
        super().__init__(size, 0.0, seed, mode)
        if weights is None:
            weights = (WEIGHTS_FULL if mode == "full"
                       else WEIGHTS_SINGLE)
        self.weights = tuple(weights)
        self.top_k = max(1, int(top_k))
        self.depth = max(1, int(depth))
        self.blunder = min(1.0, max(0.0, float(blunder)))
        self.temperature = max(0.0, float(temperature))
        # 本回合展开的统计（time / nodes 只看这一个决策）。
        self.nodes = 0
        self._cache = {}
        self._turn_state = None
        self._first_action = None
        self._first_value = None

    # 作用：玩家选位后：第一张 / 第二张分别选值（由基类的 after_pick 调）。
    # 输入：position 卡牌位置
    # 输出：无。
    def _on_pick(self, position):
        if not self.picks:
            self.choose_first(position)
            return
        first = self.picks[0]
        self.choose_second(position, self.values[first], first)

    # 作用：以线性特征权重评估信息状态。
    # 输入：state 玩家信息状态
    # 输出：状态分数，越大对魔女越有利。
    def score(self, state):
        vector = (features(state) if self.mode == "full"
                  else features_single(state))
        return sum(weight * value
                   for weight, value in zip(self.weights, vector))

    # 剩余回合 = 1（本回合）+ 子树值；本回合内所有候选同 +1， 所以 depth=1 时和“直接用 h(叶子)”的排序完全一致。
    # 作用：回合结算后的分数（None = 玩家配成，0 分）。
    # 输入：following 结算后状态；depth 搜索深度
    # 输出：本回合加后续状态的估值；终局为 0。
    def _leaf(self, following, depth):
        self.nodes += 1
        if following is None:
            return 0.0
        return 1.0 + self._value(following, depth - 1)

    # 深层展开跑在玩家信息状态上（没有位置），所以“对换哪一张”在这 一层自然折成“揭示哪个值”——同揭示值的不同目标本来就没有区别。
    # 作用：状态值：玩家先选（最小化），魔女选揭示值（最大化），递归展开。
    # 输入：state 玩家信息状态；depth 搜索深度
    # 输出：分数（越大对魔女越有利）。
    def _value(self, state, depth):
        if depth <= 0:
            self.nodes += 1
            return self.score(state)
        key = (state, depth)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        best = None
        for action in first_actions(state):
            worst = None
            for revealed in first_reveals(state, action):
                mid = mid_state(state, action, revealed)
                value = None
                for second in second_actions(mid):
                    candidate = None
                    for answer in second_reveals(mid, second):
                        score = self._leaf(
                            resolve(mid, second, answer, self.mode), depth)
                        candidate = (score if candidate is None
                                     else max(candidate, score))
                    value = (candidate if value is None
                             else min(value, candidate))
                worst = value if worst is None else max(worst, value)
            best = worst if best is None else min(best, worst)
        if best is None:
            # 场上没有可选动作：完全配对里已经清空，剩余回合 0。
            best = 0.0
        self._cache[key] = best
        return best

    # 作用：将位置转换为未知、确定或配对组动作。
    # 输入：position 卡牌位置
    # 输出：(动作类型, 牌值或配对值键)。
    def _action_of(self, position):
        partner = self.par[position]
        if partner == 0:
            return ("unk", None)
        if partner == position:
            return ("det", self.values[position])
        first, second = self.values[position], self.values[partner]
        return ("grp", (min(first, second), max(first, second)))

    # 作用：一个候选揭示值在本回合能拿到的分数（魔女最大化）。
    # 输入：mid 半回合状态；second_action 次张动作
    # 输出：第二张动作下魔女可获得的最高估值。
    def _turn_score(self, mid, second_action):
        best = None
        for revealed in second_reveals(mid, second_action):
            score = self._leaf(resolve(mid, second_action, revealed,
                                       self.mode), self.depth)
            if best is None or score > best:
                best = score
        return best

    # ``blunder`` 先按概率完全乱走；否则 ``temperature`` > 0 时按 softmax(分数/温度) 采样；否则在“分数最高的前 top_k 名”里随机。 同分候选先打乱再稳定排序，进入前 k 名的机会均等——否则 tuple 排序会按揭示值大小截断，k=2/3 的难度差里会混进“总翻大牌”的偏置。
    # 作用：在候选里挑一个（难度旋钮都在这）。
    # 输入：scored 分数与载荷列表
    # 输出：选中的候选载荷。
    def _pick_top(self, scored):
        if self.blunder > 0 and self.rng.random() < self.blunder:
            return scored[self.rng.randrange(len(scored))][1]
        if self.temperature > 0:
            best = max(score for score, _ in scored)
            weights = [math.exp((score - best) / self.temperature)
                       for score, _ in scored]
            total = sum(weights)
            point = self.rng.random() * total
            for (_, payload), weight in zip(scored, weights):
                point -= weight
                if point <= 0:
                    return payload
            return scored[-1][1]
        pool = list(scored)
        self.rng.shuffle(pool)
        pool.sort(key=lambda item: item[0], reverse=True)
        pool = pool[:self.top_k]
        return pool[self.rng.randrange(len(pool))][1]

    # 确定牌的值不可变；第一张和它的组在第二张时冻结；组只能组内换。
    # 作用：这次能把 position 跟哪些位置对换（None = 不换）。
    # 输入：position 卡牌位置；frozen 冻结位置
    # 输出：合法目标列表，包含表示不换的 None。
    def _swap_targets(self, position, frozen=()):
        partner = self.par[position]
        if partner == position:
            return [None]
        if partner in (0, -1):
            return [None] + [
                other for other in self.active()
                if other != position and self.par[other] == 0
                and other not in frozen
            ]
        if partner in frozen or position in frozen:
            return [None]
        return [None, partner]

    # 作用：对换后落在 position 上的值（不换就是原来的值）。
    # 输入：position 卡牌位置；target 换牌目标，None 表示不换
    # 输出：对换后选中位置的牌值。
    def _revealed_value(self, position, target):
        if target is None:
            return self.values[position]
        return self.values[target]

    # 作用：把“对换目标”折成“候选揭示值”列表，按值升序（与旧枚举一致）。
    # 输入：position 卡牌位置；frozen 冻结位置
    # 输出：[(揭示值, 目标)]；同值的多个目标只保留第一个。
    def _value_targets(self, position, frozen=()):
        chosen = {}
        for target in self._swap_targets(position, frozen):
            revealed = self._revealed_value(position, target)
            if revealed not in chosen:
                chosen[revealed] = target
        return [(revealed, chosen[revealed]) for revealed in sorted(chosen)]

    # 第一张：max_r1 min_a2 max_r2 h —— 魔女选揭示值（max），玩家第二张按
    # 最坏情况（min），魔女第二张再取最拖的（max）。
    # 作用：选择首张揭示值并执行合法对换。
    # 输入：position 卡牌位置
    # 输出：合法对换后选中位置的揭示牌值。
    def choose_first(self, position):
        state = state_from_board(self.values, self.par, self.removed)
        action = self._action_of(position)
        self._turn_state = state
        self._first_action = action
        self.nodes = 0
        self._cache = {}
        scored = []
        for revealed, target in self._value_targets(position):
            mid = mid_state(state, action, revealed)
            options = second_actions(mid)
            # 玩家选让她分最低的第二张，魔女在之后选最拖的揭示值。
            value = min(self._turn_score(mid, second) for second in options)
            scored.append((value, (revealed, target)))
        revealed, target = self._pick_top(scored)
        self._first_value = revealed
        self._swap(position, target)
        return self.values[position]

    # 第二张：玩家的位置已经定了，只对魔女的揭示值取 max。
    # 作用：保护首张及其搭档后选择次张揭示值。
    # 输入：position 卡牌位置；first_value 首张牌值；first_position 首张位置
    # 输出：合法对换后选中位置的揭示牌值。
    def choose_second(self, position, first_value, first_position):
        mid = mid_state(self._turn_state, self._first_action, first_value)
        action = (("det", self.values[position])
                  if self.par[position] == first_position
                  else self._action_of(position))
        frozen = {first_position}
        partner = self.par[first_position]
        if partner not in (0, -1, first_position):
            frozen.add(partner)
        self.nodes = 0
        self._cache = {}
        scored = []
        for revealed, target in self._value_targets(position, frozen):
            score = self._leaf(resolve(mid, action, revealed, self.mode),
                               self.depth)
            scored.append((score, (revealed, target)))
        revealed, target = self._pick_top(scored)
        self._swap(position, target)
        return self.values[position]
