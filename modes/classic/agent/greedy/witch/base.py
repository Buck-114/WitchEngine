"""魔女共用的基本操作：val + par 数组、回合流程、对换。

所有魔女**只能改牌的位置**，而且只有两种改法（``_swap``）：

1. 给出数组时：把玩家选定的那张牌跟场上另一张合法牌对换（一次一张）；
2. 回合结束时：把玩家这一回合选的两张牌对换（由 ``swap_probability`` 决定
   换不换）。

``WitchAgent`` 自己就是“只换牌”的 plain 型号（休闲 / 简单档）；
``HeuristicWitch`` 在 ``_on_pick`` 里接上评估搜索。
"""
import random


# 作用：魔女基类：持有 val + par 数组与公共状态操作。
# 输入：size 卡牌总数；swap_probability 回合末换牌概率；seed 随机种子；mode 游戏模式
# 输出：WitchAgent 实例。
class WitchAgent:
    """只按 ``swap_probability`` 在回合末换两张牌；改牌一律走 ``_swap``。"""

    # 作用：初始化实例状态及配置。
    # 输入：size 卡牌总数；swap_probability 回合末换牌概率；seed 随机种子；mode 游戏模式
    # 输出：无。
    def __init__(self, size, swap_probability=0.0, seed=None, mode="full"):
        self.size = size
        self.n = size // 2
        self.swap_probability = swap_probability
        self.mode = mode
        self.rng = random.Random(seed)
        deck = [value for value in range(1, self.n + 1) for _ in range(2)]
        random.Random(0 if seed is None else seed).shuffle(deck)
        self.values = [0] + deck
        self.par = [0] * (size + 1)
        self.removed = set()
        self.picks = []

    # 作用：复制当前牌值和配对数组。
    # 输入：无。
    # 输出：(牌值列表副本, 配对列表副本)。
    def board(self):
        return list(self.values), list(self.par)

    # 作用：列出尚未移除的位置。
    # 输入：无。
    # 输出：尚未移除的位置列表。
    def active(self):
        return [p for p in range(1, self.size + 1)
                if p not in self.removed]

    # 作用：查询场上是否清空。
    # 输入：无。
    # 输出：是否已清空场上卡牌。
    def finished(self):
        return not self.active()

    # 所有型号都只通过这里改值；``None`` 表示“不换”。
    # 作用：魔女唯一的改牌动作：把两张牌的值对换。
    # 输入：first 首个位置；second 次个位置或次张标记
    # 输出：无。
    def _swap(self, first, second):
        if first is None or second is None or first == second:
            return
        self.values[first], self.values[second] = (
            self.values[second], self.values[first])

    # 作用：接收换牌类效果命令。 协议：``("s", "swap", a, b)``；标识符 ``s`` 后才看操作码。
    # 输入：code 效果命令
    # 输出：无。
    def apply_effect(self, code):
        if not code or code[0] != "s":
            raise ValueError(f"未知效果标识：{code!r}")
        if len(code) < 2:
            raise ValueError("效果命令缺少操作码")
        if code[1] == "swap":
            if len(code) != 4:
                raise ValueError(f"swap 需要两个位置：{code!r}")
            self.swap_positions(code[2], code[3])
            return
        raise ValueError(f"未知效果操作码：{code[1]!r}")

    # 作用：交换两张未取走牌的位置。
    # 输入：first 首个位置；second 次个位置或次张标记
    # 输出：无。
    def swap_positions(self, first, second):
        if first == second:
            raise ValueError("不能交换同一个位置")
        for position in (first, second):
            if position in self.removed:
                raise ValueError(f"位置 {position} 已取走")
        self._swap(first, second)

    # 作用：回合头交数组。
    # 输入：无。
    # 输出：(牌值列表, 配对列表)。
    def open_turn(self):
        self.picks = []
        return self.board()

    # 作用：玩家选位后交数组：先让子类改牌，再记下这一张。
    # 输入：position 卡牌位置
    # 输出：(牌值列表, 配对列表)。
    def after_pick(self, position):
        self._on_pick(position)
        self.picks.append(position)
        return self.board()

    # 子类钩子：玩家选了 position 之后怎么改数组（plain 型号什么都不做）。
    # 作用：提供选位后的改牌钩子，基类不修改数组。
    # 输入：position 卡牌位置
    # 输出：无。
    def _on_pick(self, position):
        return None

    # 完全配对配成后把两张取走（-1）；单次配对配成即结束，牌不动， 和评测机的数组保持一致。
    # 作用：结算本回合（状态更新 + 换牌）。
    # 输入：verdict 配对判定；pair 本回合两张位置
    # 输出：无。
    def close_turn(self, verdict, pair):
        first, second = pair
        if verdict == 1:
            if self.mode == "single":
                return
            for position in (first, second):
                partner = self.par[position]
                if partner not in (0, -1, position):
                    self.par[partner] = partner
                self.values[position] = -1
                self.par[position] = -1
                self.removed.add(position)
            return
        for position in (first, second):
            partner = self.par[position]
            if partner not in (0, -1, position):
                self.par[partner] = partner
        self.par[first] = second
        self.par[second] = first
        if self.rng.random() < self.swap_probability:
            self._swap(first, second)
