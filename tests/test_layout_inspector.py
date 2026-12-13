"""Layout picking, editing, persistence and scaled event regression tests."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pygame
from game import metrics, presentation
from game.app import App
from game.debug_editor import LayoutEditor


class LayoutInspectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((1440, 900))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        presentation.deactivate()
        metrics.reset_all()
        pygame.event.clear()
        self.editor = LayoutEditor()

    def tearDown(self):
        metrics.reset_all()
        metrics.end_regions()
        presentation.deactivate()

    def click(self, pos):
        self.editor.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                button=1, pos=pos), self.screen)

    def key(self, key, text=""):
        self.editor.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                key=key, unicode=text), self.screen)

    def register(self):
        metrics.begin_regions(self.screen)
        metrics.region(self.screen, (10, 10, 300, 300), "panel",
                       ("intro.title_y",), "Panel")
        metrics.region(self.screen, (20, 20, 100, 60), "button",
                       ("intro.btn_w", "intro.btn_h"), "Button")
        metrics.end_regions()

    def test_pick_smallest_and_edit_without_saving(self):
        self.register()
        self.assertTrue(self.editor.select_at((30, 30)))
        self.assertEqual(self.editor.selected["id"], "button")
        self.assertEqual(tuple(self.editor._keys()), ("intro.btn_w", "intro.btn_h"))
        panel = self.editor._panel(*self.screen.get_size())
        self.click(self.editor._value_rect(panel, 0).center)
        for digit in "420":
            self.key(ord(digit), digit)
        with patch.object(metrics, "save_layout") as save:
            self.key(pygame.K_RETURN)
            save.assert_not_called()
        self.assertEqual(metrics.LAYOUT["intro.btn_w"], 420)
        self.editor.draw(self.screen)

    def test_invalid_value_cancel_and_bounds(self):
        self.register()
        self.editor.select_at((30, 30))
        panel = self.editor._panel(*self.screen.get_size())
        self.click(self.editor._value_rect(panel, 0).center)
        self.key(pygame.K_MINUS, "-")
        self.key(pygame.K_RETURN)
        self.assertIsNotNone(self.editor.edit_key)
        self.key(pygame.K_ESCAPE)
        self.assertTrue(self.editor.active)
        self.assertIsNone(self.editor.edit_key)
        metrics.set_value("intro.btn_w", -100)
        self.assertEqual(metrics.LAYOUT["intro.btn_w"], 180)
        with self.assertRaises(ValueError):
            metrics.set_value("intro.btn_w", float("nan"))

    def test_pick_behind_panel_and_stale_regions(self):
        self.editor.active = True
        panel = self.editor._panel(*self.screen.get_size())
        metrics.begin_regions(self.screen)
        metrics.region(self.screen, panel, "covered", ("intro.title_y",))
        metrics.end_regions()
        self.click(self.editor._pick_rect(panel).center)
        self.assertTrue(self.editor.picking)
        self.click(panel.center)
        self.assertEqual(self.editor.selected["id"], "covered")
        metrics.begin_regions(self.screen)
        metrics.end_regions()
        self.editor.sync_selection()
        self.assertIsNone(self.editor.selected)
        self.assertFalse(self.editor.select_at(panel.center))

    def test_repeated_controls_are_all_pickable(self):
        metrics.begin_regions(self.screen)
        metrics.region(self.screen, (10, 10, 80, 30), "row", ("intro.sub_w",))
        metrics.region(self.screen, (10, 60, 80, 30), "row", ("intro.sub_w",))
        metrics.end_regions()
        self.assertEqual(len(metrics.layout_regions()), 2)
        self.assertTrue(self.editor.select_at((30, 70)))
        self.assertEqual(self.editor.selected["id"], "row#2")
        self.assertTrue(self.editor.select_at((30, 20)))
        self.assertEqual(self.editor.selected["id"], "row")

    def test_inactive_editor_does_not_repeat(self):
        self.editor._hold = ["intro.btn_w", 4, 0.0, 0.01]
        self.editor.update(1)
        self.assertEqual(metrics.LAYOUT["intro.btn_w"], metrics.DEFAULTS["intro.btn_w"])

    def test_shared_card_geometry_changes_live(self):
        from game import layout
        original = layout.card_rects(16, 1440, 900, 150)
        metrics.set_value("game.card_scale", 0.5)
        resized = layout.card_rects(16, 1440, 900, 150)
        self.assertEqual(len(original), len(resized))
        self.assertLess(resized[0].w, original[0].w)
        self.assertLess(resized[0].h, original[0].h)
        metrics.reset_all()
        self.assertEqual(layout.card_rects(16, 1440, 900, 150), original)
        for key in ("game.card_gap", "game.card_bottom", "game.card_margin"):
            metrics.set_value(key, metrics.param_bounds(key)[1])
        self.assertTrue(all(rect.w > 0 and rect.h > 0
                            for rect in layout.card_rects(16, 1440, 900, 150)))

    def test_save_new_defaults_to_temporary_source(self):
        source = Path(metrics.__file__).read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "metrics.py"
            path.write_text(source, encoding="utf-8")
            metrics.set_value("confirm.panel_w", 620)
            with patch.object(metrics, "__file__", str(path)):
                self.assertTrue(metrics.save_layout()[0])
            saved = path.read_text(encoding="utf-8")
            self.assertIn('"confirm.panel_w": 620,', saved)
            compile(saved, str(path), "exec")

    def test_explicit_pick_selects_without_activating_menu(self):
        app = App(screen=self.screen)
        app.debug = True
        app.intro.select_category("solo")
        app.intro.select_item("classic")
        app.editor.toggle()
        panel = app.editor._panel(*self.screen.get_size())
        app.editor.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                button=1, pos=app.editor._pick_rect(panel).center), self.screen)
        self.assertTrue(app.editor.picking)
        app._draw()
        rect = app.intro._buttons(self.screen)["classic"]
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                         button=1, pos=rect.center))
        app._process_events()
        self.assertEqual(app.scene, "intro")
        self.assertTrue(app.editor.active)
        self.assertIn("intro.sub_w", app.editor._keys())

    def test_debug_menu_and_quit_clicks_are_not_intercepted(self):
        app = App(screen=self.screen)
        app.debug = True
        app.intro.select_category("solo")
        app.intro.select_item("classic")
        app._draw()
        rect = app.intro._buttons(self.screen)["classic"]
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                         button=1, pos=rect.center))
        app._process_events()
        self.assertEqual(app.scene, "setup")
        self.assertFalse(app.editor.active)
        app._show_intro()
        app.quit_dialog.open()
        app._draw()
        rect = app.quit_dialog._buttons(self.screen)["confirm"]
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                         button=1, pos=rect.center))
        app._process_events()
        self.assertFalse(app.running)
        self.assertFalse(app.editor.active)

    def test_debug_gameplay_and_f2_toggle(self):
        from modes.classic.pygame.scene_standard import StandardScene
        app = App(screen=self.screen)
        app.standard = StandardScene(4)
        app.scene = "standard"
        app.debug = True
        app._draw()
        with patch.object(app.standard, "handle_event") as handler:
            pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                             button=1, pos=next(iter(app.standard.rects.values())).center))
            app._process_events()
            self.assertEqual(handler.call_count, 1)
            self.assertFalse(app.editor.active)
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F2))
            app._process_events()
            self.assertTrue(app.editor.active)
            self.assertFalse(app.editor.picking)
            pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                             button=1, pos=(20, 20)))
            app._process_events()
            self.assertIsNone(app.editor.selected)
            self.assertEqual(handler.call_count, 1)
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F2))
            app._process_events()
            self.assertFalse(app.editor.active)
            pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                             button=1, pos=next(iter(app.standard.rects.values())).center))
            app._process_events()
            self.assertEqual(handler.call_count, 2)

    def test_scaled_window_click_maps_to_component(self):
        app = App(screen=self.screen)
        app.debug = True
        app.presentation = presentation.Presentation(pygame.Surface((960, 540)))
        app.window = app.presentation.window
        app.screen = app.presentation.canvas
        presentation.activate(app.presentation)
        app.editor.toggle()
        app.editor.picking = True
        app._draw()
        region = next(item for item in metrics.layout_regions()
                      if item["id"] == "intro.category.tutorial")
        x, y = region["rect"].center
        scale = app.presentation.scale
        ox, oy = app.presentation.offset
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                         button=1, pos=(round(x * scale + ox), round(y * scale + oy))))
        app._process_events()
        self.assertTrue(app.editor.active)
        self.assertEqual(app.editor.selected["id"], "intro.category.tutorial")


if __name__ == "__main__":
    unittest.main()
