"""Player-list drawing, independent controls and visible inspector regions."""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pygame
from game import metrics, player_list_layout
from game.scene_net import RoomScene


P = "room.players."


class PlayerListLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.Surface((1440, 900))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        original = metrics.LAYOUT.copy()
        self.addCleanup(lambda: metrics.LAYOUT.update(original))
        self.addCleanup(metrics.end_regions)
        metrics.LAYOUT.update(player_list_layout.DEFAULTS)
        self.members = [
            {"mid": "me", "nick": "Alice", "host": True},
            {"mid": "other", "nick": "Bob", "status": "playing"},
        ]
        session = SimpleNamespace(my_mid="me", member_list=lambda: self.members,
                                  incoming_invites=[], party_invites=[],
                                  outgoing_invite=None, room_code=lambda: "ABC123")
        self.scene = RoomScene(session)

    def capture(self, full=False, screen=None):
        screen = screen or self.screen
        metrics.begin_regions(screen)
        if full:
            self.scene.draw(screen)
        else:
            self.scene._draw_players(screen, metrics.for_screen(screen))
        metrics.end_regions()
        regions = {r["id"]: r for r in metrics.layout_regions()
                   if r["id"].startswith(P)}
        self.assertTrue(regions)
        return regions

    def test_defaults_and_registration(self):
        self.assertEqual(self.scene._players_rect(self.screen),
                         pygame.Rect(1116, 230, 300, 610))
        for key, value in player_list_layout.DEFAULTS.items():
            self.assertIn(key, metrics.DEFAULTS)
            self.assertIn(key, metrics.PARAM_LABELS)
            low, high = metrics.param_bounds(key)
            self.assertLessEqual(low, value)
            self.assertGreaterEqual(high, value)
        self.assertTrue(set(player_list_layout.DEFAULTS).issubset(
            dict(metrics.editor_pages())["多人房间"]))
        regions = self.capture()
        self.assertEqual(regions[P + "title"]["rect"].topleft, (1130, 238))
        self.assertEqual(regions[P + "header.nick"]["rect"].topleft, (1192, 262))
        self.assertEqual(regions[P + "info.0.nick.0"]["rect"].topleft, (1192, 282))
        self.assertEqual(regions[P + "info.1.nick.0"]["rect"].y, 308)

    def test_components_have_independent_font_and_position_keys(self):
        regions = self.capture(full=True)
        for name in ("title", "header.nick", "info.0.nick.0"):
            region = regions[P + name]
            group = "info" if name.startswith("info") else name.split(".")[0]
            self.assertIn(P + group + "_font", region["keys"])
            self.assertFalse(any(k.startswith("chat.") for k in region["keys"]))
            for other in {"title", "header", "info"} - {group}:
                self.assertNotIn(P + other + "_font", region["keys"])
        before = regions
        metrics.LAYOUT[P + "title_x"] += 17
        metrics.LAYOUT[P + "title_y"] += 3
        after = self.capture()
        self.assertEqual(after[P + "title"]["rect"].x,
                         before[P + "title"]["rect"].x + 17)
        for name in ("header.nick", "info.0.nick.0"):
            self.assertEqual(after[P + name]["rect"], before[P + name]["rect"])
        metrics.LAYOUT[P + "header_x"] += 9
        metrics.LAYOUT[P + "info_y"] += 11
        after = self.capture()
        self.assertEqual(after[P + "header.nick"]["rect"].x,
                         before[P + "header.nick"]["rect"].x + 9)
        self.assertEqual(after[P + "info.0.nick.0"]["rect"].y,
                         before[P + "info.0.nick.0"]["rect"].y + 11)

    def test_chat_controls_do_not_move_player_list(self):
        before = self.capture()
        metrics.LAYOUT["chat.panel_y"] += 100
        metrics.LAYOUT["chat.panel_h"] = 100
        self.assertEqual(before, self.capture())

    def test_wrap_cjk_long_words_and_narrow_columns(self):
        font = metrics.for_screen(self.screen).font(15)
        for text in ("ABCDEFGHIJKLMNOPQRSTUVWXYZ" * 3,
                     "\u6635\u79f0\u4e2d\u6587" * 12, "a b c  d", ""):
            with self.subTest(text=text):
                lines = RoomScene._wrap_player_text(text, font, 40)
                self.assertEqual("".join(lines), text)
                self.assertTrue(all(font.size(line)[0] <= 40 for line in lines))
        self.assertEqual(RoomScene._wrap_player_text("abc", font, 0), [])
        self.assertEqual(RoomScene._wrap_player_text("abc", font, 1), list("abc"))

    def test_wrapped_rows_and_column_width_do_not_overlap(self):
        self.members[0]["nick"] = "\u4e2d\u6587\u6635\u79f0" * 9
        metrics.LAYOUT[P + "status_x"] = 140
        metrics.LAYOUT[P + "row_step"] = 0
        regions = self.capture()
        names = [r["rect"] for key, r in regions.items()
                 if key.startswith(P + "info.0.nick.")]
        self.assertGreater(len(names), 1)
        status_x = self.scene._players_rect(self.screen).x + 140
        for rect in names:
            self.assertLessEqual(rect.right, status_x - 6)
        next_row = regions[P + "info.1.nick.0"]["rect"]
        self.assertGreater(next_row.top, max(rect.bottom for rect in names))
        metrics.LAYOUT[P + "status_x"] = 214
        wider = self.capture()
        self.assertLess(len([key for key in wider if key.startswith(P + "info.0.nick.")]), len(names))

    def test_row_spacing_and_columns_update_live(self):
        before = self.capture()
        metrics.LAYOUT[P + "row_step"] += 20
        metrics.LAYOUT[P + "nick_x"] += 7
        after = self.capture()
        self.assertEqual(after[P + "info.1.nick.0"]["rect"].y,
                         before[P + "info.1.nick.0"]["rect"].y + 20)
        for name in ("header.nick", "info.0.nick.0"):
            self.assertEqual(after[P + name]["rect"].x,
                             before[P + name]["rect"].x + 7)

    def test_regions_match_blitted_visible_rects_and_restore_clip(self):
        for size in ((1440, 900), (1024, 720), (2304, 1440)):
            screen = pygame.Surface(size)
            clip = screen.get_rect().inflate(-10, -10)
            screen.set_clip(clip)
            metrics.LAYOUT[P + "height"] = 100
            self.members[0]["nick"] = "W" * 100
            calls = []
            original = metrics.region

            def record(surface, rect, identity, keys, label=None):
                calls.append((identity, pygame.Rect(rect).clip(surface.get_clip())))
                original(surface, rect, identity, keys, label)

            with patch("game.scene_net.metrics.region", side_effect=record):
                regions = self.capture(screen=screen)
            self.assertEqual(screen.get_clip(), clip)
            for identity, rect in calls:
                if identity in regions:
                    self.assertEqual(regions[identity]["rect"], rect)
                    self.assertTrue(clip.contains(rect))
                    self.assertTrue(self.scene._players_rect(screen).contains(rect))

    def test_crossed_columns_and_large_fonts_are_safe(self):
        metrics.LAYOUT[P + "nick_x"] = 250
        metrics.LAYOUT[P + "status_x"] = 100
        metrics.LAYOUT[P + "info_font"] = 72
        regions = self.capture()
        self.assertFalse(any(key.startswith(P + "info.0.nick.") for key in regions))


if __name__ == "__main__":
    unittest.main()
