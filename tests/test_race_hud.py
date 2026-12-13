"""Race lunar HUD integration and scaling regressions."""
import os
import sys
import unittest
from pathlib import Path
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pygame
from game import fonts, metrics, presentation
from modes.tarot_race.pygame.scene import TarotRaceScene


class RaceHudTests(unittest.TestCase):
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

    def header(self, scene, size=(1440, 900)):
        surface = pygame.Surface(size)
        scene._draw_header(surface, metrics.Ui(*size), *size)
        return surface

    def test_scores_change_pixels_without_mutating_game(self):
        scene = TarotRaceScene(n=12, seed=5)
        scene.phase = 'idle'
        frames = []
        for score in range(6):
            scene.game.scores = [score, 3]
            before = list(scene.game.scores)
            frame = self.header(scene)
            frames.append(pygame.image.tobytes(frame, 'RGB'))
            self.assertEqual(scene.game.scores, before)
        self.assertEqual(len(set(frames)), 6)

    def test_draw_all_phases_at_multiple_sizes(self):
        scene = TarotRaceScene(n=22, seed=2)
        scene.player_names = ['很长的玩家名称' * 12, 'Another Very Long Player Name' * 8]
        scene.game.scores = [2, 3]
        scene.game.claimed = [[1, 2], [3, 4, 5]]
        for size in ((1440, 900), (960, 600), (1920, 1080)):
            surface = pygame.Surface(size)
            for phase in ('fate', 'idle', 'waiting_j', 'observing', 'vanish', 'appear'):
                scene.phase = phase
                scene.draw(surface)
                self.assertEqual(surface.get_clip(), surface.get_rect())
                self.assertGreaterEqual(min(rect.top for rect in scene.rects.values()), metrics.Ui(*size).px(146))
            rects = scene._board_rects(*size)
            self.assertGreaterEqual(min(rect.top for rect in rects.values()), metrics.Ui(*size).px(146))

    def test_moons_fill_monotonically_and_tracks_mirror(self):
        from modes.tarot_race.pygame.hud import moon_surface, _track, LIGHT, filled_score
        counts = []
        for stage in range(4):
            image = moon_surface(stage)
            counts.append(sum(image.get_at((x, y))[:3] == LIGHT
                              for x in range(65) for y in range(73)))
        self.assertTrue(all(a < b for a, b in zip(counts, counts[1:])))
        for score in range(5):
            mirrored = pygame.transform.flip(_track(score, False), True, False)
            self.assertEqual(pygame.image.tobytes(mirrored, 'RGBA'),
                             pygame.image.tobytes(_track(score, True), 'RGBA'))
        self.assertEqual([filled_score(s) for s in (-1, 0, 2, 4, 5)], [0, 0, 2, 4, 4])

    def test_topbar_is_wired_and_local_seat_is_mirrored(self):
        from unittest.mock import patch
        from modes.tarot_race.pygame.hud import draw_lunar_header
        scene = TarotRaceScene(n=8, seed=2)
        scene.phase = 'idle'
        scene.my_seat = 1
        scene.game.scores = [3, 2]
        scene.player_names = ['remote', 'local']
        with patch('modes.tarot_race.pygame.scene.draw_lunar_header', wraps=draw_lunar_header) as draw:
            scene.draw(pygame.Surface((1440, 900)))
        draw.assert_called_once()
        self.assertEqual(draw.call_args.kwargs['local_seat'], 1)
        self.assertEqual(draw.call_args.kwargs['scores'], [3, 2])

    def test_header_background_preserves_underlying_pixels(self):
        from modes.tarot_race.pygame.hud import moon_surface, _track
        self.assertEqual(moon_surface(0).get_at((0, 0)).a, 0)
        self.assertEqual(_track(2, False).get_at((0, 0)).a, 0)
        self.assertEqual(moon_surface(0).get_at((32, 37)).a, 255)
        scene = TarotRaceScene(n=8, seed=2)
        for size in ((1440, 900), (960, 600), (1920, 1080)):
            surface = pygame.Surface(size)
            surface.fill((51, 26, 73))
            scene._draw_header(surface, metrics.Ui(*size), *size)
            for x, y in ((0, 0), (size[0] // 2, 0), (5, 35)):
                self.assertEqual(surface.get_at((x, y))[:3], (51, 26, 73))

    def test_header_fits_inside_table_frame_and_above_cards(self):
        from modes.tarot_race.pygame.hud import header_rect
        scene = TarotRaceScene(n=22, seed=2)
        scene.player_names = ['Long Player Name ' * 20, '很长的玩家名称' * 20]
        for size in ((1440, 900), (960, 600), (1920, 1080)):
            ui = metrics.Ui(*size)
            surface = pygame.Surface(size, pygame.SRCALPHA)
            rect = scene._draw_header(surface, ui, *size)
            self.assertEqual(rect, header_rect(*size))
            self.assertEqual(rect.left, round(size[0] * 0.05))
            self.assertEqual(rect.right, size[0] - rect.left)
            self.assertTrue(rect.contains(surface.get_bounding_rect()))
            self.assertGreater(min(r.top for r in scene._board_rects(*size).values()), rect.bottom)

    def test_moon_disks_keep_equal_width_and_height_after_reflow(self):
        from unittest.mock import patch
        from modes.tarot_race.pygame import hud
        disk = pygame.Surface((65, 73), pygame.SRCALPHA)
        pygame.draw.circle(disk, (255, 255, 255), (32, 37), 15)
        scene = TarotRaceScene(n=12, seed=5)
        try:
            with patch.object(hud, 'moon_surface', return_value=disk):
                hud._track.cache_clear()
                for size in ((1440, 900), (960, 600), (1920, 1080)):
                    frame = self.header(scene, size)
                    mask = pygame.mask.from_threshold(frame, (255, 255, 255, 255), (8, 8, 8, 255))
                    disks = mask.get_bounding_rects()
                    self.assertEqual(len(disks), 8)
                    for rect in disks:
                        self.assertLessEqual(abs(rect.width - rect.height), 1)
        finally:
            hud._track.cache_clear()

    def test_restart_resets_score_and_intro(self):
        scene = TarotRaceScene(n=8, seed=2)
        scene.game.scores = [4, 3]
        scene.restart()
        self.assertEqual(scene.game.scores, [0, 0])
        self.assertEqual(scene.phase, 'fate')
        self.header(scene)


if __name__ == '__main__':
    unittest.main()
