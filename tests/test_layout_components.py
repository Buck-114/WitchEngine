"""Live component geometry and region capture, with no networking or writes."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pygame
from game import metrics


class LayoutComponentsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((1440, 900))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        original = metrics.LAYOUT.copy()
        self.addCleanup(lambda: metrics.LAYOUT.update(original))
        self.addCleanup(metrics.end_regions)

    def capture(self, scene):
        metrics.begin_regions(self.screen)
        scene.draw(self.screen)
        metrics.end_regions()
        regions = metrics.layout_regions()
        self.assertTrue(regions)
        self.assertEqual(len(regions), len({r['id'] for r in regions}))
        for region in regions:
            self.assertTrue(region['keys'])
            self.assertTrue(all(key in metrics.LAYOUT for key in region['keys']))
        return regions

    def test_confirmation_regions_and_live_hitboxes(self):
        from game.confirm_dialog import ConfirmDialog
        dialog = ConfirmDialog('Exit?', ['Unsaved game'])
        dialog.open()
        before = dialog._buttons(self.screen)['confirm']
        metrics.LAYOUT['confirm.button_w'] += 30
        after = dialog._buttons(self.screen)['confirm']
        self.assertEqual(after.w, before.w + 30)
        regions = self.capture(dialog)
        self.assertTrue(any(r['rect'] == after and 'confirm.button_w' in r['keys'] for r in regions))
        with patch('game.confirm_dialog.display_surface', return_value=self.screen):
            self.assertEqual(dialog.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=after.center)), 'confirm')

    def test_settings_and_setup_draws(self):
        from game.scene_settings import SettingsScene
        from game.scene_mode_setup import ModeSetupScene
        from modes.classic.pygame.scene_setup import SetupScene
        for scene in (SettingsScene(), ModeSetupScene('tarot_race'), ModeSetupScene('fate_battle'), SetupScene()):
            with self.subTest(scene=type(scene).__name__):
                first = self.capture(scene)
                second = self.capture(scene)
                self.assertEqual([r['id'] for r in first], [r['id'] for r in second])
                prefix = ('' if isinstance(scene, SettingsScene) else
                          f'setup.{scene.mode}.')
                self.assertTrue(any(prefix + 'settings.tri_hit' in r['keys']
                                    for r in first))

    def test_journey_live_bars_cards_and_physics_boundary(self):
        from modes.fool_journey.pygame.scene import FoolJourneyScene, CARD, CARD_IN
        scene = FoolJourneyScene()
        world = (CARD.copy(), CARD_IN.copy(), scene.player.x, scene.player.y)
        before = self.capture(scene)
        hp = next(r for r in before if 'journey.hp_h' in r['keys'])
        metrics.LAYOUT['journey.hp_y'] += 17
        metrics.LAYOUT['journey.spread_top'] += 12
        after = self.capture(scene)
        changed = next(r for r in after if r['id'] == hp['id'])
        self.assertEqual(changed['rect'].y, hp['rect'].y + 17)
        cards = [r for r in after if r['id'].startswith('journey.spread.')]
        self.assertEqual(len(cards), 6)
        self.assertEqual(world, (CARD, CARD_IN, scene.player.x, scene.player.y))

    def test_game_scenes_and_live_classic_grid(self):
        from modes.classic.pygame.scene_standard import StandardScene
        from modes.classic.pygame.scene_witch import WitchScene
        from modes.three_spread.pygame.scene import ThreeSpreadScene
        from modes.fate_battle.pygame.scene import FateBattleScene
        from modes.tarot_race.pygame.scene import TarotRaceScene
        for scene in (StandardScene(4), WitchScene(4), ThreeSpreadScene(), FateBattleScene(), TarotRaceScene()):
            with self.subTest(scene=type(scene).__name__):
                self.capture(scene)
        scene = StandardScene(4)
        self.capture(scene)
        old = scene.grid_top
        metrics.LAYOUT['game.grid_top'] += 30
        self.assertEqual(scene.grid_top, old + 30)
        self.capture(scene)

    def test_panel_margin_extremes_do_not_make_negative_surfaces(self):
        from modes.three_spread.pygame.scene import ThreeSpreadScene
        from modes.fate_battle.pygame.scene import FateBattleScene
        from modes.fate_battle.pygame.tab import draw_status_tab
        from modes.tarot_race.pygame.scene import TarotRaceScene
        scenes = (ThreeSpreadScene(), FateBattleScene(), TarotRaceScene())
        keys = ('race.result_margin_x', 'race.result_margin_y',
                'fate.result_margin_x',
                'fate.result_margin_y', 'fate_tab.margin_x',
                'spread.result_margin_x', 'spread.result_margin_y')
        for size in ((1440, 900), (480, 300)):
            surface = pygame.Surface(size)
            ui = metrics.for_screen(surface)
            for value in ('bound', 5000):
                for key in keys:
                    metrics.LAYOUT[key] = metrics.param_bounds(key)[1] if value == 'bound' else value
                for scene in scenes:
                    with self.subTest(scene=type(scene).__name__, size=size, value=value):
                        scene._draw_result(surface, ui, *size)
                        buttons = scene._result_buttons(*size)
                        self.assertTrue(all(rect.w > 0 and rect.h > 0 for rect in buttons.values()))
                draw_status_tab(surface, ui, *size, [], [], 0)

    def test_lobby_password_and_replay_list(self):
        from game.scene_net import LobbyScene
        from game.password_dialog import PasswordDialog
        from game.scene_replay import ReplayListScene
        self.capture(LobbyScene())
        lobby = LobbyScene()
        lobby.dialog = True
        self.capture(lobby)
        dialog = PasswordDialog(lambda value: True)
        dialog.open()
        self.capture(dialog)
        with patch('game.scene_replay.load_replays', return_value=[]):
            self.capture(ReplayListScene())


if __name__ == '__main__':
    unittest.main()
