"""Small deterministic placement policy for three-spread matches."""
from modes.three_spread.judge.game import SLOTS


# 作用：优先选择可正位放置的空槽，否则选择首个空槽。
# 输入：game 对局对象、value 数值。
# 输出：牌位下标；无空槽时为 None。
def choose_slot(game, value):
    """Choose an empty upright-compatible slot when possible."""
    empty = game.empty_slots
    if not empty:
        return None
    upright = [index for index in empty
               if SLOTS[index][1] <= value <= SLOTS[index][2]]
    return upright[0] if upright else empty[0]


# 作用：提供优先正位的确定性牌位选择策略。
# 输入：无。
# 输出：ThreeSpreadAgent 实例。
class ThreeSpreadAgent:
    # 作用：优先选择可正位放置的空槽，否则选择首个空槽。
    # 输入：game 对局对象、value 数值。
    # 输出：牌位下标；无空槽时为 None。
    def choose(self, game, value):
        return choose_slot(game, value)
