"""Setup layout parameters stay connected to drawing and mouse input."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pygame
from game import metrics, presentation, style
from game.scene_mode_setup import ModeSetupScene
from game.scene_settings import SettingsScene
from modes.classic.pygame.scene_setup import SetupScene


class SetupLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        presentation.deactivate()
        cls.screen = pygame.display.set_mode((1440, 900))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.saved = dict(metrics.LAYOUT)
        self.addCleanup(metrics.LAYOUT.update, self.saved)
        self.addCleanup(metrics.end_regions)

    def draw_regions(self, scene):
        metrics.begin_regions(self.screen)
        with patch.object(style, "draw_intro_bg"):
            scene.draw(self.screen)
        return metrics.layout_regions()

    def test_arrow_size_is_mode_specific_and_live(self):
        for scene, mode in ((SetupScene("classic"), "classic"),
                            (ModeSetupScene("fate_battle"), "fate_battle")):
            key = f"setup.{mode}.settings.arrow_size"
            metrics.LAYOUT[key] = 96
            with patch.object(style, "draw_arrow_button") as draw:
                regions = self.draw_regions(scene)
            self.assertTrue(draw.called)
            self.assertTrue(all(call.kwargs["size"] == 96
                                for call in draw.call_args_list))
            arrow_regions = [region for region in regions
                             if key in region["keys"]]
            self.assertTrue(arrow_regions)
            self.assertTrue(all(region["rect"].width >= 96
                                for region in arrow_regions))

    def test_namespaced_arrow_hitbox_drives_mouse_adjustment(self):
        scene = SetupScene("witch")
        metrics.LAYOUT["setup.witch.settings.arrow_size"] = 96
        metrics.LAYOUT["setup.witch.settings.tri_hit"] = 50
        ui = metrics.for_screen(self.screen)
        row = next(row for row in scene._rows(ui) if row.get("plus_on", True))
        center = scene._arrow_center(ui.W // 2, row, "plus", ui)
        event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                   pos=(center[0] + 45, center[1]))
        with patch.object(scene, "_adjust") as adjust:
            scene.handle_event(event)
        adjust.assert_called_once_with(row["key"], 1)

    def test_each_mode_regions_use_its_own_parameter_keys(self):
        scenes = [(SetupScene(mode), mode) for mode in ("classic", "witch", "net")]
        scenes += [(ModeSetupScene(mode), mode)
                   for mode in ("tarot_duel", "tarot_race", "fate_battle")]
        for scene, mode in scenes:
            with self.subTest(mode=mode):
                regions = self.draw_regions(scene)
                keys = {key for region in regions for key in region["keys"]}
                self.assertTrue(any(key.startswith(f"setup.{mode}.") for key in keys))

    def test_system_settings_keeps_its_general_arrow_layout(self):
        scene = SettingsScene()
        metrics.LAYOUT["settings.arrow_size"] = 52
        with patch.object(style, "draw_arrow_button") as draw:
            self.draw_regions(scene)
        self.assertTrue(draw.called)
        self.assertTrue(all(call.kwargs["size"] == 52
                            for call in draw.call_args_list))


if __name__ == "__main__":
    unittest.main()
