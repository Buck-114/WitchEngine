"""引擎测试：评测机合法性 + 两种模式能跑完。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modes.classic.judge import (Board, IllegalInput, Judge, create_player, create_witch,
                  run_game)


# 功能：初始化数组：1..n 各两张，par 全 0。
def check_initial():
    judge = Judge(4)
    for bad in (([0, 1, 1, 1, 2], [0] * 5),
                ([0, 1, 1, 2, 2], [0, 1, 0, 0, 0]),
                ([0, 1, 1, 2], [0] * 4)):
        try:
            judge.submit(Board(*bad))
        except IllegalInput:
            pass
        else:
            raise AssertionError(f"非法初始化没有被拒绝: {bad}")


# 功能：协议顺序与判定。
def check_protocol():
    judge = Judge(4)
    judge.submit(Board([0, 1, 1, 2, 2], [0] * 5))
    assert judge.read(1, Board([0, 1, 1, 2, 2], [0] * 5)) == 1
    assert judge.read(2, Board([0, 1, 1, 2, 2], [0] * 5)) == 1
    assert judge.verdict() == 1
    assert judge.board.values == [0, -1, -1, 2, 2]

    judge2 = Judge(4)
    judge2.submit(Board([0, 1, 1, 2, 2], [0] * 5))
    judge2.read(1, Board([0, 1, 1, 2, 2], [0] * 5))
    judge2.read(3, Board([0, 1, 1, 2, 2], [0] * 5))
    assert judge2.verdict() == 0
    assert judge2.board.par == [0, 3, 0, 1, 0]


# 功能：显式序列：玩家 pick -> 魔女 submit -> 评测机 value。
def check_sequence():
    board = Board([0, 1, 1, 2, 2], [0] * 5)
    judge = Judge(4)
    judge.submit(board)

    try:
        judge.submit(board)
    except IllegalInput:
        pass
    else:
        raise AssertionError("玩家没给 ind 时，魔女交数组应该被拒绝")

    judge.pick(1)
    try:
        judge.value()
    except IllegalInput:
        pass
    else:
        raise AssertionError("魔女交数组之前不应该有返回值")

    judge.submit(board)
    assert judge.value() == 1
    judge.pick(3)
    judge.submit(board)
    assert judge.value() == 2
    assert judge.verdict() == 0

    try:
        judge.pick(4)
    except IllegalInput:
        pass
    else:
        raise AssertionError("回合结束后不应该再接受 ind")


# 功能：一次跑完整回合的便捷接口。
def check_play_turn():
    judge = Judge(4)
    board = Board([0, 1, 1, 2, 2], [0] * 5)
    first, second, verdict = judge.play_turn(board, 1, board, 2)
    assert (first, second, verdict) == (1, 1, 1)


# 功能：中途不能改第一张和同组牌的值。
def check_mid_protection():
    judge = Judge(4)
    judge.submit(Board([0, 1, 1, 2, 2], [0] * 5))
    judge.read(1, Board([0, 1, 1, 2, 2], [0] * 5))
    try:
        judge.read(2, Board([0, 2, 1, 1, 2], [0] * 5))
    except IllegalInput:
        pass
    else:
        raise AssertionError("中途改掉第一张的值没有被拒绝")


# 功能：完全配对能清空。
def check_full_mode():
    for n in (4, 6, 8):
        for seed in range(5):
            size = 2 * n
            stats = run_game(size, create_player("full", size, seed),
                            create_witch(size, seed=seed, mode="full"))
            assert stats["error"] is None, stats["error"]
            assert stats["cleared"], (n, seed, stats)


# 功能：单次配对能赢。
def check_single_mode():
    for n in (4, 6, 8):
        for seed in range(5):
            size = 2 * n
            stats = run_game(size, create_player("single", size, seed),
                            create_witch(size, seed=seed, mode="single"),
                            mode="single")
            assert stats["error"] is None, stats["error"]
            assert stats["won"], (n, seed, stats)


# 功能：玩家 ind 的合法性 / 阶段检查。
def check_pick_rules():
    judge = Judge(4)
    board = Board([0, 1, 1, 2, 2], [0] * 5)
    judge.submit(board)
    for bad in (0, 5, -1, 1.5, "1"):
        try:
            judge.pick(bad)
        except IllegalInput:
            pass
        else:
            raise AssertionError(f"非法 ind 没有被拒绝：{bad!r}")
    judge.pick(1)
    try:
        judge.pick(2)
    except IllegalInput:
        pass
    else:
        raise AssertionError("array1 阶段不该接受第二个 ind")
    judge.submit(board)
    try:
        judge.pick(1)
    except IllegalInput:
        pass
    else:
        raise AssertionError("同一回合两个 ind 不能相同")

    judge = Judge(4)
    judge.submit(board)
    judge.read(1, board)
    judge.read(2, board)                      # 配成，full 模式取走
    judge.submit(Board([0, -1, -1, 2, 2], [0, -1, -1, 0, 0]))
    try:
        judge.pick(1)
    except IllegalInput:
        pass
    else:
        raise AssertionError("已取走的位置不能再选")


# 功能：数组转移规则（确定牌 / 配对组 / 未知位置 / 已取走）。
def check_transition_rules():
    head = Board([0, 1, 1, 2, 2, 3, 3], [0] * 7)
    grouped = Board([0, 1, 1, 2, 2, 3, 3], [0, 3, 0, 1, 0, 0, 0])

    def clone(board):
        return Board(list(board.values), list(board.par))

    def to_head():
        judge = Judge(6)
        judge.submit(head)
        judge.read(1, head)
        judge.read(3, head)                  # 失败：1-3 成组
        judge.submit(grouped)                # 这一回合的回合头
        judge.read(1, grouped)
        judge.read(3, grouped)               # 组内翻两张：失败，状态不变
        return judge                         # phase == "head"，board == grouped

    def rejected(board, message):
        judge = to_head()
        try:
            judge.submit(board)
        except IllegalInput:
            return
        raise AssertionError(message)

    # 组内换值 / 未知位置随便排：合法
    board = clone(grouped)
    board.values[1], board.values[3] = board.values[3], board.values[1]
    to_head().submit(board)
    board = clone(grouped)
    board.values[4], board.values[5] = board.values[5], board.values[4]
    to_head().submit(board)

    # 组的值对变了 / 结构变了 / 被拆成确定牌：非法
    board = clone(grouped)
    board.values[3] = board.values[1]
    rejected(board, "组的值对被改动没有被拒绝")
    board = clone(grouped)
    board.par[1], board.par[3] = 4, 0
    board.par[4] = 1
    rejected(board, "组的结构被改动没有被拒绝")
    board = clone(grouped)
    board.par[3] = 3
    rejected(board, "组被拆成确定牌没有被拒绝")

    # 已取走的位置不能复活
    judge = Judge(6)
    judge.submit(head)
    judge.read(1, head)
    judge.read(2, head)
    assert judge.board.values[1] == -1
    board = clone(judge.board)
    board.values[1] = 1
    try:
        judge.submit(board)
    except IllegalInput:
        pass
    else:
        raise AssertionError("已取走的位置又出现了")

    # 确定牌的值不能改：第二回合翻开 1，搭档 3 变成确定
    judge = Judge(6)
    judge.submit(head)
    judge.read(1, head)
    judge.read(3, head)                     # 失败：1-3 成组
    judge.submit(grouped)
    judge.read(1, grouped)                  # 第一张 1，搭档 3 冻结
    judge.read(4, grouped)                  # 第二张 2：失败
    assert judge.board.par[3] == 3, judge.board.par
    assert judge.board.values[3] == 2, judge.board.values
    board = clone(judge.board)
    board.values[3] = 3 - board.values[3]
    try:
        judge.submit(board)
    except IllegalInput:
        pass
    else:
        raise AssertionError("确定牌的值被改动没有被拒绝")


# 功能：结算规则：single 配成即结束且不取牌；full 取走并把搭档变确定。
def check_match_rules():
    head = Board([0, 1, 1, 2, 2], [0] * 5)
    single = Judge(4, "single")
    single.play_turn(head, 1, head, 2)
    assert single.finished is True
    assert single.board.values == [0, 1, 1, 2, 2]
    assert single.board.par == [0] * 5

    full = Judge(4, "full")
    full.play_turn(head, 1, head, 2)
    assert full.finished is False
    assert full.board.values == [0, -1, -1, 2, 2]
    assert full.board.par == [0, -1, -1, 0, 0]

    # 失败：两张成组；下一回合翻开其中一张，搭档变成确定
    grouped = Board([0, 1, 1, 2, 2], [0, 3, 0, 1, 0])
    judge = Judge(4)
    judge.submit(head)
    judge.read(1, head)
    judge.read(3, head)
    assert judge.board.par == [0, 3, 0, 1, 0]
    judge.submit(grouped)
    judge.read(1, grouped)
    judge.read(4, grouped)                  # 第一张 1、第二张 2：失败
    assert judge.board.par[3] == 3, judge.board.par
    assert judge.board.values[3] == 2, judge.board.values


# 功能：接口的输入输出 / 报错时机。
def check_judge_io():
    judge = Judge(4)
    try:
        judge.value()
    except IllegalInput:
        pass
    else:
        raise AssertionError("没交数组就有返回值")
    try:
        judge.verdict()
    except IllegalInput:
        pass
    else:
        raise AssertionError("没读满两次就有判定")
    try:
        judge.submit(Board([0, 1, 1, 2], [0] * 4))
    except IllegalInput:
        pass
    else:
        raise AssertionError("长度不对的数组没有被拒绝")
    for bad in (([0, 1, 1, 1, 2], [0] * 5),
                ([0, 1, 1, 2, 2], [0, 1, 0, 0, 0]),
                ([0, 1, 1, 2, 2], [0, 2, 1, 0, 0])):
        try:
            Judge(4).submit(Board(*bad))
        except IllegalInput:
            pass
        else:
            raise AssertionError(f"非法初始数组没有被拒绝：{bad}")
    for bad in (([0, 1, 1, 2, 2], [0] * 4),
                ([0, 1, 1, 2], [0, 2, 1, 0, 0])):
        try:
            Board(*bad)
        except IllegalInput:
            pass
        else:
            raise AssertionError(f"残缺数组没有被拒绝：{bad}")

    head = Board([0, 1, 1, 2, 2], [0] * 5)
    judge = Judge(4)
    judge.submit(head)
    try:
        judge.submit(head)
    except IllegalInput:
        pass
    else:
        raise AssertionError("没给 ind 时魔女不能交数组")

    single = Judge(4, "single")
    single.submit(head)
    single.read(1, head)
    single.read(2, head)                    # 配成：对局结束
    try:
        single.pick(3)
    except IllegalInput:
        pass
    else:
        raise AssertionError("对局结束后还能给 ind")
    try:
        single.submit(head)
    except IllegalInput:
        pass
    else:
        raise AssertionError("对局结束后还能交数组")


# 功能：测试入口。
def main():
    failed = 0
    for name, check in (("initial", check_initial),
                        ("protocol", check_protocol),
                        ("sequence", check_sequence),
                        ("play_turn", check_play_turn),
                        ("mid_protection", check_mid_protection),
                        ("pick_rules", check_pick_rules),
                        ("transition_rules", check_transition_rules),
                        ("match_rules", check_match_rules),
                        ("judge_io", check_judge_io),
                        ("full_mode", check_full_mode),
                        ("single_mode", check_single_mode)):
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
