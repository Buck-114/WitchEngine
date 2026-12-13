"""塔罗竞速的随机玩家 agent：给单人调试用。"""
import random


# 作用：提供不记牌的随机翻牌策略。
# 输入：seed（构造参数）。
# 输出：RandomPlayer 实例。
class RandomPlayer:
    """每一步随机选择一张还在场上的牌。"""

    # 作用：初始化实例状态及所需的随机源或对局配置。
    # 输入：seed 随机种子。
    # 输出：无（返回 None）。
    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    # 作用：从存活位置中随机选择首张牌。
    # 输入：active_positions 可选牌位置、step 回合序号。
    # 输出：所选牌的位置。
    def choose_first(self, active_positions, step):
        return self.rng.choice(list(active_positions))

    # 作用：排除首张牌后随机选择第二张牌。
    # 输入：active_positions 可选牌位置、first_position 首张牌位置、first_value 首张牌值。
    # 输出：所选牌的位置。
    def choose_second(self, active_positions, first_position, first_value):
        choices = [position for position in active_positions
                   if position != first_position]
        return self.rng.choice(choices)

    # 作用：兼容观察通知接口，不保存牌值。
    # 输入：position 牌位置、value 数值。
    # 输出：无（返回 None）。
    def observe(self, position, value):
        return None

    # 作用：兼容回合结束通知接口，不更新状态。
    # 输入：matched 是否配对成功、pair 两张牌的位置。
    # 输出：无（返回 None）。
    def end_turn(self, matched, pair):
        return None

    # 作用：兼容移除通知接口，不更新状态。
    # 输入：pair 两张牌的位置。
    # 输出：无（返回 None）。
    def mark_removed(self, pair):
        return None
