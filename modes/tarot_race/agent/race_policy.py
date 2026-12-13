"""Seeded baselines using only TarotRaceEnv public observation dictionaries.

Historical values may be stale after witch swaps. Freshness is a heuristic,
not a calibrated swap probability or a claim that remembered values are true.
"""
import random


# 作用：随机公开策略。输入：随机种子。输出：策略实例。
class RandomRacePolicy:
    """Choose uniformly from public legal positions using a local seeded RNG."""

    # 作用：初始化独立随机源。输入：种子。输出：无。
    def __init__(self, seed=0):
        """Create a local RNG from seed; return an independent policy instance."""
        self.rng = random.Random(seed)

    # 作用：仅凭公开信息决策。输入：观察字典。输出：合法位置整数。
    def choose_action(self, observation):
        """Consume a public observation and return one legal position."""
        actions = observation['legal_actions']
        if not actions:
            raise ValueError('no legal actions in observation')
        return self.rng.choice(actions)


# 作用：竞速得分与记忆新鲜度基线。输入：随机种子。输出：策略实例。
class HeuristicRacePolicy(RandomRacePolicy):
    """Prefer remembered pairs by race points, win urgency and memory age."""

    # 作用：仅凭公开信息决策。输入：观察字典。输出：合法位置整数。
    def choose_action(self, observation):
        """Rank legal positions using public memory/scores; break ties by RNG."""
        actions = observation['legal_actions']
        if not actions:
            raise ValueError('no legal actions in observation')
        memory = {entry['position']: entry for entry in observation['memory']
                  if not entry['removed']}
        first = observation['first']
        if first is not None:
            candidates = [position for position in actions
                          if position in memory and
                          memory[position]['value'] == first['value']]
            if candidates:
                youngest = min(memory[position]['age'] for position in candidates)
                return self.rng.choice([position for position in candidates
                                       if memory[position]['age'] == youngest])
        else:
            scores = {}
            for position in actions:
                entry = memory.get(position)
                if entry is None:
                    continue
                mates = [memory[other] for other in actions
                         if other != position and other in memory and
                         memory[other]['value'] == entry['value']]
                if not mates:
                    continue
                mate = min(mates, key=lambda item: item['age'])
                gain = 2 if entry['value'] == observation['fate'] else 1
                own_score = observation['scores'][observation['turn']]
                enemy_score = observation['scores'][1 - observation['turn']]
                target = observation['target_score']
                utility = gain + 4 * (own_score + gain >= target)
                utility += 2 * (enemy_score + gain >= target)
                scores[position] = utility / (1 + entry['age'] + mate['age'])
            if scores:
                best = max(scores.values())
                return self.rng.choice([position for position in actions
                                       if scores.get(position) == best])
        unknown = [position for position in actions if position not in memory]
        if unknown:
            return self.rng.choice(unknown)
        oldest = max(memory[position]['age'] for position in actions)
        return self.rng.choice([position for position in actions
                               if memory[position]['age'] == oldest])
