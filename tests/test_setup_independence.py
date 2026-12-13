"""Per-mode setup parameters stay independent and editable."""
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
from game import assets, fonts, metrics, presentation, style
from game.config import DIFFICULTY_NAMES
from game.scene_mode_setup import BOT_TIERS, ModeSetupScene
from modes.tarot_race.agent.tier_catalog import RACE_AGENT_TIERS
from modes.classic.pygame.scene_setup import SetupScene


MODES = ("classic", "witch", "net", "tarot_duel", "tarot_race", "fate_battle")


class SetupIndependenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fonts._font_cache.clear()
        pygame.init()
        presentation.deactivate()
        cls.screen = pygame.display.set_mode((1440, 900))

    @classmethod
    def tearDownClass(cls):
        fonts._font_cache.clear()
        pygame.quit()

    def setUp(self):
        self.saved = dict(metrics.LAYOUT)
        self.addCleanup(metrics.LAYOUT.update, self.saved)
        self.addCleanup(metrics.end_regions)
        self.addCleanup(metrics.setup_region_mode, None)

    def scenes(self):
        return [SetupScene(mode) for mode in ("classic", "witch", "net")] + [
            ModeSetupScene(mode) for mode in ("tarot_duel", "tarot_race", "fate_battle")]

    def regions(self, scene):
        metrics.begin_regions(self.screen)
        with patch.object(style, "draw_intro_bg"):
            scene.draw(self.screen)
        return metrics.layout_regions()

    def test_every_mode_has_namespaced_geometry_and_component_fonts(self):
        for mode in MODES:
            for key in ("settings.panel_w", "settings.row_start",
                        "settings.arrow_size", "classic_setup.draw.font_26",
                        "mode_setup.draw.font_26"):
                self.assertIn(f"setup.{mode}.{key}", metrics.LAYOUT)

    def test_changing_one_mode_does_not_move_another(self):
        scenes = {scene.layout_mode: scene for scene in
                  (SetupScene("classic"), SetupScene("witch"), SetupScene("net"))}
        scenes.update({mode: ModeSetupScene(mode) for mode in
                       ("tarot_duel", "tarot_race", "fate_battle")})
        ui = metrics.for_screen(self.screen)
        for mode, scene in scenes.items():
            before = {name: [row["y"] for row in other._rows(ui)]
                      for name, other in scenes.items()}
            metrics.LAYOUT[f"setup.{mode}.settings.row_start"] += 31
            self.assertEqual([row["y"] for row in scene._rows(ui)],
                             [y + ui.px(31) for y in before[mode]])
            for other_mode, other in scenes.items():
                if other_mode != mode:
                    self.assertEqual([row["y"] for row in other._rows(ui)],
                                     before[other_mode])

    def test_regions_reference_active_mode_parameters(self):
        for scene in self.scenes():
            with self.subTest(mode=scene.layout_mode if isinstance(scene, SetupScene) else scene.mode):
                regions = self.regions(scene)
                keys = {key for region in regions for key in region["keys"]}
                mode = scene.layout_mode if isinstance(scene, SetupScene) else scene.mode
                self.assertTrue(keys)
                self.assertTrue(all(key.startswith(f"setup.{mode}.") for key in keys))
                self.assertTrue(all(key in metrics.LAYOUT for key in keys))

    def test_tarot_duel_deck_defaults_to_simplified_and_adjusts(self):
        scene = ModeSetupScene("tarot_duel")
        self.assertEqual(scene.config["deck"], assets.DECK_SIMPLE)
        row = next(row for row in scene._rows(metrics.for_screen(self.screen))
                   if row["key"] == "deck")
        scene._adjust("deck", 1)
        self.assertEqual(scene.config["deck"], assets.DECK_TAROT)
        scene._adjust("deck", -1)
        self.assertEqual(scene.config["deck"], assets.DECK_SIMPLE)

    def test_race_labels_are_distinct_from_duel_labels(self):
        ui = metrics.for_screen(self.screen)
        expected = {
            "tarot_race": [
                ("n", "卡牌对数"), ("time", "观察时间"),
                ("player_bot", "对手 Player 难度"),
                ("assist", "辅助记忆")],
            "tarot_duel": [
                ("n", "卡牌对数"), ("time", "观察时间"),
                ("deck", "牌面样式"), ("pairing", "配对方式"),
                ("reaction", "反应时间"), ("player_bot", "对手玩家难度"),
                ("witch_bot", "对手魔女难度"), ("assist", "辅助记忆")],
        }
        for mode, rows in expected.items():
            with self.subTest(mode=mode):
                scene = ModeSetupScene(mode)
                self.assertEqual([(row["key"], row["label"])
                                  for row in scene._rows(ui)], rows)

    def test_race_and_duel_keep_their_own_difficulty_ranges(self):
        ui = metrics.for_screen(self.screen)
        for mode, key, choices in (
                ("tarot_race", "player_bot", RACE_AGENT_TIERS),
                ("tarot_duel", "player_bot", DIFFICULTY_NAMES),
                ("tarot_duel", "witch_bot", DIFFICULTY_NAMES)):
            for initial, delta, index in ((-99, -1, 0), (99, 1, len(choices) - 1)):
                with self.subTest(mode=mode, key=key, index=index):
                    scene = ModeSetupScene(mode, {key: initial})
                    self.assertEqual(scene.config[key], index)
                    scene._adjust(key, delta)
                    self.assertEqual(scene.config[key], index)
                    row = next(row for row in scene._rows(ui) if row["key"] == key)
                    self.assertEqual(row["value"], choices[index])
                    self.assertEqual(row["minus_on"], index > 0)
                    self.assertEqual(row["plus_on"], index < len(choices) - 1)

    def test_duel_adjustments_do_not_change_race_configuration(self):
        race = ModeSetupScene("tarot_race", {"bot": 1})
        before = dict(race.config)
        duel = ModeSetupScene("tarot_duel")
        for key in ("n", "time", "deck", "pairing", "reaction",
                    "player_bot", "witch_bot", "assist"):
            duel._adjust(key, 1)
        self.assertEqual(race.config, before)
        self.assertEqual(race.config["player_bot"], 1)
        self.assertNotIn("witch_bot", race.config)

    def test_race_discards_stale_witch_settings_and_migrates_only_player(self):
        for stale in (0, 4, 99, "obsolete"):
            with self.subTest(witch_bot=stale):
                scene = ModeSetupScene("tarot_race", {"witch_bot": stale, "bot": 3})
                self.assertNotIn("witch_bot", scene.config)
                self.assertNotIn("bot", scene.config)
                self.assertEqual(scene.config["player_bot"], 3)
                scene._adjust("witch_bot", 1)
                self.assertNotIn("witch_bot", scene.config)
                self.assertNotIn("witch_bot", [row["key"] for row in
                    scene._rows(metrics.for_screen(self.screen))])
        scene = ModeSetupScene("tarot_race", {"bot": 3, "player_bot": 0})
        self.assertEqual(scene.config["player_bot"], 0)

    def test_reset_page_only_resets_that_modes_setup_parameters(self):
        classic_key = "setup.classic.settings.panel_w"
        witch_key = "setup.witch.settings.panel_w"
        classic_default = metrics.DEFAULTS[classic_key]
        witch_default = metrics.DEFAULTS[witch_key]
        metrics.LAYOUT[classic_key] = classic_default + 75
        metrics.LAYOUT[witch_key] = witch_default + 75
        metrics.reset_page("经典设置")
        self.assertEqual(metrics.LAYOUT[classic_key], classic_default)
        self.assertEqual(metrics.LAYOUT[witch_key], witch_default + 75)

    def test_mode_setup_has_no_explanatory_notes(self):
        for mode in ("tarot_duel", "tarot_race", "fate_battle"):
            scene = ModeSetupScene(mode)
            self.assertNotIn("notes", scene.info)


if __name__ == "__main__":
    unittest.main()
