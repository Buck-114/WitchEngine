"""单次配对模式的贪心：一个回合只有一个循环，两次输出在同一条 if/else 链上。

``choose_first`` / ``choose_second`` 只是端口的两根线，真正的决策全在
``_play_turn`` 这个生成器里：一次 yield 一张牌，中间收到第一张的揭示值。

    第一张（按执行顺序，先满足的先走）：
        ① XX    两张已确定的同值牌 ............ 直接配掉
        ② XXY   一张确定 X + 一组含 X 的组 .... 翻那一组的一张
        ③ XYXZ  两组共享一个值 X .............. 翻其中一组的一张
        ④ 探索1 以上都不成立 .................. 没定位的牌 → 组员 → 随便

    第二张（case 的接法就是下面这条链，命中就配成，落空才往后走）：
        XChosenX ：首张 X，场上有同值确定牌（必配）
        XChosenXY：首张 X，X 的副本在某个 (X, Y) 组里
        探索2    ：再翻一张没定位的牌（没有就任意牌）

完全配对的模板里那些 XXY 优化（``xxy_unknown_limit`` 残局开关、
``xxy_before_xyxz`` 顺序开关、``_xxy_rank`` 选组排序、``require_xxy_copy``
兜底）这里一个都不带：单次配对只按“先 XXY 后 XYXZ”的固定顺序，候选里随机挑。

``pending_case`` 只用于调试 / 展示：

    {"case": "XX",      "first": p, "second": q, "positions": (p, q)}
    {"case": "XXY",     "first": copy, "value": v, "determined": d,
                        "partner": p, "positions": (d, copy, p)}
    {"case": "XYXZ",    "first": p1, "shared": v, "second": p3,
                        "positions": (p1, p2, p3, p4)}
    {"case": "XCHOSEN", "first": p, "copy": c, "positions": (p, c)}
    {"case": "EXPLORE", "first": p, "positions": ()}

界：每回合翻两张没定位的牌。n 为偶数时最差 n/2 回合把所有值翻一遍，
之后每一步都能接上 XChosenX / XChosenXY，最坏 n/2 + 3；n 为奇数时最差
(n+1)/2 回合，此时必有一个值的两张都被翻到（两组共享该值），随后进入
XYXZ 收尾，最坏 (n+1)/2 + 3。合起来界是 ``(n + 1) // 2 + 3``。
"""
from .base import PlayerGreedyBase
from .forgetting import make_curve


# 作用：单次配对模式的贪心。
# 输入：pair_count 卡牌对数；seed 随机种子；new 新版策略开关；forget 遗忘开关；a 永久记忆槽数；b 必遗忘年龄；k 曲线形状；forget_probability 遗忘概率函数
# 输出：SinglePairGreedy 实例。
class SinglePairGreedy(PlayerGreedyBase):
    """配成一对即结束；记住位置和值，失败回合更新配对图。

    参数同 ``FullClearGreedy``（``new`` 在单次配对里没有区别，接受但忽略）。
    """

    mode = "single"

    # 作用：初始化实例状态及配置。
    # 输入：pair_count 卡牌对数；seed 随机种子；new 新版策略开关；forget 遗忘开关；a 永久记忆槽数；b 必遗忘年龄；k 曲线形状；forget_probability 遗忘概率函数
    # 输出：无。
    def __init__(self, pair_count, seed=None, new=None, forget=False,
                 a=2, b=2, k=1.2, forget_probability=None):
        if forget_probability is None and forget:
            forget_probability = make_curve(a, b, k, 2 * pair_count)
        super().__init__(pair_count, seed=seed,
                         forget_probability=forget_probability)

    # ``pair_map == 0`` 不够——残局自动补全配对图后，剩下两张会被记成 “成组但不知道值”，它们的值同样要从头翻。
    # 作用：还没定位的牌（值不知道）：没翻过，或者只知道它和搭档成组。
    # 输入：active_positions 场上位置；excluded_positions 排除位置
    # 输出：选中位置；无候选时为 None。
    def _next_unseen_position(self, active_positions, excluded_positions=()):
        excluded_set = set(excluded_positions)
        unseen_positions = [
            position for position in active_positions
            if position not in excluded_set
            and position not in self.known_values
        ]
        if not unseen_positions:
            return None
        return self._pick(unseen_positions)

    # 作用：任意一张还能翻的牌。
    # 输入：active_positions 场上位置；excluded_positions 排除位置
    # 输出：选中位置；无候选时为 None。
    def _next_other_position(self, active_positions, excluded_positions=()):
        excluded_set = set(excluded_positions)
        free_positions = [
            position for position in active_positions
            if position not in excluded_set
            and position not in self.known_values
        ]
        if free_positions:
            return self._pick(free_positions)
        other_positions = [
            position for position in active_positions
            if position not in excluded_set
        ]
        return self._pick(other_positions) if other_positions else None

    # 只看组的值对、不看组里哪张是哪个值——魔女随时可以在组内换牌。
    # 作用：两张牌值都已知的组：[(位置, 搭档, {值, 值})]。
    # 输入：active_positions 场上位置
    # 输出：已知配对组的位置、搭档和牌值信息列表。
    def _known_groups(self, active_positions):
        groups = []
        seen_positions = set()
        for position in active_positions:
            partner_position = self.pair_map[position]
            if (partner_position in (0, position)
                    or partner_position not in active_positions
                    or position in seen_positions):
                continue
            values = self._get_group_values(position, partner_position)
            if len(values) != 2:
                continue
            groups.append((position, partner_position, values))
            seen_positions.add(position)
            seen_positions.add(partner_position)
        return groups

    # 作用：按值归类“确定位置”。
    # 输入：active_positions 场上位置
    # 输出：牌值到确定位置列表的映射。
    def _determined_positions_by_value(self, active_positions):
        positions_by_value = {}
        for position in self._find_determined_positions(active_positions):
            positions_by_value.setdefault(
                self.known_values[position], []).append(position)
        return positions_by_value

    # 确定位置的牌值不可变，翻到它一定配成。
    # 作用：找场上同值的“已确定”牌。
    # 输入：active_positions 场上位置；excluded_positions 排除位置；value 牌值或待设置值
    # 输出：同值确定牌位置；不存在时为 None。
    def _determined_copy(self, active_positions, excluded_positions, value):
        excluded_set = set(excluded_positions)
        candidates = [
            position for position in active_positions
            if position not in excluded_set
            and self.pair_map[position] == position
            and self.known_values.get(position) == value
        ]
        return self._pick(candidates) if candidates else None

    # 作用：找“值对里含 value”的组，返回其中一张的位置。
    # 输入：active_positions 场上位置；excluded_positions 排除位置；value 牌值或待设置值
    # 输出：含目标值组中的位置；不存在时为 None。
    def _group_with_value(self, active_positions, excluded_positions, value):
        excluded_set = set(excluded_positions)
        candidates = []
        for first_position, second_position, values in self._known_groups(
                active_positions):
            if (first_position in excluded_set
                    or second_position in excluded_set):
                continue
            if value in values:
                candidates.append(first_position)
        return self._pick(candidates) if candidates else None

    # 作用：① XX —— 两张已确定的同值牌，直接配掉。
    # 输入：active_positions 场上位置
    # 输出：XX 决策字典；无候选时为 None。
    def _case_xx(self, active_positions):
        options = []
        for positions in self._determined_positions_by_value(
                active_positions).values():
            if len(positions) >= 2:
                options.append((positions[0], positions[1]))
        if not options:
            return None
        first, second = self._pick(options)
        return {"case": "XX", "first": first, "second": second,
                "positions": (first, second)}

    # 组里两个值都已有确定牌时，翻哪张都能接上确定牌，必配。
    # 作用：② XXY —— 一张确定 X + 一组含 X 的组。
    # 输入：active_positions 场上位置
    # 输出：XXY 决策字典；无候选时为 None。
    def _case_xxy(self, active_positions):
        determined_by_value = self._determined_positions_by_value(
            active_positions)
        options = []
        for first_position, partner_position, values in self._known_groups(
                active_positions):
            for value in sorted(values):
                for determined_position in determined_by_value.get(
                        value, ()):
                    options.append((first_position, partner_position,
                                    value, determined_position))
        if not options:
            return None
        first, partner, value, determined = self._pick(options)
        return {"case": "XXY", "first": first, "value": value,
                "determined": determined, "partner": partner,
                "positions": (determined, first, partner)}

    # 作用：③ XYXZ —— 两组共享一个值 X。
    # 输入：active_positions 场上位置
    # 输出：XYXZ 决策字典；无候选时为 None。
    def _case_xyxz(self, active_positions):
        groups = self._known_groups(active_positions)
        options = []
        for index in range(len(groups)):
            first_position, first_partner, first_values = groups[index]
            for other in range(index + 1, len(groups)):
                third_position, fourth_position, second_values = groups[other]
                shared_values = first_values & second_values
                if len(shared_values) != 1:
                    continue
                options.append((next(iter(shared_values)),
                                first_position, first_partner,
                                third_position, fourth_position))
        if not options:
            return None
        (shared_value, first_position, first_partner,
         third_position, fourth_position) = self._pick(options)
        return {"case": "XYXZ", "first": first_position,
                "shared": shared_value, "second": third_position,
                "positions": (first_position, first_partner,
                              third_position, fourth_position)}

    # 作用：④ 探索1 —— 没定位的牌 → 组员 → 随便。
    # 输入：active_positions 场上位置
    # 输出：探索决策字典；无牌可翻时抛 RuntimeError。
    def _case_explore(self, active_positions):
        position = self._next_unseen_position(active_positions)
        if position is None:
            # 全场的值都已知：翻一个组员，把这个组拆成确定牌。
            group_positions = [
                position for position in active_positions
                if self.pair_map[position] not in (0, position)
            ]
            if group_positions:
                position = self._pick(group_positions)
            elif active_positions:
                position = self._pick(active_positions)
        if position is None:
            raise RuntimeError("没有可翻的牌")
        return {"case": "EXPLORE", "first": position, "positions": ()}

    # 作用：端口：交出第一张，并把整个回合挂到 self._turn 上。
    # 输入：active_positions 场上位置；step 已结束回合数
    # 输出：首张选定位置。
    def choose_first(self, active_positions, step):
        self.turn_step = step
        self.protected.clear()
        self._turn = self._play_turn(active_positions)
        return next(self._turn)

    # 作用：端口：把第一张的揭示值送回回合循环，取出第二张。
    # 输入：active_positions 场上位置；first_position 首张位置；first_value 首张牌值
    # 输出：次张选定位置。
    def choose_second(self, active_positions, first_position, first_value):
        turn, self._turn = self._turn, None
        if turn is None:
            raise RuntimeError("本回合还没有翻第一张")
        try:
            second = turn.send(first_value)
        finally:
            turn.close()
        return second

    # 作用：本回合的完整决策：yield 第一张；收到揭示值后再 yield 第二张。
    # 输入：active_positions 场上位置
    # 输出：生成器：依次产出两张位置，首张产出后接收揭示值。
    def _play_turn(self, active_positions):
        if (plan := self._case_xx(active_positions)) is not None:
            self._begin(plan)
            yield plan["first"]
            yield plan["second"]
            return

        # ② XXY → ③ XYXZ → ④ 探索1
        if (plan := self._case_xxy(active_positions)) is not None:
            self._begin(plan)
            value = yield plan["first"]
        elif (plan := self._case_xyxz(active_positions)) is not None:
            self._begin(plan)
            value = yield plan["first"]
        else:
            plan = self._case_explore(active_positions)
            self._begin(plan)
            value = yield plan["first"]

        # 第一张的搭档在本回合里已经解体：它会变成“确定”，翻它等于把这一组
        # 重做一遍，先排除。
        first_position = plan["first"]
        excluded = self._blocked(first_position)

        # XChosenX：首张 X，场上有同值的确定牌 → 翻它，必配。
        match_position = self._determined_copy(
            active_positions, excluded, value)
        if match_position is not None:
            yield match_position
            return

        # XChosenXY：首张 X，它的副本在某个 (X, Y) 组里 → 翻那一组的一张。
        copy_position = self._group_with_value(
            active_positions, excluded, value)
        if copy_position is not None:
            self.pending_case = {
                "case": "XCHOSEN", "first": first_position,
                "copy": copy_position,
                "positions": (first_position, copy_position)}
            self._protect_positions(self.pending_case["positions"])
            yield copy_position
            return

        # 探索2：再翻一张没定位的牌；没有就任意牌。
        next_position = self._next_unseen_position(
            active_positions, excluded)
        if next_position is not None:
            yield next_position
            return
        next_position = self._next_other_position(
            active_positions, excluded)
        if next_position is None:
            raise RuntimeError("没有可翻的第二张牌")
        yield next_position

    # 作用：记下本回合计划，并保护它涉及的位置（含搭档）。
    # 输入：plan 回合决策方案
    # 输出：无。
    def _begin(self, plan):
        self.pending_case = plan
        self._protect_positions(plan["positions"])

    # 作用：第一张和它的搭档都不能再翻。
    # 输入：first_position 首张位置
    # 输出：首张及其仍成组搭档的位置元组。
    def _blocked(self, first_position):
        partner_position = self.pair_map[first_position]
        if partner_position in (0, -1, first_position):
            return (first_position,)
        return (first_position, partner_position)
