"""Regression tests for local all-agent battle setup."""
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
from game.app import App
from game import metrics
from game.scene_mode_setup import ModeSetupScene
from modes.fate_battle.agent.bot import FateBot


class AgentWatchSetupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((1440, 900))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_default_fate_setup_has_agent_tiers_and_starts_bot_battle(self):
        setup = ModeSetupScene("fate_battle", debug=True)
        rows = setup._rows(metrics.for_screen(self.screen))
        self.assertEqual(
            [row["label"] for row in rows if row["key"].startswith("bot")],
            ["Agent 1 难度", "Agent 2 难度"],
        )

        app = App(screen=self.screen)
        app.debug = True
        app.mode_setup = setup
        app._start_agent_battle()

        battle = app.fate_battle
        self.assertTrue(battle.agent_match)
        self.assertEqual(battle.game.bot_tiers, [2, 2])
        self.assertEqual([player.human for player in battle.game.players],
                         [True, False])
        self.assertTrue(all(isinstance(player.port.agent, FateBot)
                            for player in battle.game.players))
        for _ in range(400):
            battle.update(0.1)
            if battle.game.step_count:
                break
        self.assertGreater(battle.game.step_count, 0)


if __name__ == "__main__":
    unittest.main()
