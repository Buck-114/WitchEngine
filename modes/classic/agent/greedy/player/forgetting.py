"""记忆槽位、遗忘进度和唯一的遗忘曲线。

记忆下标 ``ind`` 是 ``MemorySlots`` 分配的“第几个记住的位置”，越小越牢。
曲线只有一条，三个参数：

* ``a``：前 ``a`` 个记忆下标必定不遗忘；
* ``b``：距离最后一次更新达到 ``b`` 回合后必定遗忘；
* ``k``：中间段的形状参数。

中间段（``0 < age < b``）先做磨光变换：

    t = age / b
    s = smoothstep(t) = t^2 (3 - 2t)
    r = (ind - a) / (slot_count - a)
    gate = smoothstep((ind - a) / 1)
    f(ind, age) = gate * s * (1 - (1 - s) ** (1 + k * r))

``gate`` 在 ``a`` 到 ``a+1`` 之间平滑升起；因为记忆下标是整数，真实的
``ind=a`` 仍为 0、``ind=a+1`` 已达到完整概率。年龄方向 ``s`` 在 0 和
``b`` 处导数为 0，``age >= b`` 时取 ``gate``（整数 ``ind>a`` 即 1）。
``slot_count`` 只做归一化，不是调试参数。
"""


# 作用：给每条记忆分配一个最小空闲下标。
# 输入：无。
# 输出：MemorySlots 实例。
class MemorySlots:
    """位置 -> 记忆下标（从 1 开始，取最小空闲值）。"""

    # 作用：初始化实例状态及配置。
    # 输入：无。
    # 输出：无。
    def __init__(self):
        self.slots = {}
        self.used = set()

    # 作用：分配或复用最小空闲记忆下标。
    # 输入：key 条目标识
    # 输出：从 1 开始的记忆下标。
    def assign(self, key):
        if key in self.slots:
            return self.slots[key]
        index = 1
        while index in self.used:
            index += 1
        self.slots[key] = index
        self.used.add(index)
        return index

    # 作用：释放指定条目的记忆槽。
    # 输入：key 条目标识
    # 输出：无。
    def release(self, key):
        index = self.slots.pop(key, None)
        if index is not None:
            self.used.discard(index)

    # 作用：查询记忆下标。
    # 输入：key 条目标识
    # 输出：记忆下标；不存在时为 0。
    def index(self, key):
        return self.slots.get(key, 0)

    # 作用：清空记忆槽和占用记录。
    # 输入：无。
    # 输出：无。
    def clear(self):
        self.slots.clear()
        self.used.clear()


# 作用：记录一次“刚被更新”：遗忘年龄归零并分配记忆下标。
# 输入：slots 记忆槽管理器；last_updated_at 最后更新回合表；position 卡牌位置；step 已结束回合数
# 输出：无。
def touch(slots, last_updated_at, position, step):
    last_updated_at[position] = step
    slots.assign(position)


# 作用：释放一条记忆的遗忘进度。
# 输入：slots 记忆槽管理器；last_updated_at 最后更新回合表；position 卡牌位置
# 输出：无。
def release(slots, last_updated_at, position):
    last_updated_at.pop(position, None)
    slots.release(position)


# 作用：构造唯一的遗忘曲线。
# 输入：a 永久记忆槽数；b 必遗忘年龄；k 曲线形状；slot_count 记忆下标归一化规模
# 输出：(ind, age) -> 概率。
def make_curve(a, b, k, slot_count):
    if a < 0:
        raise ValueError(f"a 必须 >= 0：{a}")
    if b < 0:
        raise ValueError(f"b 必须 >= 0：{b}")
    if k <= 0:
        raise ValueError(f"k 必须 > 0：{k}")
    if slot_count < 1:
        raise ValueError(f"slot_count 必须 >= 1：{slot_count}")

    rank_span = max(1, slot_count - a)

    # 作用：将数值限制在 0..1 后平滑插值。
    # 输入：value 待限制并插值的数值。
    # 输出：0..1 内的平滑结果。
    def smoothstep(value):
        value = min(1.0, max(0.0, value))
        return value * value * (3.0 - 2.0 * value)

    # 作用：按记忆下标和年龄计算遗忘概率。
    # 输入：ind 记忆下标；age 距最后更新的回合数。
    # 输出：0..1 内的遗忘概率。
    def forget_probability(ind, age):
        if ind <= a:
            return 0.0
        gate = smoothstep(ind - a)
        if age >= b:
            return gate
        if age <= 0:
            return 0.0
        rank = min(1.0, max(0.0, (ind - a) / rank_span))
        t = min(1.0, max(0.0, age / b))
        s = smoothstep(t)                 # 两端导数为 0
        exponent = 1.0 + k * rank
        probability = gate * s * (1.0 - (1.0 - s) ** exponent)
        return min(1.0, max(0.0, probability))

    return forget_probability


# 作用：完全配对：按每个位置自己的年龄掷遗忘（连搭档一起忘）。
# 输入：player 玩家代理或端口；active_positions 场上位置；step 已结束回合数
# 输出：无。
def apply_forgetting_full(player, active_positions, step):
    if player.forget_probability is None:
        return
    for position in list(active_positions):
        if position not in player.known_values:
            continue
        partner = player.pair_map[position]
        if position in player.protected or (
                partner not in (0, position)
                and partner in player.protected):
            continue
        age = step - player.last_updated_at.get(position, step)
        if age <= 0:
            continue
        probability = player.forget_probability(
            player.slots.index(position), age)
        if probability <= 0:
            continue
        if player.random_generator.random() >= probability:
            continue
        forget_with_partner_full(player, position)


# 作用：完全配对：忘掉一个位置和它的搭档。
# 输入：player 玩家代理或端口；position 卡牌位置
# 输出：无。
def forget_with_partner_full(player, position):
    partner_position = player.pair_map[position]
    forget_position_full(player, position)
    if partner_position not in (0, position):
        forget_position_full(player, partner_position)


# 作用：完全配对：忘掉单个位置。
# 输入：player 玩家代理或端口；position 卡牌位置
# 输出：无。
def forget_position_full(player, position):
    player.pair_map[position] = 0
    player.known_values.pop(position, None)
    player.last_updated_at.pop(position, None)
    player.slots.release(position)


# 作用：单次配对：回合结束时按年龄掷遗忘（连搭档一起忘）。
# 输入：player 玩家代理或端口
# 输出：无。
def apply_forgetting_single(player):
    if player.forget_probability is None:
        return
    for position in list(player.known_values):
        age = player.turn_step - player.last_updated_at.get(
            position, player.turn_step)
        probability = player.forget_probability(
            player.slots.index(position), age)
        partner = player.pair_map[position]
        if position in player.protected or (
                partner not in (0, position)
                and partner in player.protected):
            continue
        if player.random_generator.random() < probability:
            forget_with_partner_single(player, position)


# 作用：单次配对：忘记一个位置和它的搭档。
# 输入：player 玩家代理或端口；position 卡牌位置
# 输出：无。
def forget_with_partner_single(player, position):
    partner = player.pair_map[position]
    if partner not in (0, position):
        player.pair_map[partner] = 0
        player.drop(partner)
    player.pair_map[position] = 0
    player.drop(position)
