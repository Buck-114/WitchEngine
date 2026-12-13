"""Compare public dual-array probabilities with enumerated hidden worlds."""
from collections import Counter
from itertools import permutations
import random
import unittest

import numpy as np

from modes.tarot_race.dual_policy import DualArrayRacePolicy
from modes.tarot_race.public_state import PublicCardState


class DualArrayExactProbabilityTests(unittest.TestCase):
    def check_worlds(self, n, state, worlds):
        snapshot = state.snapshot()
        obs = {'n': n, 'card_state': snapshot}
        probabilities = DualArrayRacePolicy.card_distributions(obs)
        total = sum(worlds.values())
        active = [p for p in range(1, 2 * n + 1) if p not in snapshot['removed']]
        pair_map = snapshot['pair_map']
        possible = [set(values) for values in snapshot['possible_values']]
        removed = set(snapshot['removed'])
        counts = DualArrayRacePolicy._counts(n, pair_map, possible, removed)
        for position in active:
            if not possible[position]:
                self.assertEqual(pair_map[position], 0)
            elif len(possible[position]) == 1:
                self.assertEqual(pair_map[position], position)
            else:
                self.assertNotIn(pair_map[position], (0, position))
                self.assertEqual(possible[position], possible[pair_map[position]])
        for first in active:
            expected = np.zeros(n + 1)
            for board, weight in worlds.items():
                expected[board[first - 1]] += weight / total
            np.testing.assert_allclose(probabilities[first], expected, atol=1e-12)
            for other in active:
                if first == other:
                    continue
                expected_pair = sum(weight for board, weight in worlds.items()
                                    if board[first - 1] == board[other - 1]) / total
                actual_pair = DualArrayRacePolicy._p_match(
                    first, other, pair_map, possible, removed, counts)
                self.assertAlmostEqual(actual_pair, expected_pair, places=12)
            for value in range(1, n + 1):
                conditional = {board: weight for board, weight in worlds.items()
                               if board[first - 1] == value}
                mass = sum(conditional.values())
                if mass == 0:
                    continue
                for other in active:
                    if first == other:
                        continue
                    expected_match = sum(weight for board, weight in conditional.items()
                                         if board[other - 1] == value) / mass
                    actual = DualArrayRacePolicy._conditional_match(
                        first, other, value, pair_map, possible, removed, counts)
                    self.assertAlmostEqual(actual, expected_match, places=12,
                                           msg=str((snapshot, first, other, value)))

    def test_every_marginal_and_conditional_matches_enumerated_worlds(self):
        for n in (2, 3):
            initial_worlds = set(permutations(list(range(1, n + 1)) * 2))
            for seed in range(5):
                rng = random.Random(seed)
                worlds = Counter({board: 1.0 for board in initial_worlds})
                state = PublicCardState(n)
                self.check_worlds(n, state, worlds)
                for _ in range(12):
                    active = [p for p in range(1, 2 * n + 1) if p not in state.removed]
                    if not active:
                        break
                    pair = rng.sample(active, 2)
                    revealed = []
                    for position in pair:
                        board = rng.choices(list(worlds), weights=list(worlds.values()))[0]
                        value = board[position - 1]
                        worlds = Counter({b: w for b, w in worlds.items()
                                          if b[position - 1] == value})
                        state.reveal(position, value)
                        revealed.append(value)
                        self.check_worlds(n, state, worlds)
                    matched = revealed[0] == revealed[1]
                    state.settle(matched, pair)
                    successors = Counter()
                    first, second = pair[0] - 1, pair[1] - 1
                    for board, weight in worlds.items():
                        changed = list(board)
                        if matched:
                            changed[first] = changed[second] = -1
                            successors[tuple(changed)] += weight
                        else:
                            successors[board] += weight / 2
                            changed[first], changed[second] = changed[second], changed[first]
                            successors[tuple(changed)] += weight / 2
                    worlds = successors
                    self.check_worlds(n, state, worlds)


if __name__ == '__main__':
    unittest.main()
