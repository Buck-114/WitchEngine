"""值重命名规范化版的最小最大求解器（等价优化，V 与原版完全相同）。

规则对牌值标签完全对称（1..n 只是名字），所以两个只差一次值重命名的状态
博弈值相同。把状态按“结构颜色”重新编号后再枚举，可以把同构状态合并掉：

    完全配对状态数    原版     规范化后
    n=4               990       99
    n=5              9484      274
    n=6             99986      754
    n=7                 —     1953
    n=8                 —     5148
    n=9                 —    13457

规范化：给每个值算颜色 =（确定次数、组内度数、是否在场、邻居颜色的多重集），
迭代到稳定，再按颜色排序重新编号 1..n。颜色相同的值可能仍有细微差别（这时
只是少合并了一些状态），但同一个状态的规范化结果是确定的，所以 V 不会错。

对外仍然按真实牌值进出：`value(state)` 会先规范化；`worst_first_reveal` /
`worst_second_reveal` 会把动作里的值换成编号、算完再换回来，所以可以直接
当魔女的“最坏情况”求解器用。

    python minimax_canonical.py --ns 1 2 3 4 5 6 7 8 9
"""
import argparse
import json
import math
from pathlib import Path
import time
from collections import Counter, defaultdict

from modes.classic.judge.info_state import (
    first_actions,
    first_reveals,
    mid_state,
    resolve,
    second_actions,
    second_reveals,
)

INF = float("inf")


# 功能：把一个状态按值重命名规范化，并返回重命名表。
# 参数：state (alive, dets, edges)。
# 返回：(规范化后的状态, {旧值: 新值})。
def canonical_with_map(state):
    alive, dets, edges = state
    values = sorted(set(alive) | set(dets)
                    | {value for edge in edges for value in edge})
    if not values:
        return ((), (), ()), {}

    det_count = Counter(dets)
    degree = Counter()
    neighbours = defaultdict(list)
    for first, second in edges:
        degree[first] += 1
        degree[second] += 1
        neighbours[first].append(second)
        neighbours[second].append(first)

    color = {
        value: (det_count.get(value, 0), degree.get(value, 0),
                1 if value in alive else 0)
        for value in values
    }
    for _ in range(len(values)):
        refined = {
            value: (color[value],
                    tuple(sorted(color[other]
                                 for other in neighbours[value])))
            for value in values
        }
        if all(refined[value] == color[value] for value in values):
            break
        color = refined

    order = sorted(values, key=lambda value: color[value])
    rename = {value: index + 1 for index, value in enumerate(order)}
    renamed_edges = []
    for first, second in edges:
        new_first, new_second = rename[first], rename[second]
        renamed_edges.append((min(new_first, new_second),
                              max(new_first, new_second)))
    return ((tuple(sorted(rename[value] for value in alive)),
             tuple(sorted(rename[value] for value in dets)),
             tuple(sorted(renamed_edges))), rename)


# 功能：只取规范化后的状态。
def canonical(state):
    return canonical_with_map(state)[0]


# 功能：把动作里的牌值换成规范化后的编号。
def map_action(action, rename):
    kind, key = action
    if kind == "det":
        return (kind, rename[key])
    if kind == "grp":
        return (kind, tuple(sorted(rename[value] for value in key)))
    return action


# 功能：把规范化编号换回真实牌值。
def unmap_value(rename, value):
    for old, new in rename.items():
        if new == value:
            return old
    raise KeyError(value)


# 功能：查 id 时容忍“非规范化状态”——先规范化再查。
class _CanonicalIds(dict):
    def __missing__(self, state):
        return self[canonical(state)]


class CanonicalSolver:
    """和原版同一套转移，只是每个状态先规范化再入图。"""

    def __init__(self, n, mode="full"):
        self.n = n
        self.mode = mode
        self.start = (tuple(range(1, n + 1)), (), ())
        self.states = [self.start]
        self.ids = _CanonicalIds({self.start: 0})
        cursor = 0
        while cursor < len(self.states):
            state = self.states[cursor]
            cursor += 1
            if not state[0]:
                continue
            for action in first_actions(state):
                for revealed in first_reveals(state, action):
                    mid = mid_state(state, action, revealed)
                    for second in second_actions(mid):
                        for second_revealed in second_reveals(mid, second):
                            following = resolve(mid, second,
                                                second_revealed, mode)
                            if following is None:
                                continue
                            following = canonical(following)
                            if following not in self.ids:
                                self.ids[following] = len(self.states)
                                self.states.append(following)
        self._value_iteration()

    # 功能：一个半回合状态的价值（玩家选第二张，魔女选揭示值）。
    def _turn_value(self, mid, values):
        worst = INF
        for second in second_actions(mid):
            outcome = 1.0
            for revealed in second_reveals(mid, second):
                following = resolve(mid, second, revealed, self.mode)
                if following is None:
                    continue
                successor = values[canonical(following)]
                if successor == INF:
                    outcome = INF
                    break
                outcome = max(outcome, 1.0 + successor)
            worst = min(worst, outcome)
        return worst

    # 功能：值迭代求最小最大不动点。
    def _value_iteration(self):
        values = {state: (0.0 if not state[0] else INF)
                  for state in self.states}
        changed = True
        while changed:
            changed = False
            for state in self.states:
                if not state[0]:
                    continue
                best = INF
                for action in first_actions(state):
                    worst = 0.0
                    for revealed in first_reveals(state, action):
                        mid = mid_state(state, action, revealed)
                        worst = max(worst, self._turn_value(mid, values))
                        if worst == INF:
                            break
                    best = min(best, worst)
                if best < values[state]:
                    values[state] = best
                    changed = True
        self.values = values

    # 功能：查任意状态的值（先规范化）。
    def value(self, state):
        return self.values[canonical(state)]

    # 功能：最坏揭示（第一张），按真实牌值进出。
    def worst_first_reveal(self, state, action):
        canonical_state, rename = canonical_with_map(state)
        mapped = map_action(action, rename)
        best, chosen = -1.0, None
        for revealed in first_reveals(canonical_state, mapped):
            mid = mid_state(canonical_state, mapped, revealed)
            value = self._turn_value(mid, self.values)
            if value > best:
                best, chosen = value, revealed
        return unmap_value(rename, chosen)

    # 功能：最坏揭示（第二张），按真实牌值进出。
    # 说明：mid 是 (alive, dets, edges, first_value) 四元组。
    def worst_second_reveal(self, mid, action):
        alive, dets, edges, first_value = mid
        canonical_state, rename = canonical_with_map((alive, dets, edges))
        canonical_mid = canonical_state + (rename[first_value],)
        mapped = map_action(action, rename)
        best, chosen = -1.0, None
        for revealed in second_reveals(canonical_mid, mapped):
            following = resolve(canonical_mid, mapped, revealed, self.mode)
            value = (1.0 if following is None
                     else 1.0 + self.values[canonical(following)])
            if value > best:
                best, chosen = value, revealed
        return unmap_value(rename, chosen)


def main():
    parser = argparse.ArgumentParser(description="规范化求解器：理论界 V(n)")
    parser.add_argument("--ns", type=int, nargs="+",
                        default=[1, 2, 3, 4, 5, 6, 7, 8, 9])
    parser.add_argument("--modes", nargs="+", default=["full"],
                        choices=["full", "single"])
    parser.add_argument("--output-dir", type=Path,
                        help="Export one val/par/V JSONL file per mode and n")
    parser.add_argument("--force", action="store_true",
                        help="Replace existing exports")
    args = parser.parse_args()
    if args.output_dir is not None:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for mode in args.modes:
            for n in args.ns:
                path = args.output_dir / f"{mode}_n{n}.jsonl"
                if path.exists() and not args.force:
                    parser.error(f"Output exists: {path}; use --force to replace")

    print(f"{'n':>3} {'mode':<6} {'V':>4} {'3n-2':>5} {'2n':>4} "
          f"{'状态数':>8} {'耗时':>7}")
    for mode in args.modes:
        for n in args.ns:
            started = time.time()
            solver = CanonicalSolver(n, mode)
            value = solver.value(solver.start)
            if args.output_dir is not None:
                from fit_board_state import board_from_info_state
                path = args.output_dir / f"{mode}_n{n}.jsonl"
                temporary = path.with_suffix(".jsonl.tmp")
                count = 0
                with temporary.open("w", encoding="utf-8", newline="\n") as stream:
                    for state in sorted(solver.states):
                        target = solver.values[state]
                        if not state[0] or not math.isfinite(target):
                            continue
                        board = board_from_info_state(n, *state)
                        stream.write(json.dumps(
                            {"val": board.val, "par": board.par, "V": int(target)},
                            separators=(",", ":"), allow_nan=False,
                        ) + "\n")
                        count += 1
                temporary.replace(path)
                print(f"Exported {count} states: {path}", flush=True)
            print(f"{n:>3} {mode:<6} {value:>4.0f} {3 * n - 2:>5} {2 * n:>4} "
                  f"{len(solver.states):>8} {time.time() - started:6.1f}s")


if __name__ == "__main__":
    main()
