"""Race-specific settlement and removed UI regressions."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame
from game import fonts, presentation
from modes.tarot_race.pygame.scene import TarotRaceScene


class RaceSceneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fonts._font_cache.clear()
        pygame.init()
        presentation.deactivate()
        pygame.display.set_mode((1440, 900))

    @classmethod
    def tearDownClass(cls):
        fonts._font_cache.clear()
        pygame.quit()

    def scene(self):
        scene = TarotRaceScene(n=8, seed=2)
        scene.phase = "idle"
        scene.game.recorder = Mock()
        return scene

    def pick_pair(self, scene, matched=True):
        scene._select_card(1)
        scene.cards[1].flip = 1.0
        scene.update(0.0)
        values = scene.game.card_values()
        second = next(pos for pos in range(2, len(values))
                      if (values[pos] == scene.first_val) == matched)
        scene._select_card(second)
        scene.cards[second].flip = 1.0
        return (1, second)

    def test_match_disappears_at_settlement_with_normal_and_fate_scores(self):
        for fate in (False, True):
            with self.subTest(fate=fate):
                scene = self.scene()
                pair = self.pick_pair(scene)
                value = scene.first_val
                scene.game.fate_value = value if fate else -1
                scene.update(0.0)
                self.assertEqual(scene.game.scores, [2 if fate else 1, 0])
                self.assertEqual(scene.game.claimed, [[value], []])
                self.assertEqual(scene.game.turn, 1)
                self.assertEqual(scene.phase, "idle")
                self.assertEqual(scene.removed, set(pair))
                self.assertIsNone(scene.first_pos)
                self.assertIsNone(scene.second_pos)
                for pos in pair:
                    self.assertEqual(scene.cards[pos].fly, 0.0)
                    self.assertEqual(scene.cards[pos].vanish, 0.0)
                verdicts = [call for call in scene.game.recorder.judge_out.call_args_list
                            if call.args == ("verdict",)]
                self.assertEqual(len(verdicts), 1)
                self.assertEqual(verdicts[0].kwargs["pair"], list(pair))
                self.assertTrue(verdicts[0].kwargs["value"])

    def test_winning_pair_removed_before_online_result_is_published(self):
        scene = self.scene()
        pair = self.pick_pair(scene)
        scene.game.fate_value = scene.first_val
        scene.game.scores[0] = 2
        scene.session = Mock()
        scene.game_id = "race-test"
        scene.update(0.0)
        self.assertEqual(scene.phase, "over")
        self.assertTrue(scene.game.over)
        self.assertTrue(scene.won)
        self.assertEqual(scene.game.winner, 0)
        self.assertEqual(scene.game.scores, [4, 0])
        self.assertEqual(scene.removed, set(pair))
        state = scene.session.publish_state.call_args.args[2]
        self.assertEqual(state["phase"], "over")
        self.assertEqual(state["scores"], [4, 0])
        for pos in pair:
            self.assertEqual(state["values"][pos], -1)
        scene.session.end_game.assert_called_once_with("race-test")
        scene.game.recorder.finish.assert_called_once()
        self.assertEqual(scene.game.recorder.finish.call_args.kwargs["result"]["scores"], [4, 0])

    def test_mismatch_keeps_observation_and_teleport_sequence(self):
        scene = self.scene()
        self.pick_pair(scene, matched=False)
        scene.update(0.0)
        self.assertEqual(scene.phase, "observing")
        self.assertEqual(scene.game.scores, [0, 0])
        self.assertEqual(scene.game.turn, 1)
        self.assertEqual(scene.removed, set())
        scene.update(scene.obs_time)
        self.assertEqual(scene.phase, "vanish")
        scene.update(10.0)
        self.assertEqual(scene.phase, "hold")
        scene.update(10.0)
        self.assertEqual(scene.phase, "appear")
        scene.update(0.5)
        self.assertEqual(scene.phase, "idle")

    def test_tab_has_no_view_or_state_and_claims_are_not_drawn(self):
        scene = self.scene()
        surface = pygame.Surface((1440, 900))
        scene.draw(surface)
        before = pygame.image.tobytes(surface, "RGB")
        for kind in (pygame.KEYDOWN, pygame.KEYUP):
            scene.handle_event(pygame.event.Event(kind, key=pygame.K_TAB))
            scene.draw(surface)
            self.assertEqual(pygame.image.tobytes(surface, "RGB"), before)
        scene.game.claimed = [[1, 2], [3, 4]]
        scene.draw(surface)
        self.assertEqual(pygame.image.tobytes(surface, "RGB"), before)
        self.assertFalse(hasattr(scene, "tab_held"))
        self.assertFalse(hasattr(scene, "_draw_tab"))
        self.assertFalse(hasattr(scene, "_draw_edges"))


if __name__ == "__main__":
    unittest.main()
