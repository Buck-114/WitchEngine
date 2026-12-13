import unittest
from fractions import Fraction

from modes.tarot_race.combinatorial import initial_belief, solve_small_game


class CombinatorialRaceTests(unittest.TestCase):
    def test_three_pair_prior_enumerates_all_labeled_boards(self):
        belief = initial_belief(3)
        self.assertEqual(len(belief), 90)
        self.assertEqual({weight for _, weight in belief}, {1})
        self.assertTrue(all(board.count(0) == 2 and
                            board.count(1) == 2 and board.count(2) == 2
                            for board, _ in belief))

    def test_tiny_public_belief_game_is_exact_and_position_symmetric(self):
        result = solve_small_game(n=3, target_score=2, horizon=4)
        self.assertEqual(result["player0_value"], Fraction(-1, 20))
        self.assertEqual(set(result["root_first_position_values"].values()),
                         {Fraction(-1, 20)})
        self.assertGreater(result["turn_states_cached"], 0)
        self.assertGreater(result["second_pick_states_cached"], 0)

    def test_original_target_four_is_degenerate_at_three_pairs(self):
        result = solve_small_game(n=3, target_score=4, horizon=4)
        self.assertEqual(result["player0_value"], Fraction(0))
        self.assertEqual(set(result["root_first_position_values"].values()),
                         {Fraction(0)})

    def test_solver_bounds_are_explicit(self):
        with self.assertRaises(ValueError):
            initial_belief(4)
        with self.assertRaises(ValueError):
            solve_small_game(n=3, target_score=4, horizon=5)


if __name__ == "__main__":
    unittest.main()
