"""Headless command-boundary regressions for Fate Battle and Tarot Race."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modes.cards import from_display, number_range, to_display
from modes.presentation import ModePresenter
from modes.fate_battle.judge.game import FateBattleGame
from modes.tarot_race.judge.game import TarotRaceGame


class BattleHeadlessTests(unittest.TestCase):
    def pair_positions(self, game):
        values = game.card_values()
        pairs = {}
        for position in range(1, game.size + 1):
            if game.is_playable(position):
                pairs.setdefault(values[position], []).append(position)
        return next(positions[:2] for positions in pairs.values()
                    if len(positions) >= 2)

    def test_card_label_conversion_preserves_deck_ranges(self):
        self.assertEqual(number_range(8, 0), (1, 8))
        self.assertEqual(number_range(8, 1), (0, 7))
        self.assertEqual(to_display(1, 0), 1)
        self.assertEqual(to_display(1, 1), 0)
        self.assertEqual(from_display(0, 1), 1)
        self.assertEqual(from_display(8, 0), 8)

    def test_race_commands_return_results_and_transitions(self):
        game = TarotRaceGame(n=8, seed=3, human_seats=[True, True])
        presenter = ModePresenter(game)
        first, second = self.pair_positions(game)
        values = game.card_values()
        self.assertEqual(presenter.call("pick", position=first), values[first])
        self.assertEqual(presenter.cue("flip").payload["position"], first)
        self.assertEqual(presenter.call("pick", position=second), values[second])
        self.assertIn("card_revealed", [e.kind for e in presenter.last_transition.events])
        matched = presenter.call("settle")
        self.assertIn(matched, (0, 1))
        self.assertIn("pair_resolved", [e.kind for e in presenter.last_transition.events])

    def test_fate_commands_return_results_and_transitions(self):
        game = FateBattleGame(n=8, players=2, seed=4,
                              seats=[{"name": "a", "bot": False},
                                     {"name": "b", "bot": False}])
        presenter = ModePresenter(game)
        first, second = self.pair_positions(game)
        values = game.card_values()
        self.assertEqual(presenter.call("pick", position=first), values[first])
        self.assertEqual(presenter.call("pick", position=second), values[second])
        self.assertEqual(presenter.cue("flip").payload["position"], second)
        self.assertTrue(presenter.call("settle"))
        self.assertIn("pair_resolved", [e.kind for e in presenter.last_transition.events])
        self.assertEqual(game.phase, "placing")

    def test_disconnect_commands_own_domain_mutations(self):
        race = TarotRaceGame(n=8, seed=5, human_seats=[True, True])
        race_presenter = ModePresenter(race)
        self.assertTrue(race_presenter.call("take_over", index=1, seed=5, tier=0))
        self.assertFalse(race.human_seats[1])
        self.assertTrue(race_presenter.call("forfeit", index=1))
        self.assertEqual((race.over, race.winner, race.won), (True, 0, True))

        fate = FateBattleGame(n=8, players=2, seed=6,
                              seats=[{"name": "a", "bot": False},
                                     {"name": "b", "bot": False}])
        fate_presenter = ModePresenter(fate)
        other = 1 - fate.current
        self.assertTrue(fate_presenter.call("take_over", index=other,
                                            seed=6, tier=0))
        self.assertFalse(fate.players[other].human)
        self.assertTrue(fate_presenter.call("forfeit", index=other))
        self.assertEqual(fate.players[other].hp, 0)
        self.assertTrue(fate.over)
        self.assertNotEqual(fate.winner, other)


if __name__ == "__main__":
    unittest.main()
