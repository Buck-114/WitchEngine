"""端口与 agent 的测试：工厂、手操占位、遗忘、golden trace。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modes.classic.agent.greedy import (
    FullClearGreedy,
    MemorySlots,
    PLAYER_TIERS,
    SinglePairGreedy,
    WITCH_DIFFICULTIES,
    make_curve,
)
from modes.classic.agent.greedy.witch import HeuristicWitch, WitchAgent
from modes.classic.agent.greedy.witch.heuristic import WEIGHTS_SINGLE, features_single
from modes.classic.judge.info_state import (
    first_reveals,
    mid_state,
    resolve,
    second_actions,
    second_reveals,
    state_from_board,
)
from modes.classic.agent.manual import ManualInputRequired, ManualPlayer, ManualWitch
from modes.classic.judge import Judge, create_player, create_witch, run_game
from modes.classic.judge.ports import PlayerPort, WitchPort

TRACES = Path(__file__).with_name("golden_traces.json")


# 功能：工厂按模式建端口，贪心 agent 与遗忘曲线正确接入。
def check_factory():
    player = create_player("full", 8, seed=1)
    assert isinstance(player, PlayerPort)
    assert isinstance(player.agent, FullClearGreedy)
    assert player.agent.pair_count == 4
    assert player.agent.forget_probability is None
    assert player.removes_matched is True

    curve = make_curve(1, 6, 1.2, 8)
    player = create_player(
        "single", 8, seed=1, forget_probability=curve)
    assert isinstance(player.agent, SinglePairGreedy)
    assert player.agent.forget_probability is curve
    assert player.removes_matched is False

    player = create_player("full", 8, seed=1)
    assert player.agent.forget_probability is None

    witch = create_witch(8, p_swap=0.75, seed=1)
    assert witch.agent.swap_probability == 0.75

    for bad_mode in ("bogus", None):
        try:
            create_player(bad_mode, 8)
        except ValueError:
            pass
        else:
            raise AssertionError(f"未知模式没有被拒绝：{bad_mode}")

    try:
        create_player("full", 7)
    except ValueError:
        pass
    else:
        raise AssertionError("奇数牌数没有被拒绝")

    try:
        create_player("full", 8, kind="ai")
    except NotImplementedError:
        pass
    else:
        raise AssertionError("AI 占位应该抛 NotImplementedError")

    for probability in (-0.1, 1.1):
        try:
            create_witch(8, p_swap=probability)
        except ValueError:
            pass
        else:
            raise AssertionError(f"非法概率没有被拒绝：{probability}")


# 功能：玩家/魔女都只有一个端口，手操占位可替换 agent。
def check_ports():
    player = create_player("full", 8, kind="manual")
    assert isinstance(player, PlayerPort)
    assert isinstance(player.agent, ManualPlayer)
    assert player.removes_matched is True
    try:
        player.first()
    except ManualInputRequired:
        pass
    else:
        raise AssertionError("手操没有输入时应该等待")

    player.agent.click(1)
    player.agent.click(2)
    assert player.first() == 1
    player.observe(3)
    assert player.second() == 2
    player.observe(4)
    player.result(1)
    assert player.step_count == 1
    assert player.active_positions == list(range(3, 9))

    player = create_player("single", 8, kind="manual")
    assert player.removes_matched is False

    witch = create_witch(8, seed=1)
    assert isinstance(witch, WitchPort)
    assert isinstance(witch.agent, WitchAgent)

    witch = create_witch(8, kind="manual")
    assert isinstance(witch, WitchPort)
    assert isinstance(witch.agent, ManualWitch)
    assert witch.finished() is False
    try:
        witch.open_turn()
    except ManualInputRequired:
        pass
    else:
        raise AssertionError("手操魔女占位应该等待")

    try:
        create_witch(8, kind="ai")
    except NotImplementedError:
        pass
    else:
        raise AssertionError("AI 魔女占位应该抛 NotImplementedError")


# 功能：记忆下标取最小空闲值，释放后可复用。
def check_memory_slots():
    slots = MemorySlots()
    assert slots.assign(5) == 1
    assert slots.assign(3) == 2
    assert slots.assign(5) == 1
    slots.release(5)
    assert slots.assign(9) == 1
    assert slots.index(3) == 2
    assert slots.index(99) == 0
    slots.clear()
    assert slots.index(3) == 0


# 功能：唯一遗忘曲线的边界与中间段。
def check_curves():
    curve = make_curve(2, 6, 1.2, 8)
    assert curve(2, 99) == 0.0          # 前 a 个必不忘
    assert curve(3, 0) == 0.0           # 刚更新，不忘
    assert curve(3, 6) == 1.0           # b 回合后必忘
    assert 0.0 < curve(3, 1) < 1.0
    assert 0.0 < curve(8, 5) < 1.0

    # 记忆排位越靠后、年龄越大，中间概率越高。
    assert curve(4, 2) > curve(3, 2)
    assert curve(3, 2) > curve(3, 1)

    # 磨光后靠近 b 不再出现概率突跳。
    assert curve(3, 5.99) > 0.99
    assert curve(3, 0.001) < 0.001
    assert abs(curve(3, 6) - curve(3, 5.99)) < 0.01

    # k 越大，记忆排位对概率的影响越明显（同 rank 下概率更高）。
    assert make_curve(2, 6, 2.0, 8)(3, 1) > curve(3, 1)

    for args in ((-1, 6, 1.0, 8), (2, -1, 1.0, 8),
                 (2, 6, 0.0, 8), (2, 6, 1.0, 0)):
        try:
            make_curve(*args)
        except ValueError:
            pass
        else:
            raise AssertionError(f"非法曲线参数没有被拒绝：{args}")


# 功能：完全配对在回合开始的遗忘会连搭档一起忘。
def check_full_forgetting():
    always = lambda ind, age: 1.0 if age >= 1 else 0.0  # noqa: E731
    greedy = FullClearGreedy(2, seed=0, forget_probability=always)
    greedy.observe(1, 1)
    greedy.observe(2, 2)
    greedy.end_turn(False, (1, 2))
    assert set(greedy.known_values) == {1, 2}

    greedy.choose_first([1, 2, 3, 4], step=1)
    assert 1 not in greedy.known_values
    assert 2 not in greedy.known_values
    assert greedy.pair_map[1] == 0
    assert greedy.pair_map[2] == 0


# 功能：单次配对在回合结束时掷遗忘，刚翻的两张不会同回合被忘。
def check_single_forgetting():
    always = lambda ind, age: 1.0 if age >= 1 else 0.0  # noqa: E731
    greedy = SinglePairGreedy(2, seed=0, forget_probability=always)
    greedy.observe(1, 1)
    greedy.observe(2, 2)
    greedy.end_turn(False, (1, 2))
    assert set(greedy.known_values) == {1, 2}

    greedy.choose_first([1, 2, 3, 4], step=1)
    greedy.observe(3, 1)
    greedy.observe(4, 2)
    greedy.end_turn(False, (3, 4))
    assert 1 not in greedy.known_values
    assert 2 not in greedy.known_values
    assert 3 in greedy.known_values
    assert 4 in greedy.known_values


# 功能：重放当前随机选牌录制的决策序列，确认行为稳定。
def check_golden_traces():
    traces = json.loads(TRACES.read_text(encoding="utf-8"))
    assert len(traces) >= 8
    for trace in traces:
        player = create_player(
            trace["mode"], 2 * trace["n"], seed=trace["seed"])
        for index, turn in enumerate(trace["turns"]):
            first, first_value, second, second_value, matched = turn
            assert player.first() == first, (
                trace["mode"], trace["n"], index)
            player.observe(first_value)
            assert player.second() == second, (
                trace["mode"], trace["n"], index)
            player.observe(second_value)
            player.result(1 if matched else 0)
        if trace["mode"] == "full":
            assert not player.active_positions, (trace["n"], trace["seed"])


# 功能：带遗忘也能跑完两种模式。
def check_forgetting_games():
    for mode in ("full", "single"):
        for n in (2, 3, 4, 5):
            for seed in range(5):
                size = 2 * n
                stats = run_game(
                    size,
                    create_player(
                        mode, size, seed,
                        forget_probability=make_curve(
                            0, 6, 1.2, size)),
                    create_witch(size, seed=seed, mode=mode),
                    mode=mode, max_turns=300)
                assert stats["error"] is None, (
                    mode, n, seed, stats["error"])
                assert stats["won"], (mode, n, seed, stats)


# 功能：两种模式各有一套分层，难度越高平均回合越低；遗忘参数都满足约束。
def check_tiers():
    for mode in ("full", "single"):
        tiers = PLAYER_TIERS[mode]
        assert [tier.name for tier in tiers] == [
            "休闲", "简单", "普通", "困难", "地狱"]
        # 前几档靠遗忘分强度；full 的困难/地狱不遗忘，single 只有地狱不遗忘。
        expected_forget = ([True, True, True, False, False] if mode == "full"
                           else [True, True, True, True, False])
        assert [tier.forget for tier in tiers] == expected_forget, mode
        # 地狱是新 AI，其余是“去掉 XXY 优化”的那套。
        assert tiers[-1].policy == "new", mode
        assert all(tier.policy == "old_xxy" for tier in tiers[:-1]), mode
        # 遗忘档：a >= 2、b >= 2；越难记得越久（full 拉大 a、single 拉大 b）。
        forgetful = [tier for tier in tiers if tier.forget]
        assert all(tier.a >= 2 and tier.b >= 2 for tier in forgetful), mode
        if mode == "full":
            assert [tier.a for tier in forgetful] == sorted(
                tier.a for tier in forgetful), mode
        else:
            assert [tier.b for tier in forgetful] == sorted(
                tier.b for tier in forgetful), mode
        for tier in tiers:
            curve = make_curve(tier.a, tier.b, tier.k, 16)
            assert curve(0, 0) == 0.0
            expected = 0.0 if tier.a >= 16 else 1.0
            assert curve(16, tier.b) == expected, (mode, tier)


# 功能：魔女难度表：两个型号 + 单调的难度旋钮。
def check_witch_tiers():
    assert [difficulty.name for difficulty in WITCH_DIFFICULTIES] == [
        "休闲", "简单", "普通", "困难", "地狱"]
    plain = [d for d in WITCH_DIFFICULTIES if d.kind == "plain"]
    search = [d for d in WITCH_DIFFICULTIES if d.kind == "search"]
    assert [d.name for d in plain] == ["休闲", "简单"]
    assert [d.name for d in search] == ["普通", "困难", "地狱"]
    # 休闲 / 简单：不搜索、不调值，只靠回合末换牌 0 / 0.5。
    assert [d.swap_probability for d in plain] == [0.0, 0.5]
    assert all(d.blunder == 0.0 for d in plain)
    # 普通 / 困难 / 地狱：搜索型号不做回合末换牌，难度靠 blunder 递减。
    assert all(d.swap_probability == 0.0 for d in search)
    blunders = [d.blunder for d in search]
    assert blunders == sorted(blunders, reverse=True), blunders
    assert blunders[-1] == 0.0
    for difficulty in WITCH_DIFFICULTIES:
        assert 0.0 <= difficulty.swap_probability <= 1.0
        assert 0.0 <= difficulty.blunder <= 1.0
        assert difficulty.temperature >= 0.0


# 功能：手工搭一个单次配对玩家的记忆状态。
# 参数：n 对数；dets [(位置, 值)] 已确定牌；groups [((位置, 位置), (值, 值))]。
# 返回：SinglePairGreedy，不让它遗忘。
def make_single_agent(n, dets=(), groups=()):
    greedy = SinglePairGreedy(n, seed=0)
    for position, value in dets:
        greedy.pair_map[position] = position
        greedy.known_values[position] = value
        greedy.group_value_sets[position] = {value}
    for (first, second), values in groups:
        greedy.pair_map[first] = second
        greedy.pair_map[second] = first
        greedy.group_value_sets[
            (min(first, second), max(first, second))] = set(values)
        greedy.known_values[first] = values[0]
        greedy.known_values[second] = values[1]
    return greedy


# 功能：单次配对的 case 顺序（XX / XXY / XYXZ / XChosenXY / 探索）。
def check_single_cases():
    active = [1, 2, 3, 4, 5, 6]

    # ① XX：两张确定牌同值，直接配掉。
    for _ in range(8):
        greedy = make_single_agent(3, dets=((1, 1), (2, 1)))
        first = greedy.choose_first(active, 0)
        second = greedy.choose_second(active, first, 1)
        assert {first, second} == {1, 2}, (first, second)

    # ② XXY：确定 1 + 组 (1, 2) → 先翻组里一张；揭出 1 就配确定牌。
    for _ in range(8):
        greedy = make_single_agent(
            3, dets=((1, 1),), groups=(((2, 3), (1, 2)),))
        first = greedy.choose_first(active, 0)
        assert first in (2, 3), first
        assert greedy.choose_second(active, first, 1) == 1

    # 同一局面揭出 2 时不能去翻第一张的搭档（那一组会被原地重做）。
    for _ in range(8):
        greedy = make_single_agent(
            3, dets=((1, 1),), groups=(((2, 3), (1, 2)),))
        first = greedy.choose_first(active, 0)
        second = greedy.choose_second(active, first, 2)
        assert second not in (first, greedy.pair_map[first]), (first, second)

    # ③ XYXZ：两组共享 1 → 先翻其中一组；揭出 1 就去另一组。
    for _ in range(8):
        greedy = make_single_agent(
            3, groups=(((1, 2), (1, 2)), ((3, 4), (1, 3))))
        first = greedy.choose_first(active, 0)
        assert first in (1, 2, 3, 4), first
        second = greedy.choose_second(active, first, 1)
        expected = (3, 4) if first in (1, 2) else (1, 2)
        assert second in expected, (first, second)
        # 第一张从组里翻出来时，第二张也绝不翻它的搭档。
        assert second != greedy.pair_map[first], (first, second)

    # ④ 探索 + XChosenXY：没有 case 时翻没定位的牌；首张 1 的副本在 (1, 2)
    #    组里，第二张就翻那一组。
    for _ in range(8):
        greedy = make_single_agent(3, groups=(((1, 2), (1, 2)),))
        first = greedy.choose_first(active, 0)
        assert first in (3, 4, 5, 6), first
        second = greedy.choose_second(active, first, 1)
        assert second in (1, 2), second


# 功能：单次配对在强魔女下的最坏回合数不超过 (n+1)//2 + 3。
def check_single_bound():
    for n in (2, 3, 4, 5, 6, 8):
        bound = (n + 1) // 2 + 3
        for seed in range(10):
            stats = run_game(
                2 * n,
                create_player("single", 2 * n, seed),
                create_witch(2 * n, p_swap=0.5,
                             seed=seed, mode="single"),
                mode="single", max_turns=100)
            assert stats["error"] is None, (n, seed, stats["error"])
            assert stats["won"], (n, seed, stats)
            assert stats["turns"] <= bound, (n, seed, stats, bound)


# 功能：single 搜索魔女的打分维度对得上，且能把默认玩家拖到理论界。
# 说明：界来自 n=2..6 的精确 V（fit_single.py），玩家本身在 n<=10 是最优的，
#      所以“每局正好等于界”就是搜索魔女每步都做对。
def check_single_search_witch():
    state = ((1, 2, 3), (1,), ())
    assert len(WEIGHTS_SINGLE) == len(features_single(state))
    for n in (3, 4, 5, 6, 7, 8):
        bound = (n + 1) // 2 + 3
        for seed in range(5):
            stats = run_game(
                2 * n,
                create_player("single", 2 * n, seed),
                create_witch(2 * n, seed=seed, mode="single", search=True,
                             p_swap=0.5, top_k=1),
                mode="single", max_turns=100)
            assert stats["error"] is None, (n, seed, stats["error"])
            assert stats["won"], (n, seed, stats)
            assert stats["turns"] == bound, (n, seed, stats, bound)


# 功能：难度分档的“前 k 名随机”在并列分里也要随机，不能按揭示值截断。
# 说明：旧实现直接 sort((分数, 揭示值))，同分时永远取最大的几个值——k=2/3
#      的难度差里就混进了“总翻大牌”的偏置；现在同分候选机会均等。
def check_heuristic_tiebreak():
    scored = [(1.0, 1), (1.0, 2), (1.0, 3), (0.0, 4)]
    top_one = HeuristicWitch(4, seed=0, mode="single", top_k=1)
    seen = {top_one._pick_top(scored) for _ in range(100)}
    assert seen == {1, 2, 3}, seen
    top_two = HeuristicWitch(4, seed=0, mode="single", top_k=2)
    seen = {top_two._pick_top(scored) for _ in range(200)}
    assert seen == {1, 2, 3}, seen


# 功能：评估搜索的展开回合数可选，且加深不改变对局强度（已经打到界）。
def check_search_depth():
    for mode, n, expected in (("single", 3, 5), ("full", 3, 7)):
        for depth in (1, 2):
            stats = run_game(
                2 * n,
                create_player(mode, 2 * n, 0),
                create_witch(2 * n, seed=0, mode=mode, search=True,
                             p_swap=0.5, top_k=1,
                             depth=depth),
                mode=mode, max_turns=100)
            assert stats["error"] is None, (mode, depth, stats["error"])
            assert stats["won"], (mode, depth, stats)
            assert stats["turns"] == expected, (mode, depth, stats)


# 功能：魔女的动作 = 和场上一张合法牌对换（≤2n 个目标，含“不换”）。
def check_witch_swap_model():
    witch = HeuristicWitch(8, seed=0, mode="single")     # n=4，8 张牌
    # 都没翻过：位置 1 能跟其他 par==0 位置换，也能不换。
    targets = witch._swap_targets(1)
    assert targets[0] is None
    assert set(targets[1:]) == {2, 3, 4, 5, 6, 7, 8}
    # 确定牌：值不可变，只能不换。
    witch.par[3] = 3
    assert witch._swap_targets(3) == [None]
    # 配对组：只能跟搭档换；被冻结（第一张的组）时不能换。
    witch.par[4], witch.par[5] = 5, 4
    assert witch._swap_targets(4) == [None, 5]
    assert witch._swap_targets(4, {5}) == [None]
    # 对换确实换了两张牌的值。
    before = (witch.values[1], witch.values[2])
    witch._swap(1, 2)
    assert (witch.values[1], witch.values[2]) == before[::-1]
    # 同揭示值的多个目标只留第一个，候选按揭示值升序（与旧枚举一致）。
    witch.values = [0, 1, 1, 2, 2, 3, 3, 4, 4]
    witch.par = [0] * 9
    assert witch._value_targets(1) == [
        (1, None), (2, 3), (3, 5), (4, 7)]


# 功能：第一张用 max-min（玩家第二张取最坏），第二张只用 max。
# 说明：选一块“max-min 与 max-max 不同”的牌面：位置 1 揭 4 会让玩家立刻
#      配成（0 分），揭 2 才是 max-min 的最优；第二张在组值 {1,3} 里取分高的。
def check_witch_maxmin():
    def score(state):
        if state is None:
            return 0.0
        return sum(weight * value for weight, value in
                   zip(WEIGHTS_SINGLE, features_single(state)))

    def best_keys(table):
        best = max(table.values())
        return {key for key, value in table.items()
                if abs(value - best) < 1e-9}

    witch = HeuristicWitch(8, seed=0, mode="single", top_k=1)
    witch.values = [0, 2, 2, 3, 4, 3, 1, 4, 1]
    witch.par = [0, 0, 6, 8, 4, 5, 2, 0, 3]

    state = state_from_board(witch.values, witch.par, ())
    action = ("unk", None)
    minima = {}
    for revealed in first_reveals(state, action):
        mid = mid_state(state, action, revealed)
        minima[revealed] = min(
            max(score(resolve(mid, second, answer, "single"))
                for answer in second_reveals(mid, second))
            for second in second_actions(mid))
    assert minima[4] == 0.0, minima          # 揭 4 玩家能马上配成
    assert minima[2] > minima[4], minima
    assert witch.choose_first(1) in best_keys(minima)

    mid = mid_state(state, action, 2)
    group = ("grp", (1, 3))
    leaves = {answer: score(resolve(mid, group, answer, "single"))
              for answer in second_reveals(mid, group)}
    assert witch.choose_second(3, 2, 1) in best_keys(leaves)


# 功能：魔女的数组只允许两种改动：给出数组时跟玩家选定的一张对换一次；
#      回合结束时把玩家这一回合选的两张对换（失败回合），配成则按模式取走。
def check_witch_swap_only():
    def changed(before, after):
        return [p for p in range(1, len(before)) if before[p] != after[p]]

    def one_swap(before, after, position):
        diff = changed(before, after)
        if not diff:
            return True
        if len(diff) != 2 or position not in diff:
            return False
        other = diff[0] if diff[1] == position else diff[1]
        return (after[position] == before[other]
                and after[other] == before[position])

    for mode in ("full", "single"):
        for search in (False, True):
            for seed in range(5):
                size = 8
                judge = Judge(size, mode)
                player = create_player(mode, size, seed)
                witch = create_witch(size, seed=seed, mode=mode,
                                     search=search)
                head = witch.open_turn()
                judge.submit(head)
                values = list(head[0])
                par = list(head[1])
                while not judge.finished and not witch.finished():
                    first = player.first()
                    array = witch.after_pick(first)
                    assert array[1] == par, (mode, search, seed, "par")
                    assert one_swap(values, array[0], first), (
                        mode, search, seed, "first", first)
                    judge.pick(first)
                    judge.submit(array)
                    player.observe(judge.value())
                    values = list(array[0])

                    second = player.second()
                    array = witch.after_pick(second)
                    assert array[1] == par, (mode, search, seed, "par")
                    assert one_swap(values, array[0], second), (
                        mode, search, seed, "second", second)
                    judge.pick(second)
                    judge.submit(array)
                    player.observe(judge.value())
                    values = list(array[0])
                    verdict = judge.verdict()
                    player.result(verdict)
                    witch.close_turn(verdict, (first, second))
                    head = witch.open_turn()
                    par = list(head[1])
                    diff = changed(values, head[0])
                    if verdict == 1 and mode == "full":
                        assert set(diff) <= {first, second}, diff
                        assert head[0][first] == -1
                        assert head[0][second] == -1
                    elif verdict == 1:
                        assert not diff, (mode, search, seed, diff)
                    else:
                        assert not diff or (
                            set(diff) == {first, second}
                            and head[0][first] == values[second]
                            and head[0][second] == values[first]), (
                            mode, search, seed, diff)
                    values = list(head[0])
                    if judge.finished or witch.finished():
                        break
                    judge.submit(head)


# 功能：端口 / agent 的输入输出契约（谁在什么时候能调什么、报什么错）。
def check_port_contracts():
    player = create_player("full", 8, seed=0)
    assert player.removes_matched is True
    assert player.active_positions == list(range(1, 9))
    for call in (player.second, lambda: player.observe(1),
                 lambda: player.result(0)):
        try:
            call()
        except RuntimeError:
            pass
        else:
            raise AssertionError("还没翻第一张就调用后续接口应该报错")
    first = player.first()
    try:
        player.first()
    except RuntimeError:
        pass
    else:
        raise AssertionError("上一回合没结算就翻第一张应该报错")
    player.observe(1)
    try:
        player.observe(2)
    except RuntimeError:
        pass
    else:
        raise AssertionError("还没选第二张就收第二张的值应该报错")
    second = player.second()
    player.observe(2)
    player.result(1)
    assert player.step_count == 1
    expected = [p for p in range(1, 9) if p not in (first, second)]
    assert player.active_positions == expected

    manual = ManualPlayer()
    manual.click(99)
    try:
        manual.choose_first([1, 2, 3, 4], 0)
    except ValueError:
        pass
    else:
        raise AssertionError("手操点了不在场上的位置应该报错")
    manual.click(1)
    manual.click(1)
    manual.choose_first([1, 2, 3, 4], 0)
    try:
        manual.choose_second([1, 2, 3, 4], 1, 1)
    except ValueError:
        pass
    else:
        raise AssertionError("手操两次点同一个位置应该报错")

    witch = create_witch(8, seed=0, mode="full")
    array = witch.open_turn()
    assert len(array[0]) == len(array[1]) == 9
    assert witch.finished() is False
    after = witch.after_pick(1)
    assert after[1] == array[1]

    fixed = create_witch(4, seed=0, mode="full")
    fixed.agent.values = [0, 1, 2, 2, 1]
    fixed.agent.par = [0] * 5
    fixed.close_turn(0, (1, 2))
    assert fixed.agent.values == [0, 1, 2, 2, 1]      # 默认不换
    swapped = WitchAgent(4, 1.0, seed=0, mode="full")
    swapped.values = [0, 1, 2, 2, 1]
    swapped.par = [0] * 5
    swapped.close_turn(0, (1, 2))
    assert swapped.values == [0, 2, 1, 2, 1]          # 必换

    gone = WitchAgent(4, seed=0, mode="full")
    gone.values = [0, -1, -1, -1, -1]
    gone.par = [0, -1, -1, -1, -1]
    gone.removed = {1, 2, 3, 4}
    assert gone.finished() is True


# 功能：测试入口。
def main():
    failed = 0
    for name, check in (("factory", check_factory),
                        ("ports", check_ports),
                        ("port_contracts", check_port_contracts),
                        ("memory_slots", check_memory_slots),
                        ("curves", check_curves),
                        ("tiers", check_tiers),
                        ("witch_tiers", check_witch_tiers),
                        ("full_forgetting", check_full_forgetting),
                        ("single_forgetting", check_single_forgetting),
                        ("single_cases", check_single_cases),
                        ("single_bound", check_single_bound),
                        ("single_search_witch", check_single_search_witch),
                        ("search_depth", check_search_depth),
                        ("heuristic_tiebreak", check_heuristic_tiebreak),
                        ("witch_swap_model", check_witch_swap_model),
                        ("witch_swap_only", check_witch_swap_only),
                        ("witch_maxmin", check_witch_maxmin),
                        ("golden_traces", check_golden_traces),
                        ("forgetting_games", check_forgetting_games)):
        try:
            check()
        except AssertionError as error:
            failed += 1
            print(f"FAIL {name}: {error}")
        else:
            print(f"OK   {name}")
    print("all passed" if failed == 0 else f"{failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
