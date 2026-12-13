"""玩家侧信息状态（alive, dets, edges）与动作类的基本操作。

从 `analysis/minimax.py` 抽出来放到 core：魔女的评估搜索也要用同一套
状态转移，不能让 agent 反过来依赖 analysis。
"""
import bisect

# 作用：把一条配对组边按升序插进 edges。
# 输入：edges 有序配对边元组；a / b 两端牌值。
# 输出：新的边元组。
def add_edge(edges, a, b):
    edge = (a, b) if a < b else (b, a)
    out = list(edges)
    bisect.insort(out, edge)
    return tuple(out)


# 作用：删掉一条配对组边。
# 输入：edges 有序配对边元组；edge 待移除配对边
# 输出：移除一条边后的边元组。
def remove_edge(edges, edge):
    out = list(edges)
    out.remove(edge)
    return tuple(out)


# 作用：插入一个已确定位置的值。
# 输入：dets 已确定牌值元组；value 牌值或待设置值
# 输出：插入牌值后的有序确定值元组。
def add_det(dets, value):
    out = list(dets)
    bisect.insort(out, value)
    return tuple(out)


# 作用：删掉一个已确定位置的值。
# 输入：dets 已确定牌值元组；value 牌值或待设置值
# 输出：移除一次牌值后的确定值元组。
def remove_det(dets, value):
    out = list(dets)
    out.remove(value)
    return tuple(out)


# 作用：牌值被清空后从 alive 里去掉。
# 输入：alive 未清空的牌值；value 牌值或待设置值
# 输出：去掉指定牌值后的元组。
def alive_without(alive, value):
    return tuple(item for item in alive if item != value)


# 作用：推导未知位置的值多重集。
# 输入：alive 未清空的牌值；dets 已确定牌值元组；edges 有序配对边元组；first_value 首张牌值
# 输出：值 -> 张数（只保留 > 0 的）。
def unknown_values(alive, dets, edges, first_value=None):
    degree = {}
    for a, b in edges:
        degree[a] = degree.get(a, 0) + 1
        degree[b] = degree.get(b, 0) + 1
    determined = {}
    for value in dets:
        determined[value] = determined.get(value, 0) + 1
    result = {}
    for value in alive:
        count = (2 - (1 if value == first_value else 0)
                 - determined.get(value, 0) - degree.get(value, 0))
        if count > 0:
            result[value] = count
        elif count < 0:
            raise ValueError(
                f"状态不合法：值 {value} 的张数为 {count}，"
                f"alive={alive} dets={dets} edges={edges} 第一张={first_value}")
    return result


# 作用：第一个动作（玩家翻第一张）的所有等价类。
# 输入：state 玩家信息状态
# 输出：[(kind, key)]，kind 为 det / grp / unk。
def first_actions(state):
    alive, dets, edges = state
    actions = [("det", value) for value in sorted(set(dets))]
    actions += [("grp", edge) for edge in sorted(set(edges))]
    if unknown_values(alive, dets, edges):
        actions.append(("unk", None))
    return actions


# 作用：第一张可能被揭示的值。
# 输入：state 玩家信息状态；action 动作类型与键
# 输出：首张可能揭示的牌值元组。
def first_reveals(state, action):
    alive, dets, edges = state
    kind, key = action
    if kind == "det":
        return (key,)
    if kind == "grp":
        return tuple(sorted(key))
    return tuple(sorted(unknown_values(alive, dets, edges)))


# 配对组一旦被翻出一张，组就解体——被翻的那张值已定，搭档按另一 个值变成“已确定”（第二次交数组时这两张被冻结，玩家再翻搭档等价 于翻一个确定位置，结果正好是把组还原，即浪费一回合）。
# 作用：第一张揭晓后的“半回合状态”。
# 输入：state 玩家信息状态；action 动作类型与键；revealed 本次揭示牌值
# 输出：(alive, dets, edges, first_value)。
def mid_state(state, action, revealed):
    alive, dets, edges = state
    kind, key = action
    if kind == "det":
        return (alive, remove_det(dets, key), edges, revealed)
    if kind == "grp":
        first, second = key
        partner_value = second if revealed == first else first
        return (alive, add_det(dets, partner_value),
                remove_edge(edges, key), revealed)
    return (alive, dets, edges, revealed)


# 作用：第二张动作的所有等价类。
# 输入：mid 半回合状态
# 输出：第二张可选动作的类型与键列表。
def second_actions(mid):
    alive, dets, edges, first_value = mid
    actions = [("det", value) for value in sorted(set(dets))]
    actions += [("grp", edge) for edge in sorted(set(edges))]
    if unknown_values(alive, dets, edges, first_value):
        actions.append(("unk", None))
    return actions


# 作用：第二张可能被揭示的值。
# 输入：mid 半回合状态；action 动作类型与键
# 输出：次张可能揭示的牌值元组。
def second_reveals(mid, action):
    alive, dets, edges, first_value = mid
    kind, key = action
    if kind == "det":
        return (key,)
    if kind == "grp":
        return tuple(sorted(key))
    return tuple(sorted(unknown_values(alive, dets, edges, first_value)))


# 作用：结算一回合。
# 输入：mid 半回合状态；action 动作类型与键；revealed 本次揭示牌值；mode 游戏或配对模式
# 输出：下一回合状态；single 模式配对成功时为 None。
def resolve(mid, action, revealed, mode="full"):
    alive, dets, edges, first_value = mid
    kind, key = action
    if kind == "det":
        value = key
        if value != revealed:
            raise ValueError(f"已确定位置只能揭示 {value}，不是 {revealed}")
        dets = remove_det(dets, value)
        if value != first_value:
            return (alive, dets, add_edge(edges, first_value, value))
    elif kind == "grp":
        first, second = key
        partner_value = second if revealed == first else first
        edges = remove_edge(edges, key)
        dets = add_det(dets, partner_value)
        if revealed != first_value:
            return (alive, dets, add_edge(edges, first_value, revealed))
    elif revealed != first_value:
        return (alive, dets, add_edge(edges, first_value, revealed))

    # 配对成功：两张同值一起取走；single 模式直接结束。
    if mode == "single":
        return None
    return (alive_without(alive, revealed), dets, edges)


# 作用：从“真实数组”推出玩家应当持有的信息状态。
# 输入：values 牌值数组或位置取值表；par 位置配对状态数组；removed 已移除位置
# 输出：状态三元组。
def state_from_board(values, par, removed=()):
    removed = set(removed)
    size = len(values) - 1
    pairs = size // 2
    alive = set(range(1, pairs + 1))
    dets = []
    edges = []
    seen = set()
    for position in range(1, size + 1):
        if position in removed or par[position] == -1:
            continue
        partner = par[position]
        if partner == position:
            dets.append(values[position])
        elif partner not in (0, position):
            if position in seen:
                continue
            seen.add(position)
            seen.add(partner)
            edges.append((min(values[position], values[partner]),
                          max(values[position], values[partner])))
    for value in range(1, pairs + 1):
        cards = sum(1 for position in range(1, size + 1)
                    if position not in removed and par[position] != -1
                    and values[position] == value)
        if cards == 2:
            alive.add(value)
        elif cards == 0:
            alive.discard(value)
        else:
            raise ValueError(f"值 {value} 只剩 {cards} 张，状态不合法")
    return (tuple(sorted(alive)), tuple(sorted(dets)), tuple(sorted(edges)))


