"""玩家贪心共用的基本操作：记忆、配对状态、回合保护、配对图规则。"""
import random

from .forgetting import (
    MemorySlots,
    apply_forgetting_single,
    release,
    touch,
)

REMOVED_VALUE = "DEL"

UNKNOWN = "unknown"
DETERMINED = "determined"
PAIRED = "paired"


# 作用：失败回合结束后更新配对图。
# 输入：first_position 首张位置；second_position 次张位置；pair_map 配对状态表
# 输出：无。
def update_pair_map_after_failed_turn(first_position, second_position,
                                      pair_map):
    pair_map[pair_map[first_position]] = pair_map[first_position]
    pair_map[pair_map[second_position]] = pair_map[second_position]
    pair_map[first_position], pair_map[second_position] = (
        second_position, first_position)


# 作用：每步收尾时自动补全配对图（单次配对模式用）。
# 输入：pair_map 配对状态表
# 输出：无。
def complete_pair_map_automatically(pair_map):
    unseen_positions = [position for position in range(1, len(pair_map))
                        if pair_map[position] == 0]
    if len(unseen_positions) == 2:
        first_position, second_position = unseen_positions
        pair_map[first_position] = second_position
        pair_map[second_position] = first_position
    elif len(unseen_positions) == 1:
        only_position = unseen_positions[0]
        pair_map[only_position] = only_position


# 作用：自动补全只剩 1/2 个未配对位置的值和 pair_map。
# 输入：pair_map 配对状态表；active_positions 场上位置；values 牌值数组或位置取值表；unavailable_values 已移除牌值；allow_uncertain 允许无序值对
# 输出：position -> 可能取值集合。
def complete_open_positions(pair_map, active_positions, values,
                            unavailable_values=(), allow_uncertain=True):
    open_positions = [
        position for position in active_positions
        if pair_map[position] == 0
    ]
    if not open_positions or len(open_positions) > 2:
        return {}

    max_value = (len(pair_map) - 1) // 2
    remaining_values = list(range(1, max_value + 1)) * 2

    for position in range(1, len(pair_map)):
        for value in values.get(position, ()):
            if value in remaining_values:
                remaining_values.remove(value)

    for value in set(unavailable_values):
        for _ in range(2):
            if value in remaining_values:
                remaining_values.remove(value)

    if len(remaining_values) != len(open_positions):
        return {}

    if len(open_positions) == 2:
        first_position, second_position = open_positions
        first_value = remaining_values[0]
        second_value = remaining_values[1]
        if first_value == second_value:
            pair_map[first_position] = first_position
            pair_map[second_position] = second_position
            values[first_position] = frozenset([first_value])
            values[second_position] = frozenset([second_value])
            return {
                first_position: frozenset([first_value]),
                second_position: frozenset([second_value]),
            }
        if not allow_uncertain:
            return {}
        pair_map[first_position] = second_position
        pair_map[second_position] = first_position
        possible_values = frozenset([first_value, second_value])
        values[first_position] = possible_values
        values[second_position] = possible_values
        return {
            first_position: possible_values,
            second_position: possible_values,
        }

    position = open_positions[0]
    value = remaining_values[0]
    pair_map[position] = position
    values[position] = frozenset([value])
    return {position: frozenset([value])}


# 作用：玩家贪心基类：记忆、遗忘进度与 case 保护。
# 输入：pair_count 卡牌对数；seed 随机种子；forget_probability 遗忘概率函数
# 输出：PlayerGreedyBase 实例。
class PlayerGreedyBase:
    """单次配对与完全配对共用的状态和基础操作。"""

    # 作用：初始化实例状态及配置。
    # 输入：pair_count 卡牌对数；seed 随机种子；forget_probability 遗忘概率函数
    # 输出：无。
    def __init__(self, pair_count, seed=None, forget_probability=None):
        self.pair_count = pair_count
        self.pair_map = [0] * (2 * pair_count + 1)
        self.known_values = {}
        self.group_value_sets = {}
        self.pending_case = None
        self.forget_probability = forget_probability
        self.slots = MemorySlots()
        # 本回合 case 涉及的位置（含搭档）：这些位置不参与遗忘。
        self.protected = set()
        self.random_generator = random.Random(seed)
        # 每个位置最后一次被更新的回合数（遗忘年龄从这里开始数）。
        self.last_updated_at = {}
        self.turn_step = 0
        # 本回合快照：完全配对判断旧组另一个值时用。
        self._pair_map_before_turn = None
        self._known_values_before_turn = None
        self._turn_observations = []

    # 作用：记录一张翻开的牌。
    # 输入：position 卡牌位置；value 牌值或待设置值
    # 输出：无。
    def observe(self, position, value):
        self.known_values[position] = value
        touch(self.slots, self.last_updated_at, position, self.turn_step)
        self.group_value_sets.setdefault(
            self._get_group_key(position), set()).add(value)

    # 作用：丢掉某个位置的记忆。
    # 输入：position 卡牌位置
    # 输出：无。
    def drop(self, position):
        self.group_value_sets.pop(self._get_group_key(position), None)
        self.known_values.pop(position, None)
        release(self.slots, self.last_updated_at, position)

    # 作用：丢掉多个位置的记忆。
    # 输入：positions 位置集合
    # 输出：无。
    def forget(self, positions):
        for position in positions:
            self.drop(position)

    # 作用：标记某个位置“刚被更新”（遗忘年龄归零）。
    # 输入：position 卡牌位置
    # 输出：无。
    def _touch(self, position):
        touch(self.slots, self.last_updated_at, position, self.turn_step)

    # 作用：取得某个位置所属配对组的键。
    # 输入：position 卡牌位置
    # 输出：位置或排序后的配对位置元组。
    def _get_group_key(self, position):
        partner_position = self.pair_map[position]
        if partner_position in (0, position):
            return position
        return (min(position, partner_position),
                max(position, partner_position))

    # 作用：取得已知配对组的两个牌值。
    # 输入：first_position 首张位置；second_position 次张位置
    # 输出：组内已知牌值集合。
    def _get_group_values(self, first_position, second_position):
        group_key = (min(first_position, second_position),
                     max(first_position, second_position))
        return set(self.group_value_sets.get(group_key, set()))

    # 作用：找出场上所有“已确定牌值”的位置。
    # 输入：active_positions 场上位置
    # 输出：牌值确定且有记忆的位置列表。
    def _find_determined_positions(self, active_positions):
        return [position for position in active_positions
                if self.pair_map[position] == position
                and position in self.known_values]

    # 作用：按牌值归类场上已知位置。
    # 输入：active_positions 场上位置
    # 输出：牌值到最多两个已知位置的映射。
    def _positions_by_value(self, active_positions):
        positions_by_value = {}
        for position in active_positions:
            value = self.known_values.get(position)
            if value is None or value == REMOVED_VALUE:
                continue
            positions = positions_by_value.setdefault(value, [])
            if len(positions) < 2:
                positions.append(position)
        return positions_by_value

    # 作用：pair_map 只剩 1/2 个 0 时，用剩余值自动补全这些位置。
    # 输入：active_positions 场上位置
    # 输出：无。
    def _complete_open_positions(self, active_positions):
        values = {
            position: frozenset([value])
            for position, value in self.known_values.items()
            if value != REMOVED_VALUE
        }
        result = complete_open_positions(
            self.pair_map, active_positions, values, allow_uncertain=False)
        for position, possible_values in result.items():
            self.known_values[position] = next(iter(possible_values))
            self._touch(position)

    # 作用：取得某个位置的 U/D/P 状态。
    # 输入：position 卡牌位置
    # 输出：UNKNOWN / DETERMINED / PAIRED。
    def _get_position_state(self, position):
        partner_position = self.pair_map[position]
        if partner_position == 0:
            return UNKNOWN
        if partner_position == position:
            return DETERMINED
        return PAIRED

    # 作用：从同一分支的候选里随机挑一个。
    # 输入：options 候选列表
    # 输出：其中一个。
    def _pick(self, options):
        return self.random_generator.choice(options)

    # 作用：某个值在外部是否还有一个已知副本（D 或 P）。
    # 输入：value 牌值或待设置值；active_positions 场上位置；excluded 排除位置
    # 输出：布尔。
    def _has_known_copy(self, value, active_positions, excluded=()):
        excluded_set = set(excluded)
        return any(
            position not in excluded_set
            and self.known_values.get(position) == value
            for position in active_positions)

    # 作用：把本回合计划涉及的位置及其搭档加入“本回合保护”。
    # 输入：positions 位置集合
    # 输出：无。
    def _protect_positions(self, positions):
        for position in positions:
            if position in (0, None):
                continue
            self.protected.add(position)
            partner = self.pair_map[position]
            if partner not in (0, position):
                self.protected.add(partner)

    # 作用：按模式收尾本回合。
    # 输入：matched 配对是否成功；pair 本回合两张位置
    # 输出：无。
    def end_turn(self, matched, pair):
        if self.mode == "full":
            self._end_turn_full(matched, pair)
        else:
            self._end_turn_single(matched, pair)

    # 作用：单次配对的收尾。
    # 输入：matched 配对是否成功；pair 本回合两张位置
    # 输出：无。
    def _end_turn_single(self, matched, pair):
        if matched:
            self.pending_case = None
        elif pair is not None:
            first_position, second_position = pair
            previous_pair_map = self.pair_map.copy()
            first_group_values = self._get_previous_group_values(
                first_position, previous_pair_map)
            second_group_values = self._get_previous_group_values(
                second_position, previous_pair_map)
            first_value = self.known_values.get(first_position)
            second_value = self.known_values.get(second_position)
            old_group_keys = {
                self._get_group_key(first_position),
                self._get_group_key(second_position),
            }

            update_pair_map_after_failed_turn(
                first_position, second_position, self.pair_map)
            for group_key in old_group_keys:
                self.group_value_sets.pop(group_key, None)
            self.group_value_sets[
                (min(first_position, second_position),
                 max(first_position, second_position))] = {
                    value for value in (first_value, second_value)
                    if value is not None
                }

            for position, value, group_values in (
                    (first_position, first_value, first_group_values),
                    (second_position, second_value, second_group_values)):
                previous_partner = previous_pair_map[position]
                if previous_partner in (0, position):
                    continue
                other_values = [candidate for candidate in group_values
                                if candidate != value]
                if len(other_values) == 1:
                    self.known_values[previous_partner] = other_values[0]
                    self.group_value_sets[previous_partner] = {
                        other_values[0]}

            complete_pair_map_automatically(self.pair_map)
            self.pending_case = None

        apply_forgetting_single(self)
        self.protected.clear()
        self.turn_step += 1

    # 作用：取某个位置在失败回合前的组值集合。
    # 输入：position 卡牌位置；previous_pair_map 回合前配对表
    # 输出：回合前所在组的已知牌值集合。
    def _get_previous_group_values(self, position, previous_pair_map):
        previous_partner = previous_pair_map[position]
        if previous_partner in (0, position):
            return set(self.group_value_sets.get(position, set()))
        group_key = (min(position, previous_partner),
                     max(position, previous_partner))
        return set(self.group_value_sets.get(group_key, set()))

    # 作用：完全配对的收尾。
    # 输入：matched 配对是否成功；pair 本回合两张位置
    # 输出：无。
    def _end_turn_full(self, matched, pair):
        self.protected.clear()
        previous_pair_map = self._pair_map_before_turn
        if previous_pair_map is None:
            previous_pair_map = self.pair_map.copy()

        for position, value in self._turn_observations:
            previous_partner = previous_pair_map[position]
            if previous_partner in (0, position):
                continue
            group_values = {
                self._known_values_before_turn.get(position),
                self._known_values_before_turn.get(previous_partner),
            }
            group_values.discard(None)
            other_values = [candidate for candidate in group_values
                            if candidate != value]
            if len(other_values) == 1:
                self.known_values[previous_partner] = other_values[0]
                self._touch(previous_partner)

        if not matched and pair is not None:
            update_pair_map_after_failed_turn(
                pair[0], pair[1], self.pair_map)
        self.pending_case = None
        self._turn_observations = []
