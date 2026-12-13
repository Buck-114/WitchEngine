"""完全配对模式的贪心：一个回合只有一个循环，两次输出在同一条 if/else 链上。

``choose_first`` / ``choose_second`` 只是端口的两根线，真正的决策全在
``_play_turn`` 这个生成器里：一次 yield 一张牌，中间收到第一张的揭示值。

    第一张（按执行顺序，先满足的先走）：
        ① XX    两张已确定的同值牌 ............ 直接配掉
        ② XYXY  两组值对完全相同的组 .......... 一组一张，按揭示值配
        ③ XXY   确定 X + 组 (X, Y) ............ 翻组里“记得是 X”的那张
        ④ XYXZ  两组共享一个值 X .............. 翻第一组，按揭示值去第二组
        ⑤ 探索1 以上都不成立 .................. 未翻过的牌 → 组员 → 随便

    第二张（case 进来就按它自己的接法走到底，落空才往后接）：
        case 自己的第二张（见上）
        → XChosenX ：首张 X，场上有同值确定牌（必配）
        → XChosenXY：首张 X，X 的副本在某个 (X, Y) 组里
        → 探索2    ：再翻一张没翻过的牌（没有就 preferred / 任意牌）

``xxy_before_xyxz`` 只决定 ③④ 谁先：困难档（旧 AI）先 XXY，新 AI（地狱）
先 XYXZ、且 XXY 只在残局开；其余顺序所有档位一致。

``pending_case`` 只用于调试 / 展示：

    {"case": "XX",      "first": p, "second": q, "positions": (p, q)}
    {"case": "XYXY",    "first": x1, "value_x": vx, "value_y": vy,
                        "x2": x2, "y2": y2,
                        "positions": (x1, y1, x2, y2)}
    {"case": "XXY",     "first": copy, "value": v, "determined": d,
                        "partner": p, "positions": (d, copy, p)}
    {"case": "XYXZ",    "first": p1, "shared": v, "second": p3,
                        "positions": (p1, p2, p3, p4)}
    {"case": "EXPLORE", "first": p, "positions": ()}
"""
from .base import (
    DETERMINED,
    PAIRED,
    REMOVED_VALUE,
    PlayerGreedyBase,
)
from .forgetting import apply_forgetting_full, make_curve


# 作用：完全配对模式的贪心。
# 输入：pair_count 卡牌对数；seed 随机种子；new 新版策略开关；forget 遗忘开关；a 永久记忆槽数；b 必遗忘年龄；k 曲线形状；forget_probability 遗忘概率函数
# 输出：FullClearGreedy 实例。
class FullClearGreedy(PlayerGreedyBase):
    """清空全部配对；每回合翻两张，记住位置和值。

    参数（都直接传，不靠难度名）：

    * ``pair_count`` 对数 n；
    * ``new`` 用哪套 XXY 规则：``True``（新）残局才赌、且 XYXZ 排在 XXY 前；
      ``False``（旧）XXY 全开、排在 XYXY 之后 XYXZ 之前；
    * ``forget`` 是否遗忘；``a`` / ``b`` / ``k`` 遗忘曲线参数；
    * ``forget_probability`` 也可以直接给一条曲线（优先于 a/b/k）。
    """

    mode = "full"
    new = True
    # 组内可换牌，XXY 并非必配；新版优先探索未知牌，仅在残局尝试 XXY。
    xxy_allowed = True
    xxy_unknown_limit = 1
    # XXY 排在哪：``False`` 在新位置（XYXZ 之前），``True`` 是旧顺序
    # （XYXY 之后、XYXZ 之前）。
    xxy_before_xyxz = False
    # 第二张先找同值的确定牌：确定位置的牌值不可变，翻到它一定配成。
    guaranteed_match_first = True

    # 作用：初始化实例状态及配置。
    # 输入：pair_count 卡牌对数；seed 随机种子；new 新版策略开关；forget 遗忘开关；a 永久记忆槽数；b 必遗忘年龄；k 曲线形状；forget_probability 遗忘概率函数
    # 输出：无。
    def __init__(self, pair_count, seed=None, new=None, forget=False,
                 a=2, b=2, k=1.2, forget_probability=None):
        if forget_probability is None and forget:
            forget_probability = make_curve(a, b, k, 2 * pair_count)
        super().__init__(pair_count, seed=seed,
                         forget_probability=forget_probability)
        # require_xxy_copy 打开时，“外部副本还不确定”的 XXY 候选先放这里。
        self._xxy_fallback = []
        if new is None:
            new = self.new
        if new:
            self.xxy_unknown_limit = 1
            self.xxy_before_xyxz = False
        else:
            self.xxy_unknown_limit = None
            self.xxy_before_xyxz = True
        # 遗忘会破坏确定牌和组值记忆，改用仅需单张记忆的旧 XXY 策略。
        if forget_probability is not None:
            self.xxy_unknown_limit = None
            self.xxy_before_xyxz = True

    # 作用：记录揭示牌值和本回合观测。
    # 输入：position 卡牌位置；value 牌值或待设置值
    # 输出：无。
    def observe(self, position, value):
        super().observe(position, value)
        self._turn_observations.append((position, value))

    # 作用：清掉一对牌：只删除这两个位置，其他组/记忆保留。
    # 输入：positions 位置集合
    # 输出：无。
    def mark_removed(self, positions):
        for position in positions:
            self.slots.release(position)
            previous_partner = self.pair_map[position]
            if previous_partner not in (0, position):
                self.pair_map[previous_partner] = previous_partner
                self._touch(previous_partner)
            self.pair_map[position] = position
            # 保留历史值：补全要按“所有已知值”扣池子，删掉会少扣两张。
        self.pending_case = None

    # 作用：随机选择未探索且未排除的位置。
    # 输入：active_positions 场上位置；excluded_positions 排除位置
    # 输出：选中位置；无候选时为 None。
    def _next_unseen_position(self, active_positions, excluded_positions=()):
        excluded_set = set(excluded_positions)
        unseen_positions = [
            position for position in active_positions
            if position not in excluded_set
            and self.pair_map[position] == 0
        ]
        if not unseen_positions:
            return None
        return self._pick(unseen_positions)

    # 作用：随机选择未排除的场上位置。
    # 输入：active_positions 场上位置；excluded_positions 排除位置
    # 输出：选中位置；无候选时为 None。
    def _next_other_position(self, active_positions, excluded_positions=()):
        excluded_set = set(excluded_positions)
        other_positions = [
            position for position in active_positions
            if position not in excluded_set
        ]
        return self._pick(other_positions) if other_positions else None

    # 作用：把“两个值都已知”的组列出来。
    # 输入：active_positions 场上位置
    # 输出：[(位置, 搭档, 值1, 值2)]，按 active_positions 的顺序。
    def _known_groups(self, active_positions):
        groups = []
        seen_positions = set()
        for position in active_positions:
            partner_position = self.pair_map[position]
            if (partner_position in (0, position)
                    or partner_position not in active_positions
                    or position in seen_positions):
                continue
            first_value = self.known_values.get(position)
            second_value = self.known_values.get(partner_position)
            if (first_value in (None, REMOVED_VALUE)
                    or second_value in (None, REMOVED_VALUE)
                    or first_value == second_value):
                continue
            groups.append(
                (position, partner_position, first_value, second_value))
            seen_positions.add(position)
            seen_positions.add(partner_position)
        return groups

    # 作用：XXY 现在能不能用（残局开关）。
    # 输入：active_positions 场上位置
    # 输出：是否允许 XXY 方案。
    def _xxy_enabled(self, active_positions):
        if not self.xxy_allowed:
            return False
        if self.xxy_unknown_limit is None:
            return True
        unknown = sum(1 for position in active_positions
                      if self.pair_map[position] == 0)
        return unknown <= self.xxy_unknown_limit

    # 作用：多个 XXY 候选的排序：优先有外部 D 副本，其次 P 副本。
    # 输入：option 候选方案；active_positions 场上位置
    # 输出：(存在外部确定副本, 存在外部成组副本, 副本数)。
    def _xxy_rank(self, option, active_positions):
        value, other_value, determined, copy, partner = option
        excluded = {determined, copy, partner}
        has_d = False
        has_p = False
        count = 0
        for position in active_positions:
            if position in excluded:
                continue
            if self.known_values.get(position) != other_value:
                continue
            state = self._get_position_state(position)
            if state == DETERMINED:
                has_d = True
                count += 1
            elif state == PAIRED:
                has_p = True
                count += 1
        return (has_d, has_p, count)

    # 作用：场上“确定位置”的牌值集合。
    # 输入：active_positions 场上位置
    # 输出：场上确定牌值集合。
    def _determined_values(self, active_positions):
        return {self.known_values[position]
                for position in active_positions
                if self.pair_map[position] == position
                and position in self.known_values}

    # 作用：① XX —— 两张已确定的同值牌。
    # 输入：active_positions 场上位置
    # 输出：XX 决策字典；无候选时为 None。
    def _case_xx(self, active_positions):
        options = []
        positions_by_value = self._positions_by_value(active_positions)
        for value in sorted(positions_by_value):
            positions = positions_by_value[value]
            if (len(positions) == 2
                    and all(self._get_position_state(position) == DETERMINED
                            for position in positions)):
                options.append((positions[0], positions[1]))
        if not options:
            return None
        first, second = self._pick(options)
        return {"case": "XX", "first": first, "second": second,
                "positions": (first, second)}

    # 优先挑“值对里不含确定牌”的组——含确定值的组被魔女换出另一个值 时，那张确定牌就白留了；不含确定值的组拆了纯赚。
    # 作用：② XYXY —— 两组的值对完全相同。
    # 输入：active_positions 场上位置
    # 输出：XYXY 决策字典；无候选时为 None。
    def _case_xyxy(self, active_positions):
        groups = self._known_groups(active_positions)
        determined_values = self._determined_values(active_positions)
        options = []
        for index in range(len(groups)):
            first_position, first_partner, first_value, second_value = (
                groups[index])
            pair_values = {first_value, second_value}
            for other in range(index + 1, len(groups)):
                third_position, third_partner, third_value, fourth_value = (
                    groups[other])
                if {third_value, fourth_value} != pair_values:
                    continue
                value_x, value_y = sorted(pair_values)
                first_x = (first_position
                           if first_value == value_x else first_partner)
                first_y = (first_partner
                           if first_value == value_x else first_position)
                second_x = (third_position
                            if third_value == value_x else third_partner)
                second_y = (third_partner
                            if third_value == value_x else third_position)
                clean = (not (pair_values & determined_values))
                options.append((clean, value_x, value_y,
                                first_x, first_y, second_x, second_y))
        if not options:
            return None
        clean_options = [option for option in options if option[0]]
        chosen = self._pick(clean_options or options)
        _, value_x, value_y, x1, y1, x2, y2 = chosen
        return {"case": "XYXY", "first": x1, "value_x": value_x,
                "value_y": value_y, "x2": x2, "y2": y2,
                "positions": (x1, y1, x2, y2)}

    # 多个候选按 ``_xxy_rank`` 排序取最好；``require_xxy_copy`` 打开时， 外部副本还不确定的候选先让给 XYXZ，最后再兜底，不把确定消除丢掉。
    # 作用：③ XXY —— 一张确定 X + 一组 (X, Y)。
    # 输入：active_positions 场上位置
    # 输出：XXY 决策字典；无候选时为 None。
    def _case_xxy(self, active_positions):
        if not self._xxy_enabled(active_positions):
            return None
        positions_by_value = self._positions_by_value(active_positions)
        options = []
        for value in sorted(positions_by_value):
            positions = positions_by_value[value]
            if len(positions) != 2:
                continue
            determined_positions = [
                position for position in positions
                if self._get_position_state(position) == DETERMINED
            ]
            paired_positions = [
                position for position in positions
                if self._get_position_state(position) == PAIRED
            ]
            if len(determined_positions) != 1 or len(paired_positions) != 1:
                continue
            determined_position = determined_positions[0]
            copy_position = paired_positions[0]
            partner_position = self.pair_map[copy_position]
            if (partner_position not in active_positions
                    or partner_position == copy_position):
                continue
            other_value = self.known_values.get(partner_position)
            if (other_value is None or other_value == REMOVED_VALUE
                    or other_value == value):
                continue
            option = (value, other_value, determined_position,
                      copy_position, partner_position)
            if (getattr(self, "require_xxy_copy", False)
                    and not self._has_known_copy(
                        other_value, active_positions,
                        (determined_position, copy_position,
                         partner_position))):
                self._xxy_fallback.append(option)
            else:
                options.append(option)
        if not options:
            return None
        options.sort(
            key=lambda option: self._xxy_rank(option, active_positions),
            reverse=True)
        best = self._xxy_rank(options[0], active_positions)
        top = [option for option in options
               if self._xxy_rank(option, active_positions) == best]
        value, other_value, determined, copy, partner = self._pick(top)
        return {"case": "XXY", "first": copy, "value": value,
                "determined": determined, "partner": partner,
                "positions": (determined, copy, partner)}

    # 作用：③ 的兜底：XYXZ 都不成立时，回到“要外部副本”的 XXY。
    # 输入：无。
    # 输出：暂存 XXY 决策字典；无候选时为 None。
    def _take_xxy_fallback(self):
        if not self._xxy_fallback:
            return None
        value, other_value, determined, copy, partner = self._pick(
            self._xxy_fallback)
        self._xxy_fallback = []
        return {"case": "XXY", "first": copy, "value": value,
                "determined": determined, "partner": partner,
                "positions": (determined, copy, partner)}

    # 优先拆不含确定值、邻接确定牌、连接多组的结构，保留后续配对机会。
    # 作用：从共享一个值的两组中选择 XYXZ 方案。
    # 输入：active_positions 场上位置
    # 输出：XYXZ 决策字典；无候选时为 None。
    def _case_xyxz(self, active_positions):
        options = []
        determined_values = self._determined_values(active_positions)
        positions_by_value = self._positions_by_value(active_positions)
        groups = self._known_groups(active_positions)
        group_count = {}
        # 某个值 v 记成“挨着确定牌”：它的同组搭档是确定值。
        next_to_det = set()
        for _, _, first_value, second_value in groups:
            group_count[first_value] = group_count.get(first_value, 0) + 1
            group_count[second_value] = group_count.get(second_value, 0) + 1
            if second_value in determined_values:
                next_to_det.add(first_value)
            if first_value in determined_values:
                next_to_det.add(second_value)
        for value in sorted(positions_by_value):
            positions = positions_by_value[value]
            if len(positions) != 2:
                continue
            if not all(self._get_position_state(position) == PAIRED
                       for position in positions):
                continue
            first_position, second_position = positions
            first_partner = self.pair_map[first_position]
            second_partner = self.pair_map[second_position]
            if (first_partner == second_position
                    or second_partner == first_position):
                continue
            if (first_partner not in active_positions
                    or second_partner not in active_positions):
                continue
            first_other_value = self.known_values.get(first_partner)
            second_other_value = self.known_values.get(second_partner)
            if (first_other_value in (None, REMOVED_VALUE, value)
                    or second_other_value in (None, REMOVED_VALUE, value)):
                continue

            sides = [(first_other_value, first_position, first_partner),
                     (second_other_value, second_position, second_partner)]
            ranks = []
            for other_value, _, _ in sides:
                clean = not ({value, other_value} & determined_values)
                near = other_value in next_to_det
                hub = (group_count.get(value, 0) >= 2
                       and group_count.get(other_value, 0) >= 2)
                ranks.append((clean, near, hub))
            if ranks[1] > ranks[0]:
                sides.reverse()
                ranks.reverse()
            options.append((ranks[0], value,
                            sides[0][1], sides[0][2],
                            sides[1][1], sides[1][2]))
        if not options:
            return None
        best = max(option[0] for option in options)
        top = [option for option in options if option[0] == best]
        (_, value, first_position, first_partner,
         second_position, second_partner) = self._pick(top)
        return {"case": "XYXZ", "first": first_position, "shared": value,
                "second": second_position,
                "positions": (first_position, first_partner,
                              second_position, second_partner)}

    # 作用：⑤ 探索1 —— 未翻过的牌 → 组员 → 随便。
    # 输入：active_positions 场上位置
    # 输出：探索决策字典；无牌可翻时抛 RuntimeError。
    def _case_explore(self, active_positions):
        position = self._next_unseen_position(active_positions)
        if position is None:
            paired_positions = [
                position for position in active_positions
                if self.pair_map[position] not in (0, position)
            ]
            if paired_positions:
                position = self._pick(paired_positions)
            elif active_positions:
                position = self._pick(active_positions)
        if position is None:
            raise RuntimeError(
                "完全配对贪心没有可进入的局面，且场上没有未翻过的牌："
                f"active={active_positions} pair_map={self.pair_map[1:]} "
                f"known_values={self.known_values}")
        return {"case": "EXPLORE", "first": position, "positions": ()}

    # 作用：端口：交出第一张，并把整个回合挂到 self._turn 上。
    # 输入：active_positions 场上位置；step 已结束回合数
    # 输出：首张选定位置。
    def choose_first(self, active_positions, step):
        self.turn_step = step
        self.protected.clear()
        self._turn = self._play_turn(active_positions)
        first = next(self._turn)
        apply_forgetting_full(self, active_positions, step)
        return first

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
        self._pair_map_before_turn = self.pair_map.copy()
        self._known_values_before_turn = dict(self.known_values)
        self._turn_observations = []
        self._xxy_fallback = []
        self._complete_open_positions(active_positions)

        if (plan := self._case_xx(active_positions)) is not None:
            self._begin(plan)
            yield plan["first"]
            yield plan["second"]
            return

        # ② XYXY → ③ XXY / ④ XYXZ → ⑤ 探索1。
        # XXY 在链里出现两次，就是“谁先”这唯一一个开关：旧顺序占前一格、
        # 新顺序占后一格；前一格没进才求值后一格，所以随机数和旧实现一致。
        if (plan := self._case_xyxy(active_positions)) is not None:
            self._begin(plan)
            value = yield plan["first"]
        elif self.xxy_before_xyxz and (
                plan := self._case_xxy(active_positions)) is not None:
            self._begin(plan)
            value = yield plan["first"]
        elif (plan := self._case_xyxz(active_positions)) is not None:
            self._begin(plan)
            value = yield plan["first"]
        elif not self.xxy_before_xyxz and (
                plan := self._case_xxy(active_positions)) is not None:
            self._begin(plan)
            value = yield plan["first"]
        elif (plan := self._take_xxy_fallback()) is not None:
            self._begin(plan)
            value = yield plan["first"]
        else:
            plan = self._case_explore(active_positions)
            self._begin(plan)
            value = yield plan["first"]

        # 第一张的搭档在 mid 状态里是“确定”位置：翻它等于把上一步重做一遍
        # （失败回合会把这两张重新配成组），永远不划算，先排除。
        first_position = plan["first"]
        excluded = self._blocked(first_position)
        preferred = None

        # 进了哪个 case 就用它自己的接法；落空才往“探索1 之后”接。
        if plan["case"] == "XYXY":
            if value == plan["value_x"]:
                yield plan["x2"]
                return
            if value == plan["value_y"]:
                yield plan["y2"]
                return
            excluded = plan["positions"]
        elif plan["case"] == "XXY":
            if value == plan["value"]:
                yield plan["determined"]
                return
            excluded = plan["positions"]
        elif plan["case"] == "XYXZ":
            if value == plan["shared"]:
                yield plan["second"]
                return
            excluded = plan["positions"][:2]
            preferred = plan["second"]
        else:
            # 探索1：第一张是随便翻的，第二张之前再补一次残局。
            self._complete_open_positions(active_positions)

        # XChosenX：首张 X，场上有同值的确定牌 → 翻它，必配。
        if self.guaranteed_match_first:
            match_position = self._determined_copy(
                active_positions, excluded, value)
            if match_position is not None:
                yield match_position
                return

        # XChosenXY：首张 X，它的副本在某个 (X, Y) 组里 → 翻那一组的一张。
        group_position = self._group_with_value(
            active_positions, excluded, value)
        if group_position is not None:
            yield group_position
            return

        # 探索2：再翻一张没翻过的牌；没有就 preferred / 任意牌。
        next_position = self._next_unseen_position(
            active_positions, excluded)
        if next_position is not None:
            yield next_position
            return
        if preferred is not None and preferred not in set(excluded):
            yield preferred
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

    # 确定位置的牌值不可变，翻到它一定配成。组内副本不算——魔女 随时可以在组内换牌，所以拿组员去配只是猜测。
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

    # 只看组的值对（无序），不看哪张是哪张——魔女可以换。
    # 作用：找场上“值对里含 value”的配对组，返回其中一张的位置。
    # 输入：active_positions 场上位置；excluded_positions 排除位置；value 牌值或待设置值
    # 输出：含目标值组中的位置；不存在时为 None。
    def _group_with_value(self, active_positions, excluded_positions, value):
        excluded_set = set(excluded_positions)
        candidates = []
        seen_positions = set()
        for position in active_positions:
            if position in excluded_set or position in seen_positions:
                continue
            partner = self.pair_map[position]
            if partner in (0, position) or partner not in active_positions:
                continue
            seen_positions.add(position)
            seen_positions.add(partner)
            values = {self.known_values.get(position),
                      self.known_values.get(partner)}
            if value in values:
                candidates.append(position)
        return self._pick(candidates) if candidates else None


# 作用：采用旧 XXY 顺序，其余策略继承完全配对玩家。
# 输入：同 FullClearGreedy，默认 new=False。
# 输出：HardFullGreedy 实例。
class HardFullGreedy(FullClearGreedy):
    """旧 AI：只回退 XXY 这一条（全开 + 旧顺序），其余规则同新 AI。"""

    mode = "full"
    new = False
