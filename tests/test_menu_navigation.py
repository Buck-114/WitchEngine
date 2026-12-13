"""Menu navigation and quit confirmation, without network or user records."""
import os
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pygame
from game.app import App
from game.scene_intro import CATEGORIES


class MenuNavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((1440, 900))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.patches = ExitStack()
        self.addCleanup(self.patches.close)
        # Exercise App routing, but never create games, load records or connect.
        for name in ("SetupScene", "ModeSetupScene", "LobbyScene",
                     "ReplayListScene", "StatsScene", "SettingsScene",
                     "TutorialScene", "FoolJourneyScene", "ThreeSpreadScene"):
            constructor = self.patches.enter_context(patch("game.app." + name))
            constructor.return_value.annotator = None
        self.patches.enter_context(patch("game.app.NetSession.host",
                                        side_effect=AssertionError("network")))
        self.patches.enter_context(patch("game.app.NetSession.join",
                                        side_effect=AssertionError("network")))
        self.app = App(screen=self.screen)
        pygame.event.clear()

    def events(self, *events):
        with patch("pygame.event.get", return_value=list(events)):
            self.app._process_events()

    def key(self, key):
        self.events(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0))

    def state(self):
        intro = self.app.intro
        return (intro.category, intro.sub, intro.col,
                intro.display, intro.target)

    def test_every_scene_entry_retains_navigation_on_escape(self):
        for category in CATEGORIES:
            for item in category["items"]:
                if item["action"] in (None, "quit", "debug"):
                    continue
                with self.subTest(category=category["key"], item=item["key"]):
                    self.app._show_intro()
                    intro = self.app.intro
                    intro.select_category(category["key"])
                    intro.select_item(item["key"])
                    before = self.state()
                    self.key(pygame.K_RETURN)
                    self.assertNotEqual(self.app.scene, "intro")
                    self.key(pygame.K_ESCAPE)
                    if self.app.exit_dialog.active:
                        self.key(pygame.K_RETURN)
                    self.assertEqual(self.app.scene, "intro")
                    self.assertIs(self.app.intro, intro)
                    self.assertEqual(self.state(), before)

    def test_debug_toggle_is_a_system_item(self):
        intro = self.app.intro
        self.assertNotIn("debug", intro._buttons(self.screen))
        intro.select_category("system")
        intro.select_item("debug")
        self.key(pygame.K_RETURN)
        self.assertTrue(intro.password.active)
        self.assertFalse(self.app.debug)
        intro.password.active = False
        self.app.debug = True
        self.key(pygame.K_RETURN)
        self.assertFalse(self.app.debug)
        self.assertEqual(self.app.scene, "intro")

    def test_debug_menu_recenters_focus_and_exposes_actions(self):
        intro = self.app.intro
        intro.select_category("system")
        intro.display = intro.target + 0.35
        self.app.debug = True
        intro.draw(self.screen, debug=True)
        self.assertEqual(intro._categories()[intro.category]["key"], "system")
        self.assertEqual(intro.display, float(intro.category))
        self.assertEqual(intro.target, float(intro.category))
        self.assertEqual(intro._wheel_offset(intro.category), 0.0)

        intro.select_category("debug_options")
        self.assertEqual(set(intro._buttons(self.screen)), {
            "layout", "debug_window", "battle"})
        intro.select_item("debug_window")
        with patch.object(self.app, "_open_debug_window") as open_window:
            self.key(pygame.K_RETURN)
            open_window.assert_called_once_with()
        intro.select_item("battle")
        self.key(pygame.K_RETURN)
        self.assertEqual(self.app.scene, "debug_options")
        self.assertEqual(self.app.debug_options.page, "battle")
        self.key(pygame.K_ESCAPE)
        self.assertEqual(self.app.scene, "intro")
        self.assertEqual(intro._categories()[intro.category]["key"],
                         "debug_options")

    def test_tarot_duel_menu_opens_local_settings(self):
        self.app.intro.select_category("multi")
        self.app.intro.select_item("duel")
        self.key(pygame.K_RETURN)
        self.assertEqual(self.app.scene, "mode_setup")
        import game.app as app_module
        app_module.ModeSetupScene.assert_called_once_with(
            "tarot_duel", self.app.mode_settings["tarot_duel"], debug=False)
        app_module.LobbyScene.assert_not_called()

    def test_race_app_ignores_stale_witch_difficulty(self):
        from modes.tarot_race.pygame.scene import TarotRaceScene
        for saved in ({"witch_bot": 4, "player_bot": 0},
                      {"bot": 3}, {"witch_bot": "obsolete", "bot": 1}):
            with self.subTest(config=saved):
                config = {"n": 8, "obs_time": 1.0, **saved}
                with patch("game.app.TarotRaceScene", wraps=TarotRaceScene) as factory:
                    self.app._show_tarot_race(config, seed=7)
                self.assertNotIn("witch_tier", factory.call_args.kwargs)
                scene = self.app.tarot_race
                self.assertEqual(scene.witch_tier, 1)
                self.assertEqual(scene.game.difficulty, 1)
                self.assertEqual(scene.bot_tier, saved.get("player_bot", saved.get("bot")))
                scene.restart()
                self.assertEqual(scene.game.difficulty, 1)

    def test_duel_deck_selection_reaches_both_rounds(self):
        for deck in (0, 1):
            config = dict(self.app.mode_settings["tarot_duel"], deck=deck)
            with patch("game.app.StandardScene") as standard, \
                    patch("game.app.WitchScene") as witch:
                self.app._start_local_tarot_duel(config)
                self.assertEqual(standard.call_args.kwargs["deck"], deck)
                self.app._begin_local_duel_round2()
                self.assertEqual(witch.call_args.kwargs["deck"], deck)
                self.app._restart_local_tarot_duel()
                self.assertEqual(standard.call_args.kwargs["deck"], deck)

    def test_local_tarot_duel_uses_fixed_roles_and_independent_settings(self):
        import game.app as app_module
        config = {"n": 8, "obs_time": 1.0, "reaction": 4.0,
                  "pairing": "full", "player_bot": 1, "witch_bot": 3,
                  "assist": True}
        with patch("game.app.StandardScene") as standard, \
                patch("game.app.WitchScene") as witch:
            self.app._start_local_tarot_duel(config)
            self.assertEqual(self.app.scene, "standard")
            standard.assert_called_once_with(
                8, obs_time=1.0, difficulty=3,
                seed=standard.call_args.kwargs["seed"], deck=0,
                mode="full", reaction=4.0, timed=True, record=False, assist=True,
                agent_player_match=False)
            self.assertIsNone(self.app.net)
            first = Mock(game=Mock(over=True, step_count=7), elapsed=10.0,
                         phase="over")
            self.app._advance_local_tarot_duel(first)
            self.assertEqual(self.app.scene, "tarot_duel_round_result")
            self.app._advance_local_tarot_duel(first)
            self.assertEqual(len(self.app.tarot_duel["results"]), 1)
            self.app._begin_local_duel_round2()
            witch.assert_called_once_with(
                8, reaction=4.0, obs_time=1.0, difficulty=1,
                seed=witch.call_args.kwargs["seed"], deck=0,
                mode="full", record=False, assist=True)
            self.assertEqual(self.app.tarot_duel["round"], 2)
            self.app._advance_local_tarot_duel(
                Mock(game=Mock(over=True, step_count=8), elapsed=9.0,
                     phase="over"))
            self.assertEqual(self.app.tarot_duel["winner"], 1)
            self.assertEqual(self.app.scene, "tarot_duel_result")
            self.app._advance_local_tarot_duel(
                Mock(game=Mock(over=True, step_count=1), elapsed=1.0))
            self.assertEqual(len(self.app.tarot_duel["results"]), 2)
            self.app._restart_local_tarot_duel()
            self.assertEqual(self.app.tarot_duel["round"], 1)
            self.assertEqual(self.app.tarot_duel["results"], [])

    def test_duel_observation_time_applies_only_when_configured(self):
        from modes.classic.pygame.scene_witch import (
            FIRST_HOLD, WitchScene)
        default_scene = WitchScene(2, game=Mock())
        default_scene._after_flip()
        self.assertEqual(default_scene.phase_timer, FIRST_HOLD)
        duel_scene = WitchScene(2, game=Mock(), obs_time=3.0, record=False)
        duel_scene._after_flip()
        self.assertEqual(duel_scene.phase_timer, 1.5)

    def test_duel_standard_reaction_timer_and_records_are_local_only(self):
        from modes.classic.pygame.scene_standard import StandardScene
        scene = StandardScene(2, obs_time=1.0, difficulty=1, seed=3,
                              deck=1, mode="single", reaction=1.0,
                              timed=True, record=False)
        scene.phase = "idle"
        scene.game.phase = "first"
        with patch.object(scene, "_auto_pick") as auto_pick:
            scene.update(1.1)
            auto_pick.assert_called_once_with()
        with patch("modes.classic.pygame.scene_standard.records.record",
                   side_effect=AssertionError("duel must not write records")):
            scene._record()

    def test_duel_settings_have_required_controls(self):
        from game.scene_mode_setup import ModeSetupScene
        setup = ModeSetupScene("tarot_duel")
        keys = [row["key"] for row in setup._rows(
            __import__("game.metrics", fromlist=["for_screen"]).for_screen(self.screen))]
        self.assertTrue({"n", "time", "pairing", "reaction",
                         "player_bot", "witch_bot"}.issubset(keys))

    def test_back_actions_retain_navigation(self):
        for category, item, attribute in (
                ("solo", "witch", "setup"),
                ("multi", "fate", "mode_setup"),
                ("online", "join", "lobby"),
                ("archive", "stats", "stats"),
                ("archive", "replays", "replays_scene"),
                ("tutorial", "fate", "tutorial"),
                ("system", "settings", "settings_scene")):
            with self.subTest(item=item):
                self.app.intro.select_category(category)
                self.app.intro.select_item(item)
                before = self.state()
                self.key(pygame.K_RETURN)
                getattr(self.app, attribute).handle_event.return_value = "back"
                self.events(pygame.event.Event(pygame.USEREVENT))
                self.assertEqual(self.app.scene, "intro")
                self.assertEqual(self.state(), before)

    def test_debug_returns_retain_both_focus_columns(self):
        for col in (0, 1):
            for route in (self.app._goto, self.app._debug_jump):
                self.app.intro.select_category("multi")
                self.app.intro.select_item("race")
                self.app.intro.col = col
                before = self.state()
                self.app._show_tutorial()
                route("intro")
                self.assertEqual(self.state(), before)

    def test_escape_opens_confirmation_and_escape_cancels(self):
        before = self.state()
        self.key(pygame.K_ESCAPE)
        self.assertTrue(self.app.running)
        self.assertTrue(self.app.quit_dialog.active)
        self.assertEqual(self.app.quit_dialog.title, "\u662f\u5426\u9000\u51fa\u6e38\u620f?")
        self.assertEqual(self.app.quit_dialog.confirm_text, "\u662f")
        self.assertEqual(self.app.quit_dialog.cancel_text, "\u5426")
        self.key(pygame.K_ESCAPE)
        self.assertTrue(self.app.running)
        self.assertFalse(self.app.quit_dialog.active)
        self.assertEqual(self.state(), before)

    def test_quit_item_and_mouse_buttons(self):
        self.app.intro.select_category("system")
        self.app.intro.select_item("quit")
        before = self.state()
        for button in ("cancel", "confirm"):
            self.key(pygame.K_RETURN)
            self.assertTrue(self.app.quit_dialog.active)
            rect = self.app.quit_dialog._buttons(self.screen)[button]
            self.events(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                          button=1, pos=rect.center))
            self.assertFalse(self.app.quit_dialog.active)
            self.assertEqual(self.app.running, button == "cancel")
            self.assertEqual(self.state(), before)

    def test_confirmation_is_modal_and_enter_quits(self):
        self.key(pygame.K_ESCAPE)
        before = self.state()
        self.key(pygame.K_DOWN)
        self.key(pygame.K_F2)
        self.assertEqual(self.state(), before)
        self.assertFalse(self.app.editor.active)
        with patch.object(self.app.intro, "update") as update:
            self.app._update(0.1)
            update.assert_not_called()
        self.key(pygame.K_RETURN)
        self.assertFalse(self.app.running)
        self.assertEqual(self.app.scene, "intro")

    def test_window_close_still_exits_without_confirmation(self):
        for active in (False, True):
            self.app.running = True
            self.app.quit_dialog.active = active
            self.events(pygame.event.Event(pygame.QUIT))
            self.assertFalse(self.app.running)

    def test_match_exit_confirmation_does_not_quit_application(self):
        self.app.scene = "fool_journey"
        self.app.fool_journey = Mock(annotator=None)
        self.key(pygame.K_ESCAPE)
        self.assertTrue(self.app.exit_dialog.active)
        self.assertFalse(self.app.quit_dialog.active)
        self.key(pygame.K_RETURN)
        self.assertTrue(self.app.running)
        self.assertEqual(self.app.scene, "intro")


if __name__ == "__main__":
    unittest.main()
