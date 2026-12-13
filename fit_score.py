"""用两个贪心的对局反推打分：记录 (状态, 剩余回合)，最小二乘拟合线性 h。

不需要求解器：目标不是精确 V，而是“这两个贪心实际打出来的剩余回合”。做法
和完全配对那套一样，只是样本来自对局本身：

1. 用玩家档（休闲/普通/地狱）× 魔女（logic / search1）跑一批局；
2. 每回合开始记下信息状态，剩余回合 = 本局总回合 − 已打回合；
3. 按模式用对应特征做最小二乘，得到权重。

单次配对的权重已经改成用 ``fit_single.py`` 从 n=2..6 的精确 V 拟合，
本脚本对 single 的结果只作对照；``--write`` 现在只写 ``WEIGHTS_FULL``。

    python fit_score.py            # 拟合并打印
    python fit_score.py --write    # 顺便写回 heuristic.py（只写 full）
"""
import argparse

import numpy as np

from modes.classic.agent.greedy.player import player_tiers
from modes.classic.agent.greedy.player.tiers import make_player_agent
from modes.classic.agent.greedy.witch import make_witch
from modes.classic.agent.greedy.witch.heuristic import features, features_single
from modes.classic.judge.info_state import state_from_board
from modes.classic.judge.judge import Judge
from modes.classic.judge.ports import PlayerPort, WitchPort

PLAYERS = ("休闲", "普通", "地狱")
WITCHES = ((False, 1), (True, 1))       # (search, top_k)


# 功能：跑一局并把每回合的状态收进来。
# 返回：[(状态, 剩余回合)]。
def play_and_collect(n, mode, player_name, search, top_k, seed):
    size = 2 * n
    judge = Judge(size, mode)
    tier = {entry.name: entry for entry in player_tiers(mode)}[player_name]
    agent = make_player_agent(tier, n, seed=seed, mode=mode)
    player = PlayerPort(size, agent, removes_matched=(mode == "full"))
    witch = WitchPort(make_witch(n, mode=mode, search=search, top_k=top_k,
                                 seed=seed))
    states = []
    judge.submit(witch.open_turn())
    turns = 0
    while (not judge.finished and not witch.finished() and turns < 400):
        states.append(state_from_board(judge.board.values, judge.board.par))
        first = player.first()
        judge.pick(first)
        judge.submit(witch.after_pick(first))
        player.observe(judge.value())
        second = player.second()
        judge.pick(second)
        judge.submit(witch.after_pick(second))
        player.observe(judge.value())
        verdict = judge.verdict()
        player.result(verdict)
        witch.close_turn(verdict, (first, second))
        turns += 1
        if judge.finished or witch.finished():
            break
        judge.submit(witch.open_turn())
    return [(state, turns - index) for index, state in enumerate(states)]


def fit(mode, ns, seeds):
    feature_fn = features if mode == "full" else features_single
    rows, targets = [], []
    for n in ns:
        for player_name in PLAYERS:
            for search, top_k in WITCHES:
                for seed in range(seeds):
                    for state, remaining in play_and_collect(
                            n, mode, player_name, search, top_k, seed):
                        rows.append(feature_fn(state))
                        targets.append(remaining)
    matrix = np.array(rows)
    target = np.array(targets, dtype=float)
    weights, *_ = np.linalg.lstsq(matrix, target, rcond=None)
    error = matrix @ weights - target
    return [float(value) for value in weights], {
        "samples": len(target),
        "rmse": float(np.sqrt((error ** 2).mean())),
        "max_error": float(np.abs(error).max()),
        "within_1": float((np.abs(error) <= 1.0).mean()),
    }


def main():
    parser = argparse.ArgumentParser(description="反推打分")
    parser.add_argument("--ns", type=int, nargs="+", default=[4, 6, 8, 10, 12])
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--write", action="store_true",
                        help="把结果写回 heuristic.py")
    args = parser.parse_args()

    results = {}
    for mode in ("full", "single"):
        weights, report = fit(mode, args.ns, args.seeds)
        results[mode] = weights
        print(f"{mode}: {report['samples']} 个状态  RMSE={report['rmse']:.2f}  "
              f"最大误差={report['max_error']:.1f}  "
              f"误差≤1 的占 {report['within_1']:.1%}")
        print("  权重 =", [round(value, 3) for value in weights])

    if args.write:
        path = "agent/greedy/witch/heuristic.py"
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
        full = ", ".join(f"{value:.3f}" for value in results["full"])
        import re
        text = re.sub(r"WEIGHTS_FULL = \([^)]*\)",
                      f"WEIGHTS_FULL = ({full})", text)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        print("已写回 heuristic.py（WEIGHTS_FULL）")


if __name__ == "__main__":
    main()
