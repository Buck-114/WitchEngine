"""Two-ply greedy policy over the public dual-array card state."""
from collections import Counter
import random

from modes.tarot_race.public_state import public_state_from_observation


class TwoPlyGreedyRacePolicy:
    """Maximize a race-progress potential through the opponent's next turn.

    The score potential is a bounded heuristic, not an estimated win rate.
    Immediate match results and terminal wins are modeled exactly; the opponent
    adapts its second pick to the first reveal and chooses a minimizing reply.
    """

    def __init__(self, seed=0):
        if type(seed) is not int:
            raise ValueError('seed must be an integer')
        self.rng = random.Random(seed)

    @staticmethod
    def _snapshot(observation):
        n = observation.get('n')
        if type(n) is not int or n < 1:
            raise ValueError('observation n must be a positive integer')
        snapshot = observation.get('card_state')
        if snapshot is None:
            snapshot = public_state_from_observation(observation)
        if not isinstance(snapshot, dict):
            raise ValueError('public card state must be a dictionary')
        pair_map = snapshot.get('pair_map')
        possible = snapshot.get('possible_values')
        removed = set(snapshot.get('removed', ()))
        if (not isinstance(pair_map, (list, tuple)) or len(pair_map) != 2*n+1 or
                not isinstance(possible, (list, tuple)) or len(possible) != 2*n+1):
            raise ValueError('invalid public card state arrays')
        return list(pair_map), [set(values) for values in possible], removed

    @staticmethod
    def _counts(n, pair_map, possible, removed):
        counts = Counter({value: 2 for value in range(1, n + 1)})
        for position in range(1, 2 * n + 1):
            values = possible[position]
            if len(values) == 1:
                counts[next(iter(values))] -= 1
            elif len(values) == 2 and position not in removed:
                partner = pair_map[position]
                if partner not in (0, position) and position < partner:
                    for value in values:
                        counts[value] -= 1
        if any(count < 0 for count in counts.values()):
            raise ValueError('public knowledge exceeds deck multiplicities')
        return counts

    @staticmethod
    def _copy_state(state):
        pair_map, possible, removed = state
        return pair_map.copy(), [values.copy() for values in possible], removed.copy()

    @classmethod
    def _reveal_distribution(cls, state, position, n):
        pair_map, possible, removed = state
        if position in removed:
            raise ValueError('cannot reveal a removed position')
        values = possible[position]
        if len(values) == 1:
            distribution = {next(iter(values)): 1.0}
        elif len(values) == 2 and pair_map[position] not in (0, position):
            distribution = {value: 0.5 for value in values}
        elif not values and pair_map[position] == 0:
            counts = cls._counts(n, pair_map, possible, removed)
            total = sum(counts.values())
            if total <= 0:
                raise ValueError('unknown position has no remaining card mass')
            distribution = {value: count / total for value, count in counts.items()
                            if count > 0}
        else:
            raise ValueError('invalid public card-state entry')
        return [(value, probability,
                 cls._apply_reveal(state, position, value))
                for value, probability in distribution.items()]

    @classmethod
    def _apply_reveal(cls, state, position, value):
        pair_map, possible, removed = cls._copy_state(state)
        support = possible[position]
        if support and value not in support:
            raise ValueError('reveal contradicts public card knowledge')
        partner = pair_map[position]
        if partner not in (0, position):
            other_values = possible[partner] - {value}
            if len(other_values) != 1:
                raise ValueError('reveal contradicts the uncertain pair')
            possible[partner] = other_values
            pair_map[partner] = partner
        pair_map[position] = position
        possible[position] = {value}
        return pair_map, possible, removed

    @classmethod
    def _settle(cls, state, first, first_value, second, second_value):
        pair_map, possible, removed = cls._copy_state(state)
        if first_value == second_value:
            for position in (first, second):
                partner = pair_map[position]
                if partner not in (0, position):
                    pair_map[partner] = partner
                pair_map[position] = position
                removed.add(position)
        else:
            pair_map[first] = second
            pair_map[second] = first
            uncertain = {first_value, second_value}
            possible[first] = uncertain.copy()
            possible[second] = uncertain.copy()
        return pair_map, possible, removed

    @classmethod
    def _action_groups(cls, state, legal):
        """Group position-equivalent actions; only one representative is scored."""
        pair_map, possible, _ = state
        groups = {}
        for position in legal:
            values = possible[position]
            if len(values) == 1:
                signature = ('known', next(iter(values)))
            elif len(values) == 2 and pair_map[position] not in (0, position):
                signature = ('block', tuple(sorted(values)))
            elif not values and pair_map[position] == 0:
                signature = ('unknown',)
            else:
                raise ValueError('invalid public card-state entry')
            groups.setdefault(signature, []).append(position)
        return list(groups.values())

    @classmethod
    def _canonical_state_key(cls, state, n):
        """Ignore board labels so symmetric public states share a cache entry."""
        pair_map, possible, removed = state
        singles = Counter()
        blocks = Counter()
        seen = set()
        for position in range(1, 2 * n + 1):
            if position in removed:
                continue
            values = possible[position]
            if len(values) == 1:
                singles[next(iter(values))] += 1
            elif len(values) == 2 and pair_map[position] not in (0, position):
                partner = pair_map[position]
                key = (min(position, partner), max(position, partner))
                if key not in seen:
                    seen.add(key)
                    blocks[tuple(sorted(values))] += 1
            elif values or pair_map[position] != 0:
                raise ValueError('invalid public card-state entry')
        counts = cls._counts(n, pair_map, possible, removed)
        return (tuple(sorted(singles.items())), tuple(sorted(blocks.items())),
                tuple(sorted((value, count) for value, count in counts.items()
                             if count > 0)))

    @staticmethod
    def _score_potential(own_score, enemy_score, target):
        """Return normalized score progress, with exact terminal utilities."""
        if own_score >= target:
            return 1.0
        if enemy_score >= target:
            return -1.0
        remaining = 2 * target - own_score - enemy_score
        return (own_score - enemy_score) / remaining

    @classmethod
    def _joint_same_value_probability(cls, first, second, value, state,
                                      distributions, counts):
        pair_map, possible, _ = state
        if pair_map[first] == second and pair_map[second] == first:
            return 0.0
        first_unknown = not possible[first]
        second_unknown = not possible[second]
        if first_unknown and second_unknown:
            total = sum(counts.values())
            count = counts.get(value, 0)
            if total < 2:
                return 0.0
            return count * (count - 1) / (total * (total - 1))
        return (distributions[first].get(value, 0.0) *
                distributions[second].get(value, 0.0))

    @classmethod
    def _opponent_next_value(cls, state, n, own_score, enemy_score,
                             fate, target, cache):
        """Minimize our expected score potential over the opponent's turn."""
        key = (cls._canonical_state_key(state, n), own_score, enemy_score,
               fate, target)
        if key in cache:
            return cache[key]

        pair_map, possible, removed = state
        legal = [position for position in range(1, 2 * n + 1)
                 if position not in removed]
        baseline = cls._score_potential(own_score, enemy_score, target)
        if len(legal) < 2:
            cache[key] = baseline
            return baseline
        counts = cls._counts(n, pair_map, possible, removed)
        total = sum(counts.values())
        distributions = {}
        for position in legal:
            values = possible[position]
            if len(values) == 1:
                distributions[position] = {next(iter(values)): 1.0}
            elif len(values) == 2 and pair_map[position] not in (0, position):
                distributions[position] = {value: 0.5 for value in values}
            elif not values and pair_map[position] == 0:
                distributions[position] = {
                    value: count / total for value, count in counts.items()
                    if count > 0
                }
            else:
                raise ValueError('invalid public card-state entry')

        best_first = float('inf')
        for first in legal:
            expected = baseline
            for value in range(1, n + 1):
                best_joint = 0.0
                for second in legal:
                    if second == first:
                        continue
                    joint = cls._joint_same_value_probability(
                        first, second, value, state, distributions, counts)
                    if joint > best_joint:
                        best_joint = joint
                points = 2 if value == fate else 1
                matched_potential = cls._score_potential(
                    own_score, enemy_score + points, target)
                expected += best_joint * (matched_potential - baseline)
            best_first = min(best_first, expected)
        cache[key] = best_first
        return best_first

    @classmethod
    def _round_utility(cls, state_after_first, first, first_value,
                       second, second_value, own_score, enemy_score,
                       n, fate, target, cache):
        points = 2 if first_value == fate else 1
        matched = first_value == second_value
        next_state = cls._settle(state_after_first, first, first_value,
                                 second, second_value)
        if matched and own_score + points >= target:
            return 1.0
        if matched:
            own_score += points
        return cls._opponent_next_value(
            next_state, n, own_score, enemy_score, fate, target, cache)

    @classmethod
    def _best_second_value(cls, state_after_first, first, first_value,
                           legal, own_score, enemy_score, n, fate, target,
                           cache):
        groups = cls._action_groups(state_after_first, legal)
        best = float('-inf')
        for group in groups:
            second = group[0]
            expected = 0.0
            for second_value, probability, state_after_second in cls._reveal_distribution(
                    state_after_first, second, n):
                expected += probability * cls._round_utility(
                    state_after_second, first, first_value, second, second_value,
                    own_score, enemy_score, n, fate, target, cache)
            best = max(best, expected)
        return best

    def choose_action(self, observation):
        legal = list(observation.get('legal_actions', ()))
        if not legal:
            raise ValueError('observation has no legal actions')
        n = observation.get('n')
        state = self._snapshot(observation)
        turn = observation['turn']
        own_score, enemy_score = (observation['scores'][turn],
                                  observation['scores'][1 - turn])
        fate = observation.get('fate')
        target = observation['target_score']
        cache = {}
        first = observation.get('first')

        if first is not None:
            first_position = first['position']
            first_value = first['value']
            values = {}
            for group in self._action_groups(state, legal):
                second = group[0]
                expected = 0.0
                for second_value, probability, state_after_second in self._reveal_distribution(
                        state, second, n):
                    expected += probability * self._round_utility(
                        state_after_second, first_position, first_value,
                        second, second_value, own_score, enemy_score, n,
                        fate, target, cache)
                for position in group:
                    values[position] = expected
        else:
            group_values = []
            for group in self._action_groups(state, legal):
                first_position = group[0]
                expected = 0.0
                for first_value, probability, state_after_first in self._reveal_distribution(
                        state, first_position, n):
                    second_legal = [position for position in legal
                                    if position != first_position]
                    second_value = self._best_second_value(
                        state_after_first, first_position, first_value,
                        second_legal, own_score, enemy_score, n, fate,
                        target, cache)
                    expected += probability * second_value
                group_values.append((expected, group))
            best = max(value for value, _ in group_values)
            tied = [position for value, group in group_values
                    if abs(value - best) <= 1e-12 for position in group]
            return self.rng.choice(tied)

        best = max(values.values())
        tied = [position for position, value in values.items()
                if abs(value - best) <= 1e-12]
        return self.rng.choice(tied)
