"""Witch HUD shares classic anchors without changing the board or rules."""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pygame
from game import metrics, presentation
from modes.classic.pygame.scene_witch import WitchScene
from modes.classic.pygame.scene_standard import StandardScene


class WitchHudTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        presentation.deactivate()
        cls.screen = pygame.display.set_mode((1440, 900))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.addCleanup(metrics.LAYOUT.update, dict(metrics.LAYOUT))
        self.addCleanup(metrics.end_regions)

    def regions(self, scene):
        metrics.begin_regions(self.screen)
        scene._draw_topbar(self.screen, self.screen.get_width())
        return metrics.layout_regions()

    def test_classic_corner_geometry_matches(self):
        standard = StandardScene(4, difficulty=2)
        witch = WitchScene(4, difficulty=2)
        for size in ((1440, 900), (960, 600)):
            self.screen = pygame.Surface(size)
            for changes in ({}, {"hint.x": 36, "hint.y": 24,
                                 "game.info_pad": 40, "game.info_y": 20,
                                 "game.info_dy": 36}):
                with self.subTest(size=size, changes=changes):
                    metrics.LAYOUT.update(changes)
                    normal = self.regions(standard)
                    actual = self.regions(witch)
                    normal_hint = next(r for r in normal if 'hint.x' in r['keys'])
                    witch_hint = next(r for r in actual if 'hint.x' in r['keys'])
                    self.assertEqual(normal_hint['rect'], witch_hint['rect'])
                    normal_info = [r for r in normal if 'game.info_pad' in r['keys']]
                    witch_info = [r for r in actual if 'game.info_pad' in r['keys']]
                    self.assertEqual([r['rect'] for r in normal_info],
                                     [r['rect'] for r in witch_info])
                    self.assertTrue(all(r['rect'].bottom < size[1] // 2 for r in actual))

    def test_all_modes_and_phases_keep_corner_hud(self):
        session = SimpleNamespace(round=2, results={1: {'turns': 7, 'time': 12.5}},
                                  peer_name=lambda: 'Peer', my_name=lambda: 'Me')
        for mode in ('single', 'full'):
            for net, online in ((False, False), (False, True), (True, False)):
                scene = WitchScene(4, mode=mode, net=net, online=online, session=session)
                for phase in ('think', 'witch', 'flip', 'show', 'vanish', 'hold', 'appear', 'over'):
                    with self.subTest(mode=mode, net=net, online=online, phase=phase):
                        scene.phase = phase
                        regions = self.regions(scene)
                        self.assertEqual(sum('hint.x' in r['keys'] for r in regions), 1)
                        info = [r for r in regions if 'game.info_pad' in r['keys']]
                        self.assertEqual(len(info), 5 if net else 3)
                        self.assertTrue(all('classic.topbar.' in r['keys'][0] for r in info))
                        bars = [r for r in regions if 'witch.bar_w' in r['keys']]
                        self.assertEqual(bool(bars), phase == 'witch')

    def test_full_progress_uses_controller_not_animation_removal(self):
        scene = WitchScene(4, mode='full')
        scene.game.par[1:3] = [-1, -1]
        self.assertEqual(scene.removed, set())
        labels = []
        original = metrics.Ui.font

        def font(ui, size, bold=False):
            real = original(ui, size, bold=bold)
            def render(label, *args):
                labels.append(label)
                return real.render(label, *args)
            return SimpleNamespace(render=render)

        with patch.object(metrics.Ui, 'font', font):
            self.regions(scene)
        self.assertIn('\u6b65\u6570: 0 \u00b7 \u5df2\u6d88\u9664: 1/4', labels)
        self.assertFalse(any('\u53cd\u5e94\u65f6\u95f4' in label for label in labels))

    def test_draw_keeps_hud_during_settlement(self):
        scene = WitchScene(4)
        scene.phase = 'over'
        with patch.object(scene, '_draw_topbar') as hud, patch.object(scene, '_draw_overlay') as overlay:
            scene.draw(self.screen)
        hud.assert_called_once_with(self.screen, self.screen.get_width())
        overlay.assert_called_once()


if __name__ == '__main__':
    unittest.main()
