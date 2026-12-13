"""Fate HUD geometry, presentation identity and generated-turn animations."""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pygame
from game import metrics, presentation
from modes.fate_battle.pygame.scene import FateBattleScene


class FateHudTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1440, 900))
        presentation.deactivate()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.addCleanup(metrics.LAYOUT.update, dict(metrics.LAYOUT))
        self.addCleanup(metrics.end_regions)
        self.scene = FateBattleScene(n=22, players=4,
                                     names=["Same", "Same", "Other", "Fourth"], seed=4)
        # Keep all domain-controlled turns deterministic, without auto-push.
        for player in self.scene.game.players:
            player.human = True

    def push(self):
        game = self.scene.game
        game.phase = "first"
        game.current_player().dust = 20
        self.assertTrue(game.skill_push())

    def test_status_timeline_inside_table_and_clear_of_cards(self):
        for size in ((1440, 900), (960, 600), (960, 540)):
            surface = pygame.Surface(size)
            self.scene.draw(surface)
            status, timeline = self.scene.hud.geometry(surface, self.scene.rects)
            ui = metrics.Ui(*size)
            with self.subTest(size=size):
                self.assertGreaterEqual(status.left, ui.px(76))
                self.assertLessEqual(status.right, size[0] - ui.px(76))
                self.assertGreaterEqual(timeline.left, ui.px(76))
                self.assertLess(timeline.right, min(r.left for r in self.scene.rects.values()))
                self.assertGreaterEqual(timeline.top, status.bottom)
                self.assertFalse(any(r.colliderect(timeline) for r in self.scene.rects.values()))

    def test_insertion_pushes_nodes_and_reveals_name_after_arrival(self):
        hud = self.scene.hud
        hud.update(self.scene.game, 2)
        previous = hud.nodes[0]["id"]
        old_y = hud.nodes[0]["y"]
        self.push()
        hud.update(self.scene.game, 0)
        inserted, pushed = hud.nodes[:2]
        self.assertNotEqual(inserted["id"], previous)
        self.assertTrue(inserted["born"])
        self.assertEqual(inserted["y"], 0)
        self.assertEqual(pushed["y"], old_y)
        hud.update(self.scene.game, .17)
        self.assertGreater(inserted["y"], 0)
        self.assertLess(inserted["y"], 1)
        self.assertGreater(pushed["y"], old_y)
        hud.update(self.scene.game, .5)
        self.assertFalse(inserted["born"])
        self.assertEqual(inserted["y"], 1)
        self.assertEqual(pushed["y"], 2)

    def test_same_name_and_index_reinsertion_has_distinct_identity(self):
        hud = self.scene.hud
        hud.update(self.scene.game, 2)
        self.push()
        hud.sync(self.scene.game)
        first = hud.nodes[0]["id"]
        self.push()
        hud.sync(self.scene.game)
        self.assertNotEqual(first, hud.nodes[0]["id"])
        self.assertEqual(hud.nodes[0]["index"], hud.nodes[1]["index"])

    def test_external_queue_mutation_reconciles(self):
        self.scene.game.queue.clear()
        self.scene.game.queue.extend([2, 1])
        self.scene.hud.sync(self.scene.game)
        self.assertEqual([n["index"] for n in self.scene.hud.nodes], [2, 1])

    def test_real_push_emits_insert_without_changing_queue_rules(self):
        game = self.scene.game
        before = list(game.queue)
        self.push()
        self.assertEqual(list(game.queue), [game.current] + before)
        event = game.queue_visual_events[-1]
        self.assertEqual(event["kind"], "insert")
        self.assertEqual(event["queue"], list(game.queue))

    def test_round_refill_staggers_new_nodes_after_consuming_first(self):
        game = self.scene.game
        hud = self.scene.hud
        hud.update(game, 2)
        old_ids = {n["id"] for n in hud.nodes}
        game.queue.clear()
        game.judge.cancel_turn()
        game._advance_queue()
        hud.update(game, 0)
        kinds = [event["kind"] for event in game.queue_visual_events]
        self.assertIn("refill", kinds)
        self.assertIn("activate", kinds)
        self.assertEqual(hud.current["index"], game.current)
        self.assertFalse(old_ids.intersection(n["id"] for n in hud.nodes))
        self.assertTrue(any(n["age"] < 0 for n in hud.nodes))
        self.assertEqual([n["index"] for n in hud.nodes], list(game.queue))

    def test_upright_slot_generates_extra_turn(self):
        game = self.scene.game
        player = game.current_player()
        game.pending_placement = {"player": player.index, "value": 2}
        game.phase = "placing"
        game.choose_slot(0)
        self.assertEqual(game.queue[0], player.index)
        self.assertEqual(game.queue_visual_events[-1]["kind"], "insert")

    def test_restart_resets_visual_identity_and_event_cursor(self):
        self.scene.hud.update(self.scene.game, 2)
        old = self.scene.hud
        self.scene.restart()
        self.assertIsNot(self.scene.hud, old)
        self.assertEqual(self.scene.hud.seq, 0)
        self.scene.hud.sync(self.scene.game)
        self.assertEqual([n["index"] for n in self.scene.hud.nodes], list(self.scene.game.queue))

    def test_born_names_are_absent_until_arrival_and_status_is_transparent(self):
        surface = pygame.Surface((1440, 900))
        self.scene.draw(surface)
        self.scene.hud.update(self.scene.game, 2)
        self.push()
        self.scene.hud.sync(self.scene.game)
        identity = "fate.hud.timeline.node." + str(self.scene.hud.nodes[0]["id"])
        for dt, visible in ((0, False), (.5, True)):
            self.scene.hud.update(self.scene.game, dt)
            metrics.begin_regions(surface)
            self.scene.hud.draw_timeline(surface, self.scene)
            self.assertEqual(any(r["id"] == identity for r in metrics.layout_regions()), visible)
        surface.fill((100, 120, 140))
        self.scene.hud.draw_status(surface, self.scene)
        status, _ = self.scene.hud.geometry(surface, self.scene.rects)
        self.assertEqual(surface.get_at((status.left, status.bottom - 1))[:3], (100, 120, 140))
        self.assertEqual(surface.get_at((status.right - 1, status.top))[:3], (100, 120, 140))


if __name__ == "__main__":
    unittest.main()
