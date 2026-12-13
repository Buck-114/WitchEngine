"""随机残局：从随机生成的已知信息状态接着打，比较贪心玩家 × 贪心魔女。

做法：

1. 随机造一个“残局状态” `(alive, dets, edges)`——场上只剩少数几张牌，
   其余牌值都已被取走；
2. 落成具体数组（确定位置、配对组、未知位置、已取走位置）；
3. 把玩家的记忆按这个状态补成公共知识，`Judge` 的 board / phase 直接设成
   中途状态，接着打；
4. 换玩家档 / 魔女档跑，统计回合数与完成率。

    python endgame_bench.py                # n=12，30 个随机残局、6 张牌
    python endgame_bench.py --states 50 --cards 8
"""
import argparse
import random

from modes.classic.agent.greedy.player import player_tiers
from modes.classic.agent.greedy.player.tiers import make_player_agent
from modes.classic.agent.greedy.witch import WITCH_DIFFICULTIES, make_witch
from modes.classic.judge.info_state import unknown_values
from modes.classic.judge.judge import Board, Judge
from modes.classic.judge.ports import PlayerPort, WitchPort

TIERS = {tier.name: tier for tier in player_tiers("full")}


# 功能：随机造一个残局状态。
# 参数：n 对数；rng 随机源；cards 场上剩几张牌（偶数）。
# 返回：(alive, dets, edges)。
def random_state(n, rng, cards):
    picked = sorted(rng.sample(range(1, n + 1), cards // 2))
    dets, edges, used = [], [], set()
    order = list(picked)
    rng.shuffle(order)
    for value in order:
        if value in used:
            continue
        roll = rng.random()
        if roll < 0.35:                       # 两张都是确定牌
            dets += [value, value]
            used.add(value)
        elif roll < 0.7:                      # 一张确定 + 一张未知
            dets.append(value)
            used.add(value)
        elif roll < 0.9:                      # 和另一个值组成一对
            free = [other for other in picked
                    if other not in used and other != value]
            if not free:
                continue
            partner = rng.choice(free)
            edges.append(tuple(sorted((value, partner))))
            used.add(value)
            used.add(partner)
        # 其余：两张都留在未知池（不标记 used，允许之后再成组）
    return (tuple(picked), tuple(sorted(dets)), tuple(sorted(edges)))


# 功能：把状态落成具体数组。
def realize(state, n, rng):
    alive, dets, edges = state
    values = [0] * (2 * n + 1)
    par = [0] * (2 * n + 1)
    cursor = 1
    for value in dets:
        values[cursor] = value
        par[cursor] = cursor
        cursor += 1
    for first, second in edges:
        if rng.random() < 0.5:
            first, second = second, first
        values[cursor] = first
        par[cursor] = cursor + 1
        values[cursor + 1] = second
        par[cursor + 1] = cursor
        cursor += 2
    pool = [value for value, count in unknown_values(
        alive, dets, edges).items() for _ in range(count)]
    rng.shuffle(pool)
    for value in pool:
        values[cursor] = value
        cursor += 1
    for value in range(1, n + 1):
        if value in alive:
            continue
        for _ in range(2):
            values[cursor] = -1
            par[cursor] = -1
            cursor += 1
    assert cursor == 2 * n + 1, (state, cursor)
    return values, par


# 功能：把玩家记忆补成该状态的公共知识。
def seed_memory(agent, values, par):
    for position in range(1, len(values)):
        if par[position] == -1:
            agent.pair_map[position] = position
        elif par[position] == position:
            agent.pair_map[position] = position
            agent.known_values[position] = values[position]
        elif par[position] != 0:
            agent.pair_map[position] = par[position]
            agent.known_values[position] = values[position]


# 功能：从给定数组接着打一局。
def play_from(values, par, n, player_name, difficulty, seed):
    size = 2 * n
    judge = Judge(size, "full")
    judge.board = Board(values, par)
    judge.phase = "pick1"
    agent = make_player_agent(TIERS[player_name], n, seed=seed)
    seed_memory(agent, values, par)
    player = PlayerPort(size, agent, removes_matched=True)
    player.removed.update(position for position in range(1, size + 1)
                          if par[position] == -1)
    witch_agent = make_witch(
        n, mode="full", search=difficulty.kind == "search",
        p_swap=difficulty.swap_probability,
        top_k=difficulty.top_k, blunder=difficulty.blunder,
        temperature=difficulty.temperature, seed=seed)
    witch_agent.values = list(values)
    witch_agent.par = list(par)
    witch_agent.removed = {position for position in range(1, size + 1)
                           if par[position] == -1}
    witch = WitchPort(witch_agent)

    turns = 0
    while not witch.finished() and turns < 400:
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
        if witch.finished():
            break
        judge.submit(witch.open_turn())
    return turns, witch.finished()


def main():
    parser = argparse.ArgumentParser(description="随机残局对照")
    parser.add_argument("--n", type=int, default=12)
    parser.add_argument("--states", type=int, default=30)
    parser.add_argument("--cards", type=int, default=6,
                        help="场上剩几张牌（偶数）")
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    generated = [random_state(args.n, rng, args.cards)
                 for _ in range(args.states)]
    print(f"n={args.n}，{args.states} 个随机残局（场上 {args.cards} 张），"
          f"每格 {args.seeds} 个玩家种子")
    print(f"{'玩家':<6}{'魔女':<9}{'平均':>7}{'最小':>5}{'最大':>5}{'未完成':>7}")
    for player_name in ("休闲", "普通", "地狱"):
        for difficulty in WITCH_DIFFICULTIES:
            turns = []
            missed = 0
            for index, state in enumerate(generated):
                values, par = realize(state, args.n, random.Random(index))
                for seed in range(args.seeds):
                    count, finished = play_from(
                        values, par, args.n, player_name, difficulty,
                        seed)
                    turns.append(count)
                    missed += not finished
            print(f"{player_name:<6}{difficulty.name:<7}"
                  f"{sum(turns) / len(turns):>7.2f}"
                  f"{min(turns):>5}{max(turns):>5}{missed:>7}")


if __name__ == "__main__":
    main()
