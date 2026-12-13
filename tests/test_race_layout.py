"""Race board geometry stays below the HUD and matches pointer targets."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame
from game import fonts, layout, metrics, presentation
from modes.classic.pygame.scene_standard import StandardScene
from modes.tarot_race.pygame.hud import header_rect
from modes.tarot_race.pygame.scene import TarotRaceScene


class RaceLayoutTests(unittest.TestCase):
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

    def test_all_card_counts_fit_under_header_at_supported_sizes(self):
        sizes = ((960, 600), (1440, 900), (1920, 1080))
        for count in (8, 12, 22):
            scene = TarotRaceScene(n=count, seed=2)
            for width, height in sizes:
                with self.subTest(count=count, size=(width, height)):
                    rects = scene._board_rects(width, height)
                    self.assertEqual(len(rects), 2 * count)
                    self.assertTrue(all(rect.w > 0 and rect.h > 0
                                        for rect in rects.values()))
                    self.assertTrue(all(rect.left >= round(width * 0.05)
                                        and rect.right <= width - round(width * 0.05)
                                        for rect in rects.values()))
                    self.assertGreaterEqual(min(rect.top for rect in rects.values()),
                                            header_rect(width, height).bottom)
                    self.assertLessEqual(max(rect.bottom for rect in rects.values()),
                                         height - max(metrics.LAYOUT['game.card_bottom'],
                                                       int(height * metrics.LAYOUT['game.card_margin'])))

    def test_bottom_reserve_uses_standard_settings(self):
        scene = TarotRaceScene(n=12, seed=2)
        for bottom, margin in ((30, 0.1), (150, 0.08)):
            with patch.dict(metrics.LAYOUT, {'game.card_bottom': bottom,
                                            'game.card_margin': margin}):
                with patch.object(layout, 'compute_layout', wraps=layout.compute_layout) as compute:
                    scene._card_rects(1440, 900)
                self.assertEqual(compute.call_args.kwargs['bottom'], max(bottom, int(900 * margin)))

    def test_draw_annotation_and_click_use_same_rectangles(self):
        scene = TarotRaceScene(n=8, seed=2)
        scene.phase = "idle"
        surface = pygame.Surface((1440, 900))
        scene.draw(surface)
        drawn = dict(scene.rects)
        self.assertEqual(scene._annotation_rects(), drawn)
        target = drawn[1]
        with patch.object(scene, "_select_card") as select:
            scene._handle_card_click(target.center)
        select.assert_called_once_with(1)

    def test_standard_scene_hook_preserves_default_layout(self):
        scene = StandardScene(4)
        size = (1440, 900)
        expected = layout.card_rects(
            8, *size, metrics.Ui(*size).px(scene.grid_top))
        self.assertEqual(scene._card_rects(*size), expected)


if __name__ == "__main__":
    unittest.main()
