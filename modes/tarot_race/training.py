"""Headless public-information race environment and bounded paired evaluation.

One step is one 1-based position pick; the second pick settles immediately.
Unlike the UI, there are no fate/flip/observation delays. There is no initial
board preview. Both seats see all public flips, unlike legacy bot ports which
receive only their own flips. Legacy memory is historical evidence, not board
truth. card_state is public dual-array knowledge updated from both seats; it
never reads the hidden board or the outcome of a hidden swap.
This is an in-process API boundary, not a sandbox against malicious policies.

Run: python -m modes.tarot_race.training --pairs 20 --seed 7
"""
import argparse
from copy import deepcopy
import json

from modes.tarot_race.judge.game import DEFAULT_N, MIN_N, TARGET_SCORE, TarotRaceGame
from modes.tarot_race.agent.race_policy import HeuristicRacePolicy, RandomRacePolicy
from modes.tarot_race.agent.two_ply_greedy import TwoPlyGreedyRacePolicy
from modes.tarot_race.public_state import PublicCardState


# 作用：封装双真人核心。输入：局面与预算配置。输出：公开环境实例。
class TarotRaceEnv:
    """Wrap the two-human core; configuration in, public transitions out."""

    # 作用：校验配置并开局。输入：牌对数、种子、命运牌、翻牌预算。输出：无。
    def __init__(self, n=DEFAULT_N, seed=0, fate=None, max_steps=512):
        """Validate board/step configuration and seed; create a fresh episode."""
        if type(n) is not int or n < MIN_N:
            raise ValueError(f"n must be an integer >= {MIN_N}")
        if type(max_steps) is not int or max_steps < 1:
            raise ValueError("max_steps must be a positive integer")
        if fate is not None and (type(fate) is not int or not 1 <= fate <= n):
            raise ValueError("fate must be None or an integer in 1..n")
        if type(seed) is not int:
            raise ValueError("seed must be an integer")
        self.n = n
        self.max_steps = max_steps
        self._seed = seed
        self._fate = fate
        self.reset()

    # 作用：清空历史并重开。输入：可选新种子。输出：公开观察。
    def reset(self, seed=None):
        """Restart with the configured or supplied integer seed; return public obs."""
        if seed is not None:
            if type(seed) is not int:
                raise ValueError("seed must be an integer")
            self._seed = seed
        self._game = TarotRaceGame(n=self.n, seed=self._seed, fate=self._fate,
                                   human_seats=[True, True])
        self._history = []
        self._memory = {}
        self._card_state = PublicCardState(self.n)
        self.steps = 0
        self.terminated = False
        self.truncated = False
        return self.observe()

    # 作用：查询可翻位置。输入：无。输出：合法位置元组。
    def legal_actions(self):
        """Return legal 1-based positions, or an empty tuple after episode end."""
        if self.terminated or self.truncated:
            return ()
        return tuple(position for position in range(1, self.n * 2 + 1)
                     if self._game.is_playable(position))

    # 作用：生成脱离内部对象的公开快照。输入：无。输出：观察字典。
    def observe(self):
        """Return a detached public snapshot shared by both seats; no seed/board."""
        game = self._game
        removed = game.removed_positions()
        legal = self.legal_actions()
        memory = [dict(position=position, value=entry['value'],
                       seen_step=entry['step'], age=self.steps - entry['step'],
                       removed=position in removed)
                  for position, entry in sorted(self._memory.items())]
        first = (None if game.first is None else
                 {'position': game.first, 'value': game.first_value})
        return {
            'n': self.n, 'target_score': TARGET_SCORE,
            'turn': game.turn, 'phase': game.phase,
            'scores': list(game.scores), 'fate': game.fate_value,
            'claimed': [list(values) for values in game.claimed],
            'removed': sorted(removed), 'first': first,
            'steps': self.steps, 'turns': game.step_count,
            'steps_remaining': max(0, self.max_steps - self.steps),
            'legal_actions': list(legal),
            'action_mask': [position in legal
                            for position in range(1, self.n * 2 + 1)],
            'history': deepcopy(self._history), 'memory': memory,
            'card_state': self._card_state.snapshot(),
            'terminated': self.terminated, 'truncated': self.truncated,
            'winner': game.winner,
        }

    # 作用：翻牌并自动结算。输入：合法位置。输出：观察、双座位奖励、终止、截断、信息。
    def step(self, position):
        """Apply a legal integer pick; return obs, seat rewards, end flags, info.

        Invalid actions raise ValueError before any core/RNG/history mutation.
        Calls after termination/truncation raise RuntimeError. Rewards are
        (+1,-1) for a seat-0 win, (-1,+1) for seat-1, otherwise (0,0).
        """
        if self.terminated or self.truncated:
            raise RuntimeError("episode ended; call reset before stepping")
        if type(position) is not int or position not in self.legal_actions():
            raise ValueError("action must be a legal integer position")
        game = self._game
        actor = game.turn
        turn = game.step_count
        value = game.pick(position)
        self.steps += 1
        event = {'step': self.steps, 'turn': turn, 'seat': actor,
                 'position': position, 'value': value}
        self._history.append(event)
        self._memory[position] = {'value': value, 'step': self.steps}
        self._card_state.reveal(position, value)
        matched = None
        if game.phase == 'settle':
            pair = (game.first, game.second)
            matched = bool(game.settle())
            self._card_state.settle(matched, pair)
        self.terminated = bool(game.over)
        self.truncated = not self.terminated and self.steps >= self.max_steps
        rewards = (0.0, 0.0)
        if self.terminated:
            rewards = (1.0, -1.0) if game.winner == 0 else (-1.0, 1.0)
        info = {'actor': actor, 'reveal': dict(event), 'matched': matched}
        return self.observe(), rewards, self.terminated, self.truncated, info


# 作用：同种子交换先后手评估。输入：策略工厂和有界配置。输出：可序列化统计。
def evaluate_paired(policy_a=HeuristicRacePolicy, policy_b=RandomRacePolicy, *,
                    pairs=20, seed=0, n=DEFAULT_N, max_steps=512):
    """Evaluate seed-taking policy factories in swapped seats; return JSON stats.

    Each pair reuses a board seed and each identity's policy seed, with fresh
    policies per game. Policies receive only observations. Bounds are 1..10000
    pairs and 1..10000 picks/game; arbitrary third-party policy runtime is not
    sandboxed. Truncations contribute zero return, never a fabricated winner.
    """
    if type(pairs) is not int or not 1 <= pairs <= 10000:
        raise ValueError("pairs must be an integer in 1..10000")
    if type(max_steps) is not int or not 1 <= max_steps <= 10000:
        raise ValueError("max_steps must be an integer in 1..10000")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    games = []
    wins = [0, 0]
    seat_wins = [0, 0]
    a_returns = []
    truncated_count = 0
    for pair in range(pairs):
        board_seed = seed + pair
        for a_seat in (0, 1):
            env = TarotRaceEnv(n=n, seed=board_seed, max_steps=max_steps)
            identities = [policy_a(seed=seed + pair * 2 + 1000003),
                          policy_b(seed=seed + pair * 2 + 1000004)]
            policies = identities if a_seat == 0 else identities[::-1]
            obs = env.observe()
            while not (env.terminated or env.truncated):
                action = policies[obs['turn']].choose_action(obs)
                obs, rewards, terminated, truncated, _ = env.step(action)
            winner = obs['winner']
            winner_identity = None if winner is None else int(winner != a_seat)
            if winner is not None:
                wins[winner_identity] += 1
                seat_wins[winner] += 1
            truncated_count += int(truncated)
            a_returns.append(rewards[a_seat])
            games.append({'pair': pair, 'board_seed': board_seed,
                          'a_seat': a_seat, 'winner': winner,
                          'winner_identity': winner_identity,
                          'scores': obs['scores'], 'steps': obs['steps'],
                          'terminated': terminated, 'truncated': truncated,
                          'a_return': rewards[a_seat]})
    return {'pairs': pairs, 'games': games, 'wins': wins,
            'seat_wins': seat_wins, 'truncations': truncated_count,
            'mean_a_return': sum(a_returns) / len(a_returns),
            'config': {'seed': seed, 'n': n, 'max_steps': max_steps}}


# 作用：运行命令行评估。输入：可选参数列表。输出：标准输出JSON。
def main(argv=None):
    """Parse optional CLI argument strings and print paired evaluation JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pairs', type=int, default=20)
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--n', type=int, default=DEFAULT_N)
    parser.add_argument('--max-steps', type=int, default=512)
    parser.add_argument('--policy-a', choices=('heuristic', 'two-ply', 'random'),
                        default='heuristic')
    parser.add_argument('--policy-b', choices=('heuristic', 'two-ply', 'random'),
                        default='random')
    args = parser.parse_args(argv)
    policies = {'heuristic': HeuristicRacePolicy,
                'two-ply': TwoPlyGreedyRacePolicy,
                'random': RandomRacePolicy}
    try:
        report = evaluate_paired(policies[args.policy_a], policies[args.policy_b],
                                 pairs=args.pairs, seed=args.seed, n=args.n,
                                 max_steps=args.max_steps)
    except ValueError as error:
        parser.error(str(error))
    report['policies'] = [args.policy_a, args.policy_b]
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
