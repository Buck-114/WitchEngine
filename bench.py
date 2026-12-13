"""分档对照：玩家的休闲/普通/地狱 × 魔女的五档，两种模式。

用法：

    python bench.py                      # n=8/12，各 10 种子
    python bench.py --ns 6 8 10 --seeds 20
    python bench.py --modes full         # 只看完全配对

玩家（`agent/greedy/player/tiers.py`）：

* 地狱：新 AI，不遗忘；
* 普通：旧 AI（XXY 全开）+ 遗忘 (2,4)；
* 休闲：旧 AI + 遗忘 (2,2)。

魔女（`agent/greedy/witch/tiers.py`）：

* ``plain``（休闲 / 简单）：只按 swap 概率在回合末换两张；
* ``search``（普通 / 困难 / 地狱）：评估 + 展开，难度靠 blunder。
"""
import argparse

from modes.classic.agent.greedy.player import player_tiers
from modes.classic.agent.greedy.player.tiers import make_player_agent
from modes.classic.agent.greedy.witch import WITCH_DIFFICULTIES, make_witch
from modes.classic.judge.loop import run_game
from modes.classic.judge.ports import PlayerPort, WitchPort

PLAYERS = ("休闲", "普通", "地狱")


def make_witch_port(n, mode, difficulty, seed, depth=1):
    agent = make_witch(
        n, mode=mode, search=difficulty.kind == "search",
        p_swap=difficulty.swap_probability,
        top_k=difficulty.top_k, seed=seed, depth=depth,
        blunder=difficulty.blunder,
        temperature=difficulty.temperature)
    return WitchPort(agent)


def main():
    parser = argparse.ArgumentParser(description="分档对照")
    parser.add_argument("--ns", type=int, nargs="+", default=[8, 12])
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--depth", type=int, default=1,
                        help="评估搜索展开的回合数（1 = 只展开本回合）")
    parser.add_argument("--modes", nargs="+", default=["full", "single"],
                        choices=["full", "single"])
    args = parser.parse_args()

    for mode in args.modes:
        print(f"\n=== {mode}  （每格 {args.seeds} 种子的平均回合）")
        tier_by_name = {tier.name: tier for tier in player_tiers(mode)}
        header = "".join(f"{'n=' + str(n):>9}" for n in args.ns)
        print(f"{'魔女':<9}{'玩家':<7}{header}")
        for difficulty in WITCH_DIFFICULTIES:
            for player_name in PLAYERS:
                tier = tier_by_name[player_name]
                cells = []
                for n in args.ns:
                    turns = []
                    for seed in range(args.seeds):
                        agent = make_player_agent(tier, n, seed=seed,
                                                  mode=mode)
                        player = PlayerPort(2 * n, agent,
                                            removes_matched=(mode == "full"))
                        stats = run_game(2 * n, player, make_witch_port(
                            n, mode, difficulty, seed, args.depth),
                            mode=mode, max_turns=400)
                        assert stats["error"] is None, stats["error"]
                        turns.append(stats["turns"])
                    cells.append(f"{sum(turns) / len(turns):>9.2f}")
                print(f"{difficulty.name:<9}{player_name:<7}" + "".join(cells))


if __name__ == "__main__":
    main()
