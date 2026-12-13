"""python -m modes.classic.judge：跑几局并打印统计。"""
import argparse

from modes.classic.agent.greedy.player import make_curve
from .loop import run_game
from .ports import create_player, create_witch


# 作用：跑几组对局并打印。
# 输入：无。
# 输出：无。
def main():
    parser = argparse.ArgumentParser(description="跑几局魔女游戏")
    parser.add_argument("--games", type=int, default=10, help="每格局数")
    parser.add_argument(
        "--forget-a", type=int, default=None,
        help="前 a 个记忆下标必定不遗忘（不传表示不遗忘）")
    parser.add_argument(
        "--forget-b", type=int, default=6,
        help="第 b 回合必定遗忘")
    parser.add_argument(
        "--forget-k", type=float, default=1.2,
        help="遗忘曲线中间段形状参数 k")
    parser.add_argument(
        "--swap", type=float, default=0.0,
        help="魔女换牌概率 0..1")
    args = parser.parse_args()

    if args.forget_a is None:
        forget_label = "不遗忘"
    else:
        forget_label = (
            f"遗忘 a={args.forget_a} b={args.forget_b} "
            f"k={args.forget_k:g}")
    label = f"{forget_label}  换牌 {args.swap:g}"
    for mode in ("full", "single"):
        for n in (4, 8):
            size = 2 * n
            forget_probability = (
                None if args.forget_a is None
                else make_curve(args.forget_a, args.forget_b,
                                args.forget_k, size))
            results = []
            for seed in range(args.games):
                results.append(run_game(
                    size,
                    create_player(
                        mode, size, seed,
                        forget_probability=forget_probability),
                    create_witch(
                        size, p_swap=args.swap, seed=seed, mode=mode),
                    mode=mode))
            wins = sum(1 for stat in results if stat["won"])
            turns = sum(stat["turns"] for stat in results) / args.games
            errors = sum(1 for stat in results if stat["error"])
            print(f"{mode:>6}  n={n:<2}  {label}  "
                  f"完成 {wins}/{args.games}  "
                  f"平均 {turns:5.1f} 回合  错误 {errors}")


if __name__ == "__main__":
    main()

