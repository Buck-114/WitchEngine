"""Fool Journey rules run without SDL, display assets, or UI imports."""
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modes.fool_journey.judge.game import (
    BALANCE_X, BALANCE_Y, CARD_IN, INTRO_TIME, PINK, PURPLE,
    Bullet, FoolJourneyGame,
)
from modes.fool_journey.judge.rooms import ROOMS


class FoolJourneyCoreTests(unittest.TestCase):
    def test_no_ui_imports(self):
        code = '''
import builtins
real_import = builtins.__import__
def guarded(name, globals=None, locals=None, fromlist=(), level=0):
    if level == 0 and (name == "pygame" or name.startswith("pygame.") or name == "game" or name.startswith("game.")):
        raise AssertionError("UI import: " + name)
    return real_import(name, globals, locals, fromlist, level)
builtins.__import__ = guarded
from modes.fool_journey.judge import FoolJourneyGame
core = FoolJourneyGame(seed=7)
for _ in range(300):
    core.command("tick", dt=1/60, held=["fire"])
    core.drain_events()
'''
        subprocess.run([sys.executable, "-B", "-c", code], check=True,
                       cwd=Path(__file__).resolve().parents[1])

    def test_seeded_input_trace_and_snapshot_isolation(self):
        first, second = FoolJourneyGame(seed=11), FoolJourneyGame(seed=11)
        for frame in range(180):
            held = ["fire", "left" if frame < 90 else "right"]
            first.command("tick", dt=1 / 60, held=held)
            second.command("tick", dt=1 / 60, held=held)
            self.assertEqual(first.snapshot(), second.snapshot())
            self.assertEqual(first.drain_events(), second.drain_events())
        first.command("restart")
        second.command("restart")
        self.assertEqual(first.snapshot(), second.snapshot())
        self.assertEqual(first.drain_events(), second.drain_events())
        snap = first.snapshot()
        json.dumps(snap)
        snap["player"]["hp"] = -999
        snap["room"]["title"] = "changed"
        self.assertNotEqual(first.player.hp, -999)
        self.assertNotEqual(ROOMS[first.room_index]["title"], "changed")

    def test_guard_and_semantic_parry(self):
        game = FoolJourneyGame(seed=3)
        game.drain_events()
        game.command("guard_down")
        game.command("guard_up")
        bullet = Bullet(game.player.x, game.player.y, 0, 0, False,
                        PURPLE, damage=10, parryable=True)
        game.bullets.append(bullet)
        dust = game.dust
        game._collide()
        self.assertNotIn(bullet, game.bullets)
        self.assertEqual(game.dust, dust + 1)
        self.assertIn("parry", [e["kind"] for e in game.drain_events()])
        game.player.invuln = 0
        game.bullets.append(Bullet(game.player.x, game.player.y, 0, 0,
                                   False, PINK, damage=10, parryable=False))
        hp = game.player.hp
        game._collide()
        self.assertLess(game.player.hp, hp)

    def test_hold_ultimate_and_movement(self):
        game = FoolJourneyGame(seed=2)
        game.command("guard_down")
        game.command("tick", dt=0.2, held=["left", "fire"])
        self.assertTrue(game.player.small)
        self.assertEqual(game.player.radius, 7)
        self.assertLess(game.player.x, BALANCE_X)
        self.assertEqual(len(game.bullets), 2)
        game.command("guard_up")
        self.assertEqual(game.player.parry_time, 0)
        game.command("ultimate")
        self.assertEqual(game.player.mp, 25)
        self.assertEqual(len(game.bullets), 32)
        game.command("ultimate")
        self.assertEqual(len(game.bullets), 32)

    def test_room_progression_intro_and_victory(self):
        game = FoolJourneyGame(seed=1)
        for enemy in game.enemies:
            enemy.hp = 0
        game.command("tick", dt=1 / 60)
        self.assertEqual(game.phase, "clear")
        self.assertFalse(game.bullets)
        game.command("tick", dt=0.4)
        self.assertEqual((game.player.x, game.player.y), (BALANCE_X, BALANCE_Y))
        for _ in range(60):
            game.command("tick", dt=1 / 60, held=["up"])
            if game.room_index == 1:
                break
        self.assertEqual(game.room_index, 1)
        self.assertEqual(game.intro_timer, INTRO_TIME)
        hp = game.player.hp
        game.bullets.append(Bullet(game.player.x, game.player.y, 0, 0,
                                   False, PURPLE, damage=1000, turn=0))
        game.command("tick", dt=0.1)
        self.assertEqual(game.player.hp, hp)
        game._enter_room(77)
        for enemy in game.enemies:
            enemy.hp = 0
        game.command("tick", dt=0.01)
        game.command("tick", dt=1.2)
        self.assertTrue(game.victory)
        self.assertIn("game_over", [e["kind"] for e in game.drain_events()])

    def test_death_restart_and_bad_inputs(self):
        game = FoolJourneyGame(seed=4)
        game.player.hp = 1
        game.bullets.append(Bullet(game.player.x, game.player.y, 0, 0,
                                   False, PURPLE, damage=20))
        game._collide()
        self.assertTrue(game.over)
        self.assertEqual(game.player.hp, 0)
        self.assertIn("game_over", [e["kind"] for e in game.drain_events()])
        game.command("restart")
        self.assertFalse(game.over)
        self.assertEqual(game.room_index, 0)
        for dt in (-1, math.inf, math.nan, "bad"):
            with self.assertRaises(ValueError):
                game.command("tick", dt=dt)
        with self.assertRaises(ValueError):
            game.command("tick", dt=0, held=["teleport"])
        with self.assertRaises(ValueError):
            game.command("bad")

    def test_shared_protocol_and_agent(self):
        from modes.protocol import Command
        from modes.session import ModeSession
        from modes.fool_journey.agent import ForwardAgent
        game = FoolJourneyGame(seed=2)
        session = ModeSession(game)
        transition = session.dispatch(Command("fire", {}))
        json.dumps(transition.to_dict())
        self.assertEqual(session.snapshot(), transition.snapshot)
        self.assertEqual(len(transition.snapshot["bullets"]), 2)
        self.assertTrue(transition.events)
        command = ForwardAgent().choose(game.snapshot())
        self.assertEqual(command.kind, "tick")
        game.handle(command)


if __name__ == "__main__":
    unittest.main()
