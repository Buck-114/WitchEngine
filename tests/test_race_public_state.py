"""Tests for public-only tarot-race card-state replay."""
import unittest

from modes.tarot_race.public_state import (
    PublicCardState,
    public_state_from_observation,
)


class PublicStateTests(unittest.TestCase):
    def test_replay_shared_seat_events_and_pending_reveal(self):
        obs = {
            "n": 8,
            "history": [
                {"step": 1, "turn": 0, "seat": 0, "position": 1, "value": 3},
                {"step": 2, "turn": 0, "seat": 0, "position": 2, "value": 5},
                {"step": 3, "turn": 1, "seat": 1, "position": 2, "value": 3},
            ],
            "removed": [],
        }
        result = public_state_from_observation(obs)
        self.assertEqual(result["pair_map"][1:3], [1, 2])
        self.assertEqual(result["possible_values"][1], [5])
        self.assertEqual(result["possible_values"][2], [3])
        self.assertEqual(result["possible_values"][0], [])

    def test_reveal_resolves_old_partner_then_failed_turn_repairs_links(self):
        state = PublicCardState(8)
        state.reveal(1, 3)
        state.reveal(2, 5)
        state.settle(False, (1, 2))
        self.assertEqual(state.pair_map[1:3], [2, 1])
        state.reveal(2, 3)
        self.assertEqual(state.possible_values[1], {5})
        self.assertEqual(state.pair_map[1:3], [1, 2])
        state.reveal(4, 6)
        state.settle(False, (2, 4))
        self.assertEqual(state.possible_values[1], {5})
        self.assertEqual(state.pair_map[2], 4)
        self.assertEqual(state.pair_map[4], 2)
        self.assertEqual(state.possible_values[1], {5})

    def test_matched_reveals_resolve_both_old_partners(self):
        state = PublicCardState(4)
        for first, second, candidates in ((1, 2, {1, 2}), (3, 4, {1, 3})):
            state.pair_map[first] = second
            state.pair_map[second] = first
            state.possible_values[first] = candidates.copy()
            state.possible_values[second] = candidates.copy()
        state.reveal(1, 1)
        self.assertEqual(state.pair_map[1:3], [1, 2])
        self.assertEqual(state.possible_values[2], {2})
        state.reveal(3, 1)
        self.assertEqual(state.possible_values[4], {3})
        state.settle(True, (1, 3))
        self.assertEqual(state.removed, {1, 3})
        self.assertEqual(state.possible_values[2], {2})
        self.assertEqual(state.possible_values[4], {3})

    def test_uncertain_pair_counts_once_during_endgame_completion(self):
        state = PublicCardState(4)
        state.pair_map[1:3] = [2, 1]
        state.possible_values[1] = {1, 2}
        state.possible_values[2] = {1, 2}
        for position, value in ((3, 1), (4, 2), (5, 3), (6, 3)):
            state.pair_map[position] = position
            state.possible_values[position] = {value}
        state._complete()
        self.assertEqual(state.possible_values[7], {4})
        self.assertEqual(state.possible_values[8], {4})
        self.assertEqual(state.pair_map[7:9], [7, 8])

    def test_third_reveal_is_rejected_without_mutation(self):
        state = PublicCardState(8)
        state.reveal(1, 1)
        state.reveal(2, 2)
        before = state.snapshot()
        with self.assertRaises(ValueError):
            state.reveal(3, 3)
        self.assertEqual(state.snapshot(), before)
        self.assertEqual(len(state._pending), 2)

    def test_match_removes_cards_and_detaches_partner(self):
        state = PublicCardState(8)
        state.reveal(1, 2)
        state.reveal(2, 4)
        state.settle(False, (1, 2))
        state.reveal(1, 2)
        state.reveal(3, 2)
        state.settle(True, (1, 3))
        snapshot = state.snapshot()
        self.assertEqual(snapshot["removed"], [1, 3])
        self.assertEqual(snapshot["pair_map"][1], 1)
        self.assertEqual(snapshot["pair_map"][3], 3)
        self.assertEqual(state.possible_values[2], {4})
        snapshot["removed"].append(5)
        self.assertEqual(state.removed, {1, 3})

    def test_last_unknown_positions_are_completed_from_remaining_deck(self):
        state = PublicCardState(8)
        for position, value in ((1, 1), (2, 1), (3, 2), (4, 2),
                                (5, 3), (6, 3), (7, 4), (8, 4),
                                (9, 5), (10, 5), (11, 6), (12, 6),
                                (13, 7), (14, 7)):
            state.reveal(position, value)
            if len(state._pending) == 2:
                pair = tuple(p for p, _ in state._pending)
                values = tuple(v for _, v in state._pending)
                state.settle(values[0] == values[1], pair)
        snap = state.snapshot()
        self.assertEqual(snap["possible_values"][15], [8])
        self.assertEqual(snap["possible_values"][16], [8])
        self.assertEqual(snap["pair_map"][15:17], [15, 16])

    def test_replay_rejects_inconsistent_history_or_removed_claims(self):
        with self.assertRaises(ValueError):
            public_state_from_observation({"n": 8, "history": [], "removed": [1]})
        with self.assertRaises(ValueError):
            public_state_from_observation({
                "n": 8,
                "history": [{"step": 2, "seat": 0, "position": 1, "value": 1}],
                "removed": [],
            })

    def test_instances_and_snapshots_are_detached(self):
        first = PublicCardState(8)
        first.reveal(1, 1)
        snap = first.snapshot()
        snap["possible_values"][1].append(7)
        second = PublicCardState(8)
        self.assertEqual(first.possible_values[1], {1})
        self.assertEqual(second.snapshot()["possible_values"][1], [])


if __name__ == "__main__":
    unittest.main()
