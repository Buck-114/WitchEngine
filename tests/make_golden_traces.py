"""重新生成 tests/golden_traces.json。

golden trace 是“玩家决策序列”的回归基准：固定 (模式, n, 种子) 重放一遍
观察值，玩家每一步的选牌必须和记录一致。所以改动了玩家的选牌规则之后，
需要用本脚本重录一次。

魔女参数固定为 ``swap=0.5``（plain 型号），这样基准不依赖
搜索魔女的训练权重。

    python tests/make_golden_traces.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modes.classic.judge import Judge  # noqa: E402
from modes.classic.judge.ports import create_player, create_witch  # noqa: E402

TRACES = Path(__file__).with_name("golden_traces.json")
CASES = (
    ("full", 4, 0), ("full", 4, 1), ("full", 5, 2), ("full", 3, 7),
    ("single", 4, 0), ("single", 4, 3), ("single", 5, 1), ("single", 3, 9),
)
SWAP = 0.5
MAX_TURNS = 200


# 功能：跑一局并记录玩家的决策序列。
# 参数：mode full / single；n 对数；seed 种子。
# 返回：[[第一张, 第一张的值, 第二张, 第二张的值, 是否配对], ...]。
def record(mode, n, seed):
    size = 2 * n
    judge = Judge(size, mode)
    player = create_player(mode, size, seed)
    witch = create_witch(size, p_swap=SWAP, seed=seed, mode=mode)
    turns = []
    judge.submit(witch.open_turn())
    while (not judge.finished and not witch.finished()
           and len(turns) < MAX_TURNS):
        first = player.first()
        judge.pick(first)
        judge.submit(witch.after_pick(first))
        first_value = judge.value()
        player.observe(first_value)

        second = player.second()
        judge.pick(second)
        judge.submit(witch.after_pick(second))
        second_value = judge.value()
        player.observe(second_value)

        verdict = judge.verdict()
        player.result(verdict)
        witch.close_turn(verdict, (first, second))
        turns.append([first, first_value, second, second_value, bool(verdict)])
        if judge.finished or witch.finished():
            break
        judge.submit(witch.open_turn())
    return turns


# 功能：生成并写入所有基准。
def main():
    traces = [
        {"mode": mode, "n": n, "seed": seed, "turns": record(mode, n, seed)}
        for mode, n, seed in CASES
    ]
    for trace in traces:
        assert trace["turns"], f"{trace['mode']} n={trace['n']} 没有录到回合"
    text = json.dumps(traces, ensure_ascii=False, separators=(",", ":"))
    TRACES.write_text(text, encoding="utf-8")
    print(f"写入 {TRACES}：{len(traces)} 条，共 "
          f"{sum(len(trace['turns']) for trace in traces)} 回合")


if __name__ == "__main__":
    main()
