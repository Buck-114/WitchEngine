"""Floating editor containment in surface and scaled window coordinates."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame
from game import presentation
from game.debug_editor import LayoutEditor


class EditorPositioningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((320, 240))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def tearDown(self):
        presentation.deactivate()

    def test_panel_is_contained_for_default_and_dragged_positions(self):
        editor = LayoutEditor()
        for size in ((1440, 900), (960, 540), (640, 480), (320, 240), (240, 180)):
            for pos in (None, (-200, -100), (10000, 10000), (400, 450)):
                with self.subTest(size=size, pos=pos):
                    editor.pos = pos
                    self.assertTrue(pygame.Rect((0, 0), size).contains(editor._panel(*size)))

    def test_resize_recovers_panel_and_footer(self):
        editor = LayoutEditor()
        editor.pos = (1200, 780)
        for size in ((1920, 1080), (640, 480), (320, 240), (1440, 900)):
            with self.subTest(size=size):
                panel = editor._panel(*size)
                bounds = pygame.Rect((0, 0), size)
                self.assertTrue(bounds.contains(panel))
                for button in editor._bottom_rects(panel):
                    self.assertTrue(bounds.contains(button))

    def test_scaled_drag_and_footer_click_use_canvas_coordinates(self):
        for size in ((960, 540), (800, 1000), (1920, 1080), (2560, 1440)):
            with self.subTest(size=size):
                presenter = presentation.Presentation(pygame.Surface(size))
                presentation.activate(presenter)
                editor = LayoutEditor()
                editor.active = True
                canvas = presenter.canvas
                panel = editor._panel(*canvas.get_size())

                def event(kind, pos, **attributes):
                    window_pos = tuple(round(value * presenter.scale + offset)
                                       for value, offset in zip(pos, presenter.offset))
                    return presenter.transform_event(pygame.event.Event(
                        kind, pos=window_pos, **attributes))

                editor.handle_event(event(pygame.MOUSEBUTTONDOWN,
                                          (panel.x + 20, panel.y + 16), button=1), canvas)
                self.assertTrue(editor.dragging)
                editor.handle_event(event(pygame.MOUSEMOTION, (1430, 890),
                                          rel=(0, 0), buttons=(1, 0, 0)), canvas)
                editor.handle_event(event(pygame.MOUSEBUTTONUP, (1430, 890), button=1), canvas)
                panel = editor._panel(*canvas.get_size())
                self.assertTrue(canvas.get_rect().contains(panel))
                self.assertEqual(panel.bottomright, canvas.get_rect().bottomright)
                projected = pygame.Rect(
                    round(panel.x * presenter.scale + presenter.offset[0]),
                    round(panel.y * presenter.scale + presenter.offset[1]),
                    round(panel.w * presenter.scale), round(panel.h * presenter.scale))
                self.assertTrue(presenter.window.get_rect().contains(projected))
                with patch.object(editor, "_save") as save:
                    editor.handle_event(event(pygame.MOUSEBUTTONDOWN,
                                              editor._bottom_rects(panel)[1].center,
                                              button=1), canvas)
                    save.assert_called_once_with()
                editor.draw(canvas)
                presenter.present()


if __name__ == "__main__":
    unittest.main()
