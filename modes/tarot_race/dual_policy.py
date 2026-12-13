"""Public-information teacher for dual-array tarot-race state."""
from collections import Counter
import random
import numpy as np

from modes.tarot_race.public_state import public_state_from_observation


# The teacher is intentionally conservative: it values immediate matching and
# terminal wins, then uses expected matchability as an information tie-breaker.
class DualArrayRacePolicy:
    """Choose public-state actions without using hidden board values or ages."""

    def __init__(self, seed=0):
        if type(seed) is not int:
            raise ValueError('seed must be an integer')
        self.rng = random.Random(seed)

    def _snapshot(self, obs):
        snapshot = obs.get('card_state')
        if snapshot is None:
            snapshot = public_state_from_observation(obs)
        n = obs.get('n')
        if not isinstance(snapshot, dict):
            raise ValueError('public card state must be a dictionary')
        pair_map = snapshot.get('pair_map')
        possible = snapshot.get('possible_values')
        removed = set(snapshot.get('removed', ()))
        if (not isinstance(pair_map, (list, tuple)) or len(pair_map) != 2*n+1 or
                not isinstance(possible, (list, tuple)) or len(possible) != 2*n+1):
            raise ValueError('invalid public card state arrays')
        return pair_map, [set(x) for x in possible], removed

    @staticmethod
    def _counts(n, pair_map, possible, removed):
        counts = Counter({v: 2 for v in range(1, n+1)})
        for pos in range(1, 2*n+1):
            vals = possible[pos]
            if len(vals) == 1:
                counts[next(iter(vals))] -= 1
            elif len(vals) == 2 and pos not in removed:
                # An uncertain linked pair consumes one copy of each value.
                # Count the group once, at its lower-numbered endpoint.
                partner = pair_map[pos]
                if partner not in (0, pos) and pos < partner:
                    for value in vals:
                        counts[value] -= 1
        if any(v < 0 for v in counts.values()):
            raise ValueError('public knowledge exceeds deck multiplicities')
        return counts

    @classmethod
    def card_distributions(cls, observation):
        """Return position marginals as ``(2*n+1, n+1)`` with sentinel zeros."""
        n = observation.get('n')
        state = observation.get('card_state')
        if state is None:
            state = public_state_from_observation(observation)
        pair_map = state['pair_map']
        possible = [set(values) for values in state['possible_values']]
        removed = set(state.get('removed', ()))
        counts = cls._counts(n, pair_map, possible, removed)
        total = max(1, sum(counts.values()))
        result = np.zeros((2*n+1, n+1), dtype=np.float64)
        for pos in range(1, 2*n+1):
            vals = possible[pos]
            if len(vals) == 1:
                result[pos, next(iter(vals))] = 1.0
            elif len(vals) == 2 and pair_map[pos] not in (0, pos):
                for value in vals:
                    result[pos, value] = 0.5
            else:
                for value, count in counts.items():
                    if count > 0:
                        result[pos, value] = count/total
        return result

    @staticmethod
    def _p_match(action, other, pair_map, possible, removed, counts):
        if other in removed:
            return 0.0
        a, b = possible[action], possible[other]
        if len(a) == 1 and len(b) == 1:
            return float(a == b)
        if pair_map[action] == other and pair_map[other] == action:
            return 0.0
        a_group = len(a) == 2 and pair_map[action] not in (0, action)
        b_group = len(b) == 2 and pair_map[other] not in (0, other)
        a_known = {next(iter(a)): 1.0} if len(a) == 1 else None
        b_known = {next(iter(b)): 1.0} if len(b) == 1 else None
        if a_group:
            a_known = {v: 0.5 for v in a}
        if b_group:
            b_known = {v: 0.5 for v in b}
        total = sum(counts.values())
        if a_known is not None and b_known is not None:
            return sum(pa*b_known.get(v, 0.0) for v, pa in a_known.items())
        if a_known is not None:
            return sum(pa*counts.get(v, 0) for v, pa in a_known.items()) / max(1, total)
        if b_known is not None:
            return sum(pb*counts.get(v, 0) for v, pb in b_known.items()) / max(1, total)
        # Both are residual unknown cards, sampled without replacement.
        return sum(c*(c-1) for c in counts.values()) / max(1, total*(total-1))

    @staticmethod
    def _conditional_match(first, other, reveal, pair_map, possible, removed, counts):
        if other in removed or (pair_map[first] == other and pair_map[other] == first):
            return 0.0
        first_known = possible[first]
        other_known = possible[other]
        first_group = len(first_known) == 2 and pair_map[first] not in (0, first)
        other_group = len(other_known) == 2 and pair_map[other] not in (0, other)
        if first_group and other_group:
            return 0.5 if reveal in other_known else 0.0
        if other_group:
            return 0.5 if reveal in other_known else 0.0
        if len(other_known) == 1:
            return float(reveal in other_known)
        remaining = counts.copy()
        if not first_known:
            remaining[reveal] -= 1
        total = sum(remaining.values())
        if total <= 0:
            return 0.0
        return remaining.get(reveal, 0) / total

    @classmethod
    def expected_action_metrics(cls, action, legal, pair_map, possible, removed,
                                counts, fate, own, enemy, target):
        vals = possible[action]
        if len(vals) == 1:
            reveal_probs = {next(iter(vals)): 1.0}
        elif len(vals) == 2 and pair_map[action] not in (0, action):
            reveal_probs = {v: 0.5 for v in vals}
        else:
            total = max(1, sum(counts.values()))
            reveal_probs = {v: c/total for v, c in counts.items() if c > 0}
        utility = pair_points = own_wins = enemy_denials = match_probability = 0.0
        for value, reveal_probability in reveal_probs.items():
            gain = 2 if value == fate else 1
            options = []
            for other in legal:
                if other == action:
                    continue
                match = cls._conditional_match(
                    action, other, value, pair_map, possible, removed, counts)
                own_win = own + gain >= target
                enemy_win = enemy + gain >= target
                score = match * (gain + 4*own_win + 2*enemy_win)
                options.append((score, match, gain, own_win, enemy_win))
            best = max(options, default=(0.0, 0.0, 0, False, False))
            utility += reveal_probability * best[0]
            match_probability += reveal_probability * best[1]
            pair_points += reveal_probability * best[1] * best[2]
            own_wins += reveal_probability * best[1] * float(best[3])
            enemy_denials += reveal_probability * best[1] * float(best[4])
        return utility, match_probability, pair_points, own_wins, enemy_denials

    def choose_action(self, obs):
        legal = list(obs.get('legal_actions', ()))
        if not legal:
            raise ValueError('observation has no legal actions')
        n = obs.get('n')
        pair_map, possible, removed = self._snapshot(obs)
        counts = self._counts(n, pair_map, possible, removed)
        turn = obs['turn']
        own, enemy = obs['scores'][turn], obs['scores'][1-turn]
        target = obs['target_score']
        first = obs.get('first')
        if first is not None:
            first_pos = first['position']
            reveal = first['value']
            gain = 2 if reveal == obs.get('fate') else 1
            vals = {}
            for action in legal:
                match = self._p_match(first_pos, action, pair_map, possible, removed, counts)
                own_win = float(own + gain >= target)
                enemy_win = float(enemy + gain >= target)
                uncertainty = float(not possible[action]) + 0.5*float(len(possible[action]) == 2)
                vals[action] = (match*(gain+4*own_win+2*enemy_win), match, uncertainty)
        else:
            vals = {}
            for action in legal:
                utility, match_probability = self.expected_action_metrics(
                    action, legal, pair_map, possible, removed, counts,
                    obs.get('fate'), own, enemy, target)[:2]
                uncertainty = float(not possible[action]) + 0.5*float(len(possible[action]) == 2)
                vals[action] = (utility, match_probability, uncertainty)
        maximum = max(vals.values())
        ties = [action for action in legal if vals[action] == maximum]
        return self.rng.choice(ties)
