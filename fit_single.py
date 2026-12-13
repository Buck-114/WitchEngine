"""用精确最小最大拟合单次配对的状态打分 ``h(状态) ≈ V``。

流程（纯离线，运行时不依赖本脚本）：

1. 枚举 single 模式的信息状态 ``(dets, edges)``，n = 2..6；
2. 逐层求“玩家能在 k 回合内配成”的最小 k（bounded-horizon min-max，
   见 ``core.info_state`` 的状态转移），得到精确 V；
3. 用 ``heuristic.features_single`` 的计数特征对 V 做最小二乘，
   得到 ``WEIGHTS_SINGLE``；
4. 可选地检查“魔女第二张揭示值”的决策：用拟合的 h 与精确 V 比，
   报告次优比例 / 平均 regret；
5. ``--write`` 把权重写回 ``agent/greedy/witch/heuristic.py``。

    python fit_single.py                 # n=2..6，拟合并打印
    python fit_single.py --ns 2 3 4 5    # 只拟小 n
    python fit_single.py --write         # 顺便写回 heuristic.py

注意：h 是“局面排序”用的打分（魔女比较同一回合的几个叶子），不是校准的
回合数预测；拟合残差主要落在探索期（那里所有揭示值对称，排序无所谓）。
"""
import argparse
import itertools
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modes.classic.agent.greedy.witch.heuristic import features_single  # noqa: E402
from modes.classic.judge.info_state import (  # noqa: E402
    first_actions,
    first_reveals,
    mid_state,
    resolve,
    second_actions,
    second_reveals,
)


# 功能：single 模式全部可表示的信息状态。
# 参数：n 对数。
# 返回：{(dets, edges)}；dets 是值元组，edges 是值对元组。
def state_space(n):
    """Enumerate legal states without constructing illegal edge combinations."""
    states = set()

    def partner_multisets(first, available, count, min_second=None,
                          prefix=()):
        if count == 0:
            yield prefix
            return
        if min_second is None:
            min_second = first + 1
        for second in range(min_second, n + 1):
            if available[second] <= 0:
                continue
            available[second] -= 1
            yield from partner_multisets(
                first, available, count - 1, second,
                prefix + ((first, second),),
            )
            available[second] += 1

    def build_edges(first, available, edges):
        while first <= n and available[first] == 0:
            first += 1
        if first > n:
            yield tuple(edges)
            return
        # Leave any number of this value's remaining cards unknown, or pair
        # them with later values. Partners are nondecreasing, so each edge
        # multiset is produced exactly once.
        cap = available[first]
        for degree in range(cap + 1):
            old = available[first]
            available[first] = 0
            for added in partner_multisets(first, available, degree):
                yield from build_edges(
                    first + 1, available, edges + list(added)
                )
            available[first] = old

    for det_counts in itertools.product(range(3), repeat=n):
        remaining = {value: 2 - det_counts[value - 1]
                     for value in range(1, n + 1)}
        dets = tuple(value for value in range(1, n + 1)
                     for _ in range(det_counts[value - 1]))
        for edges in build_edges(1, remaining, []):
            states.add((dets, edges))
    return states


# 功能：半回合状态能不能在“上一层”已经赢下。
def _mid_winnable(mid, previous, cache):
    cached = cache.get(mid)
    if cached is not None:
        return cached
    result = False
    for action in second_actions(mid):
        ok = True
        for revealed in second_reveals(mid, action):
            following = resolve(mid, action, revealed, "single")
            if following is None:
                continue
            if not previous.get((following[1], following[2]), False):
                ok = False
                break
        if ok:
            result = True
            break
    cache[mid] = result
    return result


# 功能：精确 V：从每个状态出发，玩家最少几回合能保证配成。
# 参数：n 对数；max_k 层数上限。
# 返回：{(dets, edges): k}。
def exact_values(n, max_k=40):
    alive = tuple(range(1, n + 1))
    states = list(state_space(n))
    won = {state: False for state in states}
    value = {}
    for k in range(1, max_k + 1):
        previous = dict(won)
        cache = {}
        changed = False
        for state in states:
            if previous[state]:
                continue
            ok_any = False
            for action in first_actions((alive,) + state):
                ok = True
                for revealed in first_reveals((alive,) + state, action):
                    mid = mid_state((alive,) + state, action, revealed)
                    if not _mid_winnable(mid, previous, cache):
                        ok = False
                        break
                if ok:
                    ok_any = True
                    break
            if ok_any:
                won[state] = True
                value[state] = k
                changed = True
        if not changed:
            break
    missing = [state for state in states if state not in value]
    if missing:
        raise RuntimeError(f"n={n} 还有 {len(missing)} 个状态没赢下")
    return value


# 功能：按模式的特征做最小二乘。
def fit(values, ns):
    rows, targets = [], []
    for n in ns:
        alive = (tuple(range(1, n + 1)),)
        for state, target in values[n].items():
            rows.append(feature_fn(alive + state))
            targets.append(float(target))
    matrix = np.array(rows, dtype=float)
    target = np.array(targets, dtype=float)
    weights, *_ = np.linalg.lstsq(matrix, target, rcond=None)
    error = matrix @ weights - target
    report = {
        "samples": len(target),
        "rmse": float(np.sqrt((error ** 2).mean())),
        "max_error": float(np.abs(error).max()),
        "within_1": float((np.abs(error) <= 1.0).mean()),
    }
    return [float(value) for value in weights], report


# 功能：魔女“第二张揭示值”的决策质量：拟合 h 与精确 V 比。
# 返回：(决策数, 次优数, 平均 regret, 最大 regret)。
def policy_check(values, ns, weights):
    weights = np.array(weights)
    total = wrong = 0
    regret_sum = worst = 0.0
    for n in ns:
        alive = tuple(range(1, n + 1))
        table = values[n]
        for state in table:
            for action in first_actions((alive,) + state):
                for first_value in first_reveals((alive,) + state, action):
                    mid = mid_state((alive,) + state, action, first_value)
                    for action2 in second_actions(mid):
                        options = []
                        for revealed in second_reveals(mid, action2):
                            following = resolve(mid, action2, revealed,
                                                "single")
                            if following is None:
                                options.append((0.0, 0.0))
                                continue
                            exact = 1.0 + table[(following[1],
                                                 following[2])]
                            score = float(np.dot(
                                weights, features_single(following)))
                            options.append((score, exact))
                        if len({round(value, 6)
                                for _, value in options}) < 2:
                            continue
                        best_exact = max(value for _, value in options)
                        best_score = max(score for score, _ in options)
                        tied = [value for score, value in options
                                if abs(score - best_score) < 1e-9]
                        regret = best_exact - sum(tied) / len(tied)
                        total += 1
                        regret_sum += regret
                        worst = max(worst, regret)
                        if regret > 1e-9:
                            wrong += 1
    return total, wrong, regret_sum / max(1, total), worst


# 功能：把权重写回 heuristic.py（每行三个，便于 diff）。
def write_weights(weights):
    path = ROOT / "agent/greedy/witch/heuristic.py"
    text = path.read_text(encoding="utf-8")
    import re
    indent = " " * 18
    lines = []
    for start in range(0, len(weights), 3):
        lines.append(", ".join(f"{value:.3f}"
                               for value in weights[start:start + 3]))
    body = (",\n" + indent).join(lines)
    text = re.sub(r"WEIGHTS_SINGLE = \([^)]*\)",
                  f"WEIGHTS_SINGLE = ({body})", text)
    path.write_text(text, encoding="utf-8")
    print(f"已写回 {path}")


def main():
    parser = argparse.ArgumentParser(description="精确 V 拟合 single 打分")
    parser.add_argument("--ns", type=int, nargs="+", default=[2, 3, 4, 5, 6])
    parser.add_argument("--check-ns", type=int, nargs="+", default=[3, 4],
                        help="检查魔女决策用的 n（越大越慢）")
    parser.add_argument("--write", action="store_true",
                        help="把权重写回 heuristic.py")
    args = parser.parse_args()

    values = {}
    for n in args.ns:
        values[n] = exact_values(n)
        initial = values[n][((), ())]
        bound = 1 if n == 1 else (n + 1) // 2 + 3
        print(f"n={n}: {len(values[n])} 个状态  V(初始)={initial} "
              f"界={bound}", flush=True)

    weights, report = fit(values, args.ns)
    print(f"\n拟合：{report['samples']} 个状态  RMSE={report['rmse']:.3f}  "
          f"最大误差={report['max_error']:.2f}  "
          f"误差≤1 的占 {report['within_1']:.1%}")
    print("  权重 =", [round(value, 3) for value in weights])

    total, wrong, mean_regret, worst = policy_check(
        values, args.check_ns, weights)
    print(f"\n魔女第二张决策：{total} 个 次优 {wrong} "
          f"({wrong / max(1, total):.2%})  "
          f"平均 regret={mean_regret:.4f}  最大={worst:.2f}")

    if args.write:
        write_weights(weights)


if __name__ == "__main__":
    main()
