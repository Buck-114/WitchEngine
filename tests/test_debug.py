"""调试会话测试：格式、单步、手操和可见性。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from debug.session import (
    DebugSession,
    format_array,
    format_state,
    parse_seeds,
)


# 功能：种子序列支持逗号、空格和范围。
def check_seed_sequence():
    assert parse_seeds("0, 1 3-4") == [0, 1, 3, 4]
    assert parse_seeds("5") == [5]
    for text in ("", "  ", "-1", "3-1"):
        try:
            parse_seeds(text)
        except ValueError:
            pass
        else:
            raise AssertionError(f"非法种子序列没有被拒绝：{text!r}")


# 功能：一键跑完整局。
def check_run_all():
    session = DebugSession(n=2, mode="single")
    session.run_all()
    assert session.done, session.status()


# 功能：魔女数组必须格式化成两行。
def check_format_array():
    text = format_array(
        [0, 3, 1, 3, 1], [0, 0, 2, 0, 2])
    lines = text.splitlines()
    assert len(lines) == 2, text
    assert lines[0] == "val  3 1 3 1", lines[0]
    assert lines[1] == "par  0 2 0 2", lines[1]


# 功能：玩家状态用 ? 表示未知，用 -1 表示已取走。
def check_format_state():
    text = format_state(
        [0, 0, 0, 0], [0, 0, 0, 0],
        removed={2}, known={1: 3})
    lines = text.splitlines()
    assert lines[0] == "pos  1 2 3"
    assert lines[1] == "val  3 -1 ?"
    assert lines[2] == "par  0 -1 0"


# 功能：双方贪心能按协议跑到清空，且玩家日志不含魔女数组。
def check_greedy_full():
    session = DebugSession(n=4, mode="full", seed=0)
    assert "?" in session.player_state_text()
    for _ in range(300):
        session.step()
        if session.done:
            break
    assert session.done, session.status()
    assert "全部清空" in session.result_text
    witch_log = session.logs_text("witch")
    player_log = session.logs_text("player")
    assert "val  " in witch_log and "\npar  " in witch_log
    assert "\npar  " not in player_log
    value_line = session.player_state_text().splitlines()[1]
    assert all(cell == "-1" for cell in value_line.split()[1:])


# 功能：单次配对能跑到配成。
def check_greedy_single():
    session = DebugSession(n=4, mode="single", seed=0)
    for _ in range(300):
        session.step()
        if session.done:
            break
    assert session.done, session.status()
    assert "单次配对成功" in session.result_text


# 功能：手操玩家在需要时等待，提交两个位置后继续。
def check_manual_player():
    session = DebugSession(
        n=2, mode="single", seed=0, player_kind="manual")
    for _ in range(10):
        session.step()
        if session.waiting:
            break
    assert session.waiting == "player", session.status()
    ok, _ = session.submit_manual_player(1)
    assert ok
    for _ in range(10):
        session.step()
        if session.waiting:
            break
    assert session.waiting == "player"
    ok, _ = session.submit_manual_player(2)
    assert ok
    assert session.phase == "array2", session.phase


# 功能：手操魔女先等回合头数组，再等两次中途数组。
def check_manual_witch():
    session = DebugSession(
        n=2, mode="single", seed=0, witch_kind="manual")
    session.step()
    assert session.waiting == "witch"
    values, par = session.default_board()
    ok, _ = session.submit_manual_witch(values, par)
    assert ok
    assert session.phase == "pick1"
    session.step()
    assert session.phase == "array1"
    session.step()
    assert session.waiting == "witch"
    lines = session.witch_input_text().splitlines()
    assert len(lines) == 2


# 功能：调试会话把遗忘参数与魔女概率传给对应 agent。
def check_parameters():
    session = DebugSession(
        n=2, mode="single", forget_a=1, forget_b=3, forget_k=1.0,
        p_swap=0.6)
    curve = session.player.agent.forget_probability
    assert curve(1, 99) == 0.0
    assert curve(2, 3) == 1.0
    assert 0.0 < curve(2, 1) < 1.0
    assert session.witch.agent.swap_probability == 0.6


# 功能：测试入口。
def main():
    failed = 0
    for name, check in (("format_array", check_format_array),
                        ("format_state", check_format_state),
                        ("seed_sequence", check_seed_sequence),
                        ("run_all", check_run_all),
                        ("greedy_full", check_greedy_full),
                        ("greedy_single", check_greedy_single),
                        ("manual_player", check_manual_player),
                        ("manual_witch", check_manual_witch),
                        ("parameters", check_parameters)):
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
