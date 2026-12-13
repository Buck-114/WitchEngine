"""Opening fate animation: continuity, actual face, and pure rendering."""
import os
import pickle
import random
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame
from game import fonts, metrics, presentation, style
from modes.tarot_race.pygame.scene import FATE_TIME, TarotRaceScene


class FateIntroTests(unittest.TestCase):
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

    def frame(self, scene, time, size):
        scene.fate_timer = time
        surface = pygame.Surface(size)
        surface.fill((28, 18, 35))
        scene._draw_fate(surface, metrics.Ui(*size), *size)
        return surface

    def test_distinct_animation_frames_at_three_sizes(self):
        scene = TarotRaceScene(n=12, seed=7)
        for size in ((960, 600), (1440, 900), (1920, 1080)):
            frames = []
            for time in (0.0, 0.6, 1.15, 1.5, 1.775, 2.1):
                image = self.frame(scene, time, size)
                # Exclude the countdown, so it cannot make a static card pass.
                crop = image.subsurface((0, size[1] // 4, size[0], size[1] // 2))
                frames.append(pygame.image.tobytes(crop, 'RGB'))
            self.assertEqual(len(set(frames)), len(frames), size)

    def test_final_face_is_actual_fate_and_holds(self):
        scene = TarotRaceScene(n=22, seed=9)
        for value in (1, 12, 22):
            scene.game.fate_value = value
            for time in (2.05, 2.5, 2.99):
                with patch('game.style.draw_card', wraps=style.draw_card) as draw:
                    self.frame(scene, time, (960, 600))
                card = draw.call_args.args[1]
                self.assertEqual(card.value, value)
                self.assertEqual(card.flip, 1.0)

    def test_render_does_not_mutate_core_rng_or_replay(self):
        scene = TarotRaceScene(n=12, seed=7)
        before = pickle.dumps(scene.game)
        rng_before = random.getstate()
        for time in (0.0, 0.6, 1.15, 1.775, 2.9, 0.0):
            self.frame(scene, time, (960, 600))
        self.assertEqual(pickle.dumps(scene.game), before)
        self.assertEqual(random.getstate(), rng_before)

    def test_chosen_card_continuous_at_stage_boundaries(self):
        scene = TarotRaceScene(n=12, seed=7)
        for boundary in (0.65, 0.75, 1.5, 2.05):
            states = []
            for time in (boundary - 0.0001, boundary + 0.0001):
                with patch('game.style.draw_card', wraps=style.draw_card) as draw:
                    self.frame(scene, time, (1440, 900))
                card, rect = draw.call_args.args[1:3]
                states.append((card.flip, rect))
            self.assertLess(abs(states[0][0] - states[1][0]), 0.002)
            for a, b in zip(states[0][1], states[1][1]):
                self.assertLessEqual(abs(a - b), 1)

    def test_original_timer_input_and_restart_behavior(self):
        scene = TarotRaceScene(n=12, seed=7)
        before = pickle.dumps(scene.game)
        scene.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                             button=1, pos=(480, 300)))
        self.assertEqual(pickle.dumps(scene.game), before)
        scene.update(2.99)
        self.assertEqual(scene.phase, 'fate')
        scene.update(FATE_TIME - 2.99)
        self.assertEqual(scene.phase, 'idle')
        scene.restart()
        self.assertEqual(scene.phase, 'fate')
        self.assertEqual(scene.fate_timer, 0.0)
        self.assertEqual(FATE_TIME, 3.0)


if __name__ == '__main__':
    unittest.main()
