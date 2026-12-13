"""对局循环：把玩家端口和魔女端口接到评测机上。"""
from .judge import IllegalInput, Judge


# 作用：跑一局。
# 输入：size 卡牌总数；player 玩家代理或端口；witch 魔女端口；mode 游戏模式；max_turns 回合上限
# 输出：统计字典。
def run_game(size, player, witch, mode="full", max_turns=200):
    judge = Judge(size, mode)
    turns = 0
    verdicts = []
    try:
        judge.submit(witch.open_turn())
        while (not judge.finished and not witch.finished()
               and turns < max_turns):
            # 玩家 ind -> 魔女基于 ind 交数组 -> 评测机返回值。
            first = player.first()
            judge.pick(first)
            judge.submit(witch.after_pick(first))
            player.observe(judge.value())

            second = player.second()
            judge.pick(second)
            judge.submit(witch.after_pick(second))
            player.observe(judge.value())

            verdict = judge.verdict()
            verdicts.append(verdict)
            player.result(verdict)
            witch.close_turn(verdict, (first, second))
            turns += 1

            if judge.finished or witch.finished():
                break
            judge.submit(witch.open_turn())
    except IllegalInput as error:
        return {"won": False, "cleared": False, "turns": turns,
                "verdicts": verdicts, "error": str(error)}
    won = judge.finished if mode == "single" else witch.finished()
    return {"won": won, "cleared": witch.finished(), "turns": turns,
            "verdicts": verdicts, "error": None}
