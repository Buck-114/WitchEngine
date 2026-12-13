"""用最小最大精确值拟合魔女打分（完全配对）。

自己搭状态图 + 值迭代求 V（`core/info_state.py` 里有全部转移），再对
``features`` 做最小二乘。n 只到 6，再大状态数爆炸。单次配对用
`fit_single.py`（那里是带界 horizon 的精确求解，能到 n=6..7）。

    python fit_minimax.py            # 拟合并打印
    python fit_minimax.py --write    # 写回 heuristic.py 的 WEIGHTS_FULL
"""
import argparse
import re

import numpy as np

from modes.classic.agent.greedy.witch.heuristic import features
from modes.classic.judge.info_state import (
    first_actions,
    first_reveals,
    mid_state,
    resolve,
    second_actions,
    second_reveals,
)

INF = float("inf")


# 功能：穷举从开局可达的状态，并按“最少回合”求值。
# 返回：{状态: V}。
def solve(n, mode):
    start = (tuple(range(1, n + 1)), (), ())
    order = [start]
    seen = {start: 0}
    turns = []
    cursor = 0
    while cursor < len(order):
        state = order[cursor]
        cursor += 1
        turn = []
        if state[0]:
            for action in first_actions(state):
                branches = []
                for revealed in first_reveals(state, action):
                    mid = mid_state(state, action, revealed)
                    seconds = []
                    for second in second_actions(mid):
                        outcomes = []
                        for second_revealed in second_reveals(mid, second):
                            following = resolve(mid, second,
                                                second_revealed, mode)
                            if following is not None:
                                if following not in seen:
                                    seen[following] = len(order)
                                    order.append(following)
                                outcomes.append((seen[following],))
                        seconds.append(outcomes)
                    branches.append((revealed, seconds))
                turn.append(branches)
        turns.append(turn)

    values = [INF] * len(order)
    for index, turn in enumerate(turns):
        if not turn:
            values[index] = 0.0   # 场上没牌了
    changed = True
    while changed:
        changed = False
        for index in range(len(order) - 1, -1, -1):
            turn = turns[index]
            if not turn:
                continue
            best = INF
            for branches in turn:
                worst = 0.0
                for _, seconds in branches:
                    worst_second = INF
                    for outcomes in seconds:
                        worst_outcome = 1.0   # 本回合至少算一回合
                        for (following,) in outcomes:
                            successor = values[following]
                            if successor == INF:
                                worst_outcome = INF
                                break
                            worst_outcome = max(worst_outcome,
                                                1.0 + successor)
                        worst_second = min(worst_second, worst_outcome)
                    worst = max(worst, worst_second)
                    if worst == INF:
                        break
                best = min(best, worst)
            if best < values[index]:
                values[index] = best
                changed = True
    return dict(zip(order, values))


def main():
    parser = argparse.ArgumentParser(description="最小最大拟合（full）")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()

    rows, targets = [], []
    for n in (2, 3, 4, 5, 6):
        table = solve(n, "full")
        for state, value in table.items():
            if state[0] and value != INF:
                rows.append(features(state))
                targets.append(value)
    matrix = np.array(rows)
    target = np.array(targets)
    weights, *_ = np.linalg.lstsq(matrix, target, rcond=None)
    error = matrix @ weights - target
    print(f"full: {len(target)} 个状态  "
          f"RMSE={float(np.sqrt((error ** 2).mean())):.3f}  "
          f"最大误差={float(np.abs(error).max()):.1f}  "
          f"误差≤1 的占 {float((np.abs(error) <= 1.0).mean()):.1%}")
    print("  权重 =", [round(float(value), 3) for value in weights])

    if args.write:
        path = "agent/greedy/witch/heuristic.py"
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
        full = ", ".join(f"{value:.3f}" for value in weights)
        text = re.sub(r"WEIGHTS_FULL = \([^)]*\)",
                      f"WEIGHTS_FULL = ({full})", text)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        print("已写回 heuristic.py 的 WEIGHTS_FULL")


if __name__ == "__main__":
    main()
