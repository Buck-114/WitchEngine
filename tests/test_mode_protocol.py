"""Shared command boundary, public observations and animation routing."""
import json
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modes.protocol import Command
from modes.registry import create_session
from modes.presentation import ModePresenter


class ProtocolTests(unittest.TestCase):
    def test_json_command_roundtrip(self):
        command = Command('pick', {'position': 1})
        self.assertEqual(Command.from_dict(json.loads(json.dumps(command.to_dict()))), command)
        for invalid in (None, {}, {'kind': 3}, {'kind': 'pick', 'payload': []}):
            with self.assertRaises(ValueError):
                Command.from_dict(invalid)

    def test_reject_private_commands(self):
        session = create_session('classic', n=4, seed=1)
        before = session.snapshot(debug=True)
        with self.assertRaises(ValueError):
            session.dispatch(Command('_create_witch'))
        self.assertEqual(before, session.snapshot(debug=True))

    def test_public_view_and_detached_results(self):
        session = create_session('tarot_race', n=8, seed=1)
        self.assertNotIn('board', session.snapshot())
        self.assertIn('board', session.snapshot(debug=True))
        public = session.snapshot()
        public['scores'][0] = 100
        self.assertEqual(session.game.scores, [0, 0])
        json.dumps(session.snapshot())

    def test_classic_result_equivalence(self):
        session = create_session('classic', n=4, seed=3, mode='full')
        other = create_session('classic', n=4, seed=3, mode='full').game
        for kind, payload in [('pick', {'position': 1}), ('pick', {'position': 2}), ('settle', {})]:
            result = session.dispatch(Command(kind, payload))
            self.assertEqual(result.value, getattr(other, kind)(**payload))
            self.assertEqual(session.game.card_values(), other.card_values())
            json.dumps(result.to_dict())
        self.assertIn('pair_resolved', [event.kind for event in result.events])

    def test_events_drive_flip_and_removal(self):
        game = create_session('classic', n=4, seed=3, difficulty=0, mode='full').game
        presenter = ModePresenter(game)
        values = game.card_values()
        first = 1
        second = next(i for i in range(2, game.size + 1) if values[i] == values[first])
        presenter.call('pick', position=first)
        self.assertEqual(presenter.cue('flip').payload['position'], first)
        presenter.call('pick', position=second)
        self.assertTrue(presenter.call('settle'))
        self.assertEqual(set(presenter.cue('remove').payload['positions']), {first, second})
        self.assertIsNone(presenter.cue('conceal'))

    def test_evaluation_is_bounded_and_deterministic(self):
        from modes.evaluation import evaluate
        policy = lambda state: Command('tick', {'dt': .05, 'held': ['fire']})
        first = evaluate('fool_journey', policy, seed=7, max_commands=20)
        second = evaluate('fool_journey', policy, seed=7, max_commands=20)
        self.assertEqual(first, second)
        self.assertEqual(first.commands, 20)
        self.assertFalse(first.finished)
        empty = evaluate('classic', policy, max_commands=0)
        self.assertEqual(empty.commands, 0)
        with self.assertRaises(ValueError):
            evaluate('classic', policy, max_commands=-1)

    def test_next_turn_first_flip_is_not_stale_second(self):
        session = create_session('classic', n=4, difficulty=0, mode='full', seed=3)
        values = session.game.card_values()
        other = next(i for i in range(2, 9) if values[i] != values[1])
        session.dispatch(Command('pick', {'position': 1}))
        session.dispatch(Command('pick', {'position': other}))
        session.dispatch(Command('settle'))
        result = session.dispatch(Command('pick', {'position': other}))
        reveal = next(e for e in result.events if e.kind == 'card_revealed')
        self.assertFalse(reveal.payload['second'])

    def test_witch_result_serializes(self):
        session = create_session('witch', n=4, seed=2)
        session.dispatch(Command('ai_pick'))
        result = session.dispatch(Command('reveal'))
        json.dumps(result.to_dict())
        self.assertIn('card_revealed', [event.kind for event in result.events])


if __name__ == '__main__':
    unittest.main()
