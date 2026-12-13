"""Headless action pacing and structured turn-event regressions."""
import sys
import unittest
from collections import deque
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modes.fate_battle.judge.game import FateBattleGame


class FateTransitionDomainTests(unittest.TestCase):
    def game(self, deferred=True):
        game = FateBattleGame(n=22, players=4, seed=4,
                              seats=[{"name": str(i), "bot": False}
                                     for i in range(4)])
        game.defer_transitions = deferred
        return game

    def kinds(self, game, seq):
        return [event.get("kind") for event in game.events
                if event["seq"] >= seq]

    def pick_values(self, game, first_value, second_value):
        values = game.card_values()
        first = next(i for i in range(1, game.size + 1)
                     if game.is_playable(i) and values[i] == first_value)
        second = next(i for i in range(1, game.size + 1)
                      if i != first and game.is_playable(i)
                      and values[i] == second_value)
        self.assertEqual(game.pick(first), first_value)
        self.assertEqual(game.pick(second), second_value)
        return game.settle()

    def test_default_completion_is_immediate(self):
        game = FateBattleGame(n=22, players=4, seed=4,
                              seats=[{"name": str(i), "bot": False}
                                     for i in range(4)])
        self.assertFalse(game.defer_transitions)
        self.assertFalse(game.action_pending)
        self.assertEqual(self.kinds(game, 0), ["round_start", "turn"])
        previous = game.current
        self.assertEqual(self.pick_values(game, 2, 4), 0)
        self.assertNotEqual(game.current, previous)
        self.assertEqual(game.phase, "first")
        self.assertFalse(game.complete_action())

    def test_deferred_mismatch_waits_and_completes_once(self):
        game = self.game()
        previous, queue = game.current, list(game.queue)
        seq = game.event_seq
        self.assertEqual(self.pick_values(game, 2, 4), 0)
        self.assertTrue(game.action_pending)
        self.assertEqual(game.phase, "transition")
        self.assertEqual((game.current, list(game.queue)), (previous, queue))
        self.assertEqual(self.kinds(game, seq), [])
        self.assertIsNone(game.pick(1))
        self.assertIsNone(game.auto_pick())
        self.assertFalse(game.skill_push())
        self.assertTrue(game.complete_action())
        self.assertFalse(game.action_pending)
        self.assertEqual(game.current, queue[0])
        self.assertEqual(self.kinds(game, seq), ["turn_end", "turn"])
        state = (game.current, list(game.queue), game.event_seq)
        self.assertFalse(game.complete_action())
        self.assertEqual((game.current, list(game.queue), game.event_seq), state)

    def test_upright_match_effects_and_same_player_are_exactly_once(self):
        game = self.game()
        player = game.current_player()
        player.hp = 15
        self.assertEqual(self.pick_values(game, 2, 2), 1)
        self.assertFalse(game.complete_action())
        self.assertEqual(game.choose_slot(0), 0)
        self.assertEqual(player.hp, 17)
        self.assertIsNone(game.choose_slot(1))
        target = next(p for p in game.players if p is not player)
        hp_before = target.hp
        self.assertEqual(game.choose_target(target.index), target.index)
        self.assertEqual(target.hp, hp_before - 1)
        self.assertIsNone(game.choose_target(target.index))
        self.assertTrue(game.action_pending)
        seq = game.event_seq
        self.assertTrue(game.complete_action())
        self.assertEqual(game.current, player.index)
        self.assertEqual(game.phase, "first")
        self.assertEqual(self.kinds(game, seq), [])
        self.assertEqual(player.hp, 17)
        self.assertEqual(target.hp, hp_before - 1)
        self.assertFalse(game.complete_action())
        self.assertEqual(sum(e.get("kind") == "upright" for e in game.events), 1)

    def test_dead_queue_entries_do_not_split_same_player(self):
        game = self.game()
        previous = game.current
        dead = next(p for p in game.players if p.index != previous)
        dead.hp = 0
        game.queue = deque([dead.index, previous])
        self.pick_values(game, 2, 4)
        seq = game.event_seq
        game.complete_action()
        self.assertEqual(game.current, previous)
        self.assertEqual(self.kinds(game, seq), [])

    def test_different_player_refill_order_skips_dead_entries(self):
        game = self.game()
        previous = game.current
        dead = next(p for p in game.players if p.index != previous)
        dead.hp = 0
        successor = next(p.index for p in game.players
                         if p.alive and p.index != previous)
        game.queue = deque([dead.index])
        game.shuffle_order = [dead.index, successor, previous]
        self.pick_values(game, 2, 4)
        seq = game.event_seq
        dust_before = game.players[successor].dust
        game.complete_action()
        events = [e for e in game.events if e["seq"] >= seq]
        self.assertEqual(self.kinds(game, seq),
                         ["turn_end", "round_end", "round_start", "turn"])
        self.assertEqual([e["round"] for e in events], [1, 1, 2, 2])
        self.assertEqual(game.current, successor)
        self.assertEqual(game.players[successor].dust, dust_before + 1)

    def test_same_player_refill_announces_new_round_turn(self):
        game = self.game()
        previous = game.current
        game.queue.clear()
        self.assertEqual(game.shuffle_order[0], previous)
        self.pick_values(game, 2, 4)
        seq = game.event_seq
        game.complete_action()
        self.assertEqual(game.current, previous)
        self.assertEqual(self.kinds(game, seq),
                         ["round_end", "round_start", "turn"])

    def test_winning_judgment_waits_after_upright_and_runs_once(self):
        game = self.game()
        player = game.current_player()
        player.slots = [{"value": 2, "upright": True},
                        {"value": 8, "upright": True}, None]
        for other in game.players:
            if other is not player:
                other.hp = 1
        self.pick_values(game, 18, 18)
        seq = game.event_seq
        dust_before = player.dust
        game.choose_slot(2)
        self.assertEqual(player.dust, dust_before + 1)
        self.assertEqual(player.free_peeks, 1)
        kinds = self.kinds(game, seq)
        self.assertLess(kinds.index("upright"), kinds.index("judgment"))
        self.assertTrue(game.action_pending)
        self.assertFalse(game.over)
        self.assertEqual(game.phase, "transition")
        self.assertIsNone(game.choose_slot(2))
        self.assertTrue(game.complete_action())
        self.assertTrue(game.over)
        self.assertEqual(game.winner, player.index)
        self.assertEqual(game.phase, "over")
        self.assertFalse(game.complete_action())
        self.assertEqual(player.free_peeks, 1)
        self.assertEqual(player.dust, dust_before + 1)
        self.assertNotIn("turn_end", self.kinds(game, seq))

    def test_winning_target_waits_for_completion(self):
        game = self.game()
        player = game.current_player()
        others = [p for p in game.players if p is not player]
        for other in others:
            other.hp = 0
        target = others[0]
        target.hp = 1
        self.pick_values(game, 2, 2)
        game.choose_slot(1)
        game.choose_target(target.index)
        self.assertFalse(game.over)
        self.assertTrue(game.action_pending)
        game.complete_action()
        self.assertTrue(game.over)
        self.assertEqual(game.winner, player.index)

    def test_successful_skills_have_explicit_kinds(self):
        game = self.game()
        game.current_player().dust = 20
        seq = game.event_seq
        self.assertTrue(game.skill_push())
        self.assertIsNotNone(game.skill_peek(1))
        self.assertTrue(game.skill_heal())
        self.assertTrue(game.skill_shuffle())
        events = [e for e in game.events if e["seq"] >= seq]
        self.assertEqual([e.get("kind") for e in events], ["skill"] * 4)
        self.assertEqual([e["skill"] for e in events],
                         ["push", "peek", "heal", "shuffle"])

    def test_abandon_preserves_board_and_cancels_all_unfinished_stages(self):
        for stage in ('first', 'second', 'settle_match', 'settle_mismatch',
                      'placing', 'target'):
            with self.subTest(stage=stage):
                game = self.game()
                player = game.current_player()
                pair = [i for i in range(1, game.size + 1)
                        if game.card_values()[i] == 2]
                if stage != 'first':
                    game.pick(pair[0])
                if stage not in ('first', 'second'):
                    second = pair[1]
                    if stage == 'settle_mismatch':
                        second = next(i for i in range(1, game.size + 1)
                                      if game.card_values()[i] == 4)
                    game.pick(second)
                if stage in ('placing', 'target'):
                    game.settle()
                if stage == 'target':
                    game.choose_slot(1)
                player.hp = 0
                board = (list(game.judge.board.values), list(game.judge.board.par))
                status = game.status_rows()
                steps = game.step_count
                self.assertTrue(game.abandon_action())
                self.assertTrue(game.action_pending)
                self.assertEqual(game.phase, 'transition')
                self.assertEqual(game.status_rows(), status)
                self.assertEqual(game.step_count, steps)
                self.assertEqual(game.witch.agent.board(), board)
                self.assertEqual(game.witch.agent.picks, [])
                self.assertIsNone(game.pending_placement)
                self.assertIsNone(game.first)
                self.assertIsNone(player.port._first)
                self.assertFalse(game.abandon_action())
                self.assertTrue(game.complete_action())
                self.assertNotEqual(game.current, player.index)
                self.assertEqual(game.judge.phase, 'pick1')
                self.assertEqual(self.pick_values(game, 4, 6), 0)
                self.assertTrue(game.complete_action())

    def test_deferred_and_headless_games_have_identical_outcomes(self):
        for seed in range(5):
            outcomes = []
            for deferred in (False, True):
                game = FateBattleGame(n=12, players=3, seed=seed, human=False)
                game.defer_transitions = deferred
                for _ in range(3000):
                    if game.over:
                        break
                    if game.phase in ("first", "second"):
                        game.auto_pick()
                    elif game.phase == "settle":
                        game.settle()
                    elif game.phase == "placing":
                        game.choose_slot(game.auto_slot())
                    elif game.phase == "target":
                        game.choose_target(game.auto_target())
                    elif game.phase == "transition":
                        self.assertTrue(game.complete_action())
                    else:
                        self.fail(f"Unexpected phase: {game.phase}")
                self.assertTrue(game.over)
                outcomes.append((game.winner, game.step_count, game.round_number,
                                 game.status_rows(), game.card_values()))
            with self.subTest(seed=seed):
                self.assertEqual(outcomes[0], outcomes[1])

    def test_ai_auto_push_has_skill_kind(self):
        game = FateBattleGame(n=22, players=4, seed=4, human=False)
        player = game.current_player()
        player.dust = 1
        game.queue = deque(i for i in game.queue if i != player.index)
        seq = game.event_seq
        with patch.object(player.port.agent, "find_cases",
                          return_value=[("XYXY", 2, None)]):
            game._ai_turn_head()
        self.assertEqual(self.kinds(game, seq), ["skill"])
        self.assertEqual(game.events[-1]["skill"], "push")


if __name__ == "__main__":
    unittest.main()
