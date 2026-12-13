"""Structured broadcast ordering and scene integration regressions."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pygame
from game import metrics
from modes.fate_battle.judge.game import FateBattleGame
from modes.fate_battle.pygame.scene import FateBattleScene
from modes.fate_battle.pygame.broadcast import draw_broadcast, _panel_rect


class BroadcastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1440, 900))

    def game(self):
        g = FateBattleGame(n=22, players=4, seed=4, human=True)
        for p in g.players:
            p.human = True
        return g

    def test_initial_and_refill_order(self):
        g = self.game()
        self.assertEqual([e.get('kind') for e in g.events[:2]], ['round_start', 'turn'])
        seq = g.event_seq
        g.queue.clear()
        with patch.object(g.judge, 'submit'):
            g._advance_queue()
        events = [e for e in g.events if e['seq'] >= seq]
        self.assertEqual([e.get('kind') for e in events], ['round_end', 'round_start', 'turn'])
        self.assertEqual([e['round'] for e in events], [1, 2, 2])

    def test_upright_snapshot_and_extra_turn(self):
        g = self.game()
        p = g.current_player()
        p.hp = 16
        g.phase = 'placing'
        g.pending_placement = {'player': p.index, 'value': 3}
        with patch('modes.fate_battle.judge.game.apply_trait', return_value=''):
            g.choose_slot(0)
        e = next(e for e in g.events if e.get('kind') == 'upright')
        self.assertEqual((e['value'], e['slot'], e['hp_before'], e['hp_after']), (3, 0, 16, 18))
        self.assertEqual(g.queue[0], p.index)
        self.assertTrue(any(e.get('hidden') for e in g.events))
        seq = g.event_seq
        with patch.object(g.judge, 'submit'):
            g._advance_queue()
        self.assertEqual(g.current, p.index)
        self.assertEqual([e.get('kind') for e in g.events if e['seq'] >= seq], [])

    def test_judgment_keeps_cards_and_eliminated_targets(self):
        g = self.game()
        p = g.current_player()
        p.slots = [{'value': v, 'upright': True} for v in (3, 10, 18)]
        for other in g.players:
            if other is not p:
                other.hp = 1
        g._judgment(p)
        e = next(e for e in g.events if e.get('kind') == 'judgment')
        self.assertEqual([s['value'] for s in e['slots']], [3, 10, 18])
        self.assertEqual(len(e['targets']), 3)
        self.assertEqual(e['damage'], 5)
        self.assertEqual(p.slots, [None, None, None])
        self.assertTrue(g.over)

    def test_scene_blocks_inputs_and_ai_during_broadcast(self):
        s = FateBattleScene(n=22, players=4, seed=4)
        self.assertEqual(s.broadcast['kind'], 'round_start')
        with patch.object(s, '_use_skill') as use, patch.object(s.game, 'auto_pick') as pick:
            s.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_1))
            s.update(.1)
            use.assert_not_called()
            pick.assert_not_called()
        s.hud.update(s.game, 10)
        s._poll_events(10)
        self.assertIsNone(s.broadcast)
        s._poll_events(.99)
        self.assertIsNone(s.broadcast)
        s._poll_events(.01)
        self.assertEqual(s.broadcast['kind'], 'turn')
        s.restart()
        self.assertEqual(s.broadcast['kind'], 'round_start')
        self.assertEqual(s.broadcast['round'], 1)

    def test_winning_judgment_before_results(self):
        s = FateBattleScene(n=22, players=4, seed=4)
        s.toasts.clear()
        s.toast_timer = 0
        s.broadcast = None
        g = s.game
        g.current = 0
        p = g.current_player()
        p.slots = [{'value': 3, 'upright': True}, {'value': 10, 'upright': True}, None]
        for other in g.players:
            if other is not p:
                other.hp = 1
        positions = [i for i in range(1, g.size + 1) if g.card_values()[i] == 18]
        g.pick(positions[0])
        g.pick(positions[1])
        s.first_pos, s.second_pos = positions
        s._finish_turn()
        self.assertTrue(s.matched)
        self.assertEqual(s.phase, 'placing')
        with patch('modes.fate_battle.judge.game.apply_trait', return_value=''):
            s._choose_slot(2)
        s.update(0)
        self.assertNotEqual(s.phase, 'over')
        self.assertEqual(s.broadcast['kind'], 'upright')
        s.update(10)
        self.assertEqual(s.broadcast['kind'], 'judgment')
        self.assertNotEqual(s.phase, 'over')
        self.assertFalse(g.over)
        self.assertTrue(g.action_pending)
        self.assertFalse(set(positions).intersection(s.removed))
        s._poll_events(10)
        self.assertEqual(s.phase, 'vanish')
        self.assertFalse(g.over)
        s.update(.001)
        self.assertFalse(g.over)
        s.update(10)
        self.assertTrue(set(positions).issubset(s.removed))
        self.assertFalse(g.action_pending)
        self.assertTrue(g.over)
        s.update(0)
        self.assertEqual(s.phase, 'over')

    def test_remote_batch_waits_for_new_broadcast(self):
        s = FateBattleScene(n=22, players=4, seed=4)
        s.toasts.clear()
        s.toast_timer = 0
        s._event_seq = s.game.event_seq
        s.seats = [{'mid': 'remote'}]
        s.my_seat = -1
        s.game.current_player().human = True
        action = {'kind': 'skill', 'seat': s.game.current, 'skill': 'push'}
        s.remote_actions.extend([action, dict(action)])
        with patch.object(s, '_apply_remote_skill', side_effect=lambda _: s.game._log('skill', kind='skill')) as apply:
            s._apply_remote_actions()
            self.assertEqual(apply.call_count, 1)
        self.assertEqual(len(s.remote_actions), 1)

    def scene_without_broadcasts(self):
        scene = FateBattleScene(n=22, players=4, seed=4)
        for player in scene.game.players:
            player.human = True
        scene.game.current = 0
        scene.toasts.clear()
        scene.toast_timer = 0
        scene.toast = ''
        scene.broadcast = None
        scene._event_seq = scene.game.event_seq
        scene.hud.update(scene.game, 10)
        return scene

    def pick_scene_values(self, scene, first_value, second_value):
        game = scene.game
        values = game.card_values()
        first = next(i for i in range(1, game.size + 1)
                     if game.is_playable(i) and values[i] == first_value)
        second = next(i for i in range(1, game.size + 1)
                      if i != first and game.is_playable(i)
                      and values[i] == second_value)
        self.assertEqual(game.pick(first), first_value)
        self.assertEqual(game.pick(second), second_value)
        scene.first_pos, scene.second_pos = first, second
        scene._finish_turn()
        return first, second

    def test_turn_waits_for_hud_settling_and_full_second(self):
        s = self.scene_without_broadcasts()
        s.game._log('next turn', kind='turn', name='Next', round=1)
        node = s.hud.nodes[0]
        node['y'] = 0
        node['born'] = True
        s._poll_events(10)
        self.assertIsNone(s.broadcast)
        self.assertEqual(s._turn_ready_time, 0)
        node['y'], node['born'] = 1, False
        s._poll_events(.6)
        self.assertIsNone(s.broadcast)
        node['y'] = .5
        s._poll_events(.5)
        self.assertEqual(s._turn_ready_time, 0)
        node['y'] = 1
        s._poll_events(.99)
        self.assertIsNone(s.broadcast)
        s._poll_events(.01)
        self.assertEqual(s.broadcast['kind'], 'turn')
        self.assertAlmostEqual(s.toast_timer, .8)

    def test_turn_end_gap_precedes_next_turn_settle_wait(self):
        s = self.scene_without_broadcasts()
        s.game._log('end', kind='turn_end', name='Previous', round=1)
        s.game._log('start', kind='turn', name='Next', round=1)
        s._poll_events(0)
        self.assertEqual(s.broadcast['kind'], 'turn_end')
        self.assertEqual(s.toast_timer, .8)
        s._poll_events(.8)
        self.assertIsNone(s.broadcast)
        self.assertEqual(s.toast_timer, .6)
        s._poll_events(.59)
        self.assertIsNone(s.broadcast)
        self.assertGreater(s.toast_timer, 0)
        s._poll_events(.02)
        self.assertIsNone(s.broadcast)
        self.assertEqual(s._turn_ready_time, 0)
        s._poll_events(.99)
        self.assertIsNone(s.broadcast)
        s._poll_events(.01)
        self.assertEqual(s.broadcast['kind'], 'turn')

    def test_refill_broadcasts_have_ordered_blank_gaps(self):
        s = self.scene_without_broadcasts()
        for kind in ('turn_end', 'round_end', 'round_start', 'turn'):
            s.game._log(kind, kind=kind, name='Player', round=2)
        s._poll_events(0)
        self.assertEqual(s.broadcast['kind'], 'turn_end')
        s._poll_events(.8)
        self.assertIsNone(s.broadcast)
        self.assertEqual(s.toast_timer, .6)
        s._poll_events(.6)
        self.assertEqual(s.broadcast['kind'], 'round_end')
        self.assertEqual(s.toast_timer, 1.2)
        s._poll_events(1.2)
        self.assertIsNone(s.broadcast)
        self.assertEqual(s.toast_timer, .6)
        s._poll_events(.6)
        self.assertEqual(s.broadcast['kind'], 'round_start')
        self.assertEqual(s.toast_timer, 1.2)
        s._poll_events(1.2)
        self.assertIsNone(s.broadcast)
        s._poll_events(.99)
        self.assertIsNone(s.broadcast)
        s._poll_events(.01)
        self.assertEqual(s.broadcast['kind'], 'turn')

    def test_skill_toast_blocks_input_only_until_duration_expires(self):
        s = self.scene_without_broadcasts()
        s.game._log('heal', kind='skill', skill='heal')
        s._poll_events(0)
        key = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_1)
        with patch.object(s, '_use_skill') as use:
            s.handle_event(key)
            s._poll_events(1.99)
            s.handle_event(key)
            use.assert_not_called()
            s._poll_events(.02)
            s.handle_event(key)
            use.assert_called_once_with('push')
        self.assertEqual(s.toast, '')
        self.assertIsNone(s.broadcast)

    def test_only_explicit_skill_logs_become_generic_toasts(self):
        s = self.scene_without_broadcasts()
        s.game._log('ordinary damage and elimination')
        s.game._log('skill in text is not an event kind')
        s.game._log('hidden skill', kind='skill', hidden=True)
        s.game._log('successful skill', kind='skill', skill='heal')
        s._poll_events(0)
        self.assertEqual(s.toast, 'successful skill')
        self.assertIsNone(s.broadcast)
        self.assertEqual(s.toasts, [])
        self.assertEqual(s.toast_timer, 2)
        self.assertTrue(any(e['text'] == 'ordinary damage and elimination'
                            for e in s.game.events))
        s._poll_events(2)
        self.assertEqual(s.toast, '')

    def test_mismatch_completes_after_reappearance(self):
        s = self.scene_without_broadcasts()
        s.game.queue.clear()
        s.game.queue.extend([1, 2, 3])
        previous = s.game.current
        self.pick_scene_values(s, 2, 4)
        self.assertTrue(s.game.action_pending)
        self.assertEqual(s.phase, 'vanish')
        seq = s.game.event_seq
        s.update(10)
        self.assertEqual(s.phase, 'hold')
        self.assertEqual(s.game.current, previous)
        self.assertTrue(s.game.action_pending)
        s.update(10)
        self.assertEqual(s.phase, 'appear')
        self.assertEqual(s.game.current, previous)
        self.assertTrue(s.game.action_pending)
        s.update(10)
        self.assertEqual(s.phase, 'idle')
        self.assertEqual(s.game.current, 1)
        self.assertFalse(s.game.action_pending)
        self.assertEqual([e.get('kind') for e in s.game.events
                          if e['seq'] >= seq], ['turn_end', 'turn'])
        self.assertEqual(s.broadcast['kind'], 'turn_end')

    def test_same_player_match_has_no_turn_broadcast(self):
        s = self.scene_without_broadcasts()
        positions = self.pick_scene_values(s, 2, 2)
        s._choose_slot(0)
        s._poll_events(0)
        self.assertEqual(s.broadcast['kind'], 'upright')
        s._poll_events(10)
        s._choose_target(1)
        seq = s.game.event_seq
        s.update(10)
        self.assertEqual(s.game.current, 0)
        self.assertEqual(s.phase, 'idle')
        self.assertFalse(s.game.action_pending)
        self.assertTrue(set(positions).issubset(s.removed))
        self.assertEqual([e.get('kind') for e in s.game.events
                          if e['seq'] >= seq], [])
        self.assertIsNone(s.broadcast)
        self.assertEqual(s.toasts, [])

    def test_current_player_quit_at_idle_advances_without_stalling(self):
        s = self.scene_without_broadcasts()
        s.seats = [{'mid': str(i)} for i in range(4)]
        s.game.queue.clear()
        s.game.queue.extend([1, 2, 3])
        s._handle_party_quit(0)
        self.assertFalse(s.game.players[0].alive)
        self.assertEqual(s.game.current, 1)
        self.assertFalse(s.game.action_pending)
        self.assertEqual(s.phase, 'idle')
        self.assertEqual(s.game.phase, 'first')
        self.assertIsNone(s.first_pos)
        self.assertIsNone(s.second_pos)

    def test_current_player_quit_during_teleport_waits_for_completion(self):
        s = self.scene_without_broadcasts()
        s.seats = [{'mid': str(i)} for i in range(4)]
        s.game.queue.clear()
        s.game.queue.extend([1, 2, 3])
        self.pick_scene_values(s, 2, 4)
        s._handle_party_quit(0)
        self.assertEqual(s.game.current, 0)
        self.assertTrue(s.game.action_pending)
        s.update(10)
        self.assertEqual(s.phase, 'hold')
        s.update(10)
        self.assertEqual(s.phase, 'appear')
        s.update(10)
        self.assertEqual(s.game.current, 1)
        self.assertFalse(s.game.action_pending)

    def test_other_player_quit_during_teleport_defers_victory(self):
        s = self.scene_without_broadcasts()
        s.seats = [{'mid': str(i)} for i in range(4)]
        s.game.players[2].hp = s.game.players[3].hp = 0
        self.pick_scene_values(s, 2, 4)
        s._handle_party_quit(1)
        self.assertFalse(s.game.over)
        self.assertTrue(s.game.action_pending)
        s.update(10)
        self.assertEqual(s.phase, 'hold')
        self.assertFalse(s.game.over)
        s.update(10)
        self.assertEqual(s.phase, 'appear')
        self.assertFalse(s.game.over)
        s.update(10)
        self.assertTrue(s.game.over)
        self.assertEqual(s.game.winner, 0)

    def test_all_panels_draw_and_remain_centered(self):
        events = [{'kind': 'round_start', 'round': 3}, {'kind': 'round_end', 'round': 3},
                  {'kind': 'turn', 'name': 'LongName' * 30},
                  {'kind': 'upright', 'name': 'Player', 'slot': 0, 'value': 3,
                   'hp_before': 16, 'hp_after': 18, 'trait': 'Trait' * 30},
                  {'kind': 'judgment', 'name': 'Player', 'damage': 5, 'upright': 3,
                   'slots': [{'value': v, 'upright': True} for v in (3, 10, 18)]}]
        for size in ((1440, 900), (960, 600), (960, 540)):
            ui = metrics.Ui(*size)
            surface = pygame.Surface(size)
            anchor = surface.get_rect().center
            rects = {1: pygame.Rect(anchor[0]-100, anchor[1]-100, 200, 200)}
            for event in events:
                surface.fill((0, 0, 0))
                draw_broadcast(surface, rects, event)
                self.assertNotEqual(pygame.image.tobytes(surface, 'RGB'), bytes(size[0]*size[1]*3))
            for w, h in ((720, 204), (720, 96), (1080, 400)):
                rect = _panel_rect(surface, anchor, w, h, ui)
                self.assertEqual(rect.center, anchor)
                self.assertTrue(surface.get_rect().contains(rect))


if __name__ == '__main__':
    unittest.main()
