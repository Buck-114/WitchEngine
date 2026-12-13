import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modes.classic.judge.game import MainGame, WitchGame
from modes.classic.pygame.controller import MainGame as LegacyMainGame
from modes.classic.pygame.controller import WitchGame as LegacyWitchGame


def test_classic_controller_compatibility_aliases():
    assert LegacyMainGame is MainGame
    assert LegacyWitchGame is WitchGame


def test_classic_game_constructs_without_pygame():
    game = MainGame(3, difficulty=0, seed=1)
    assert game.mode == "single"
    assert game.phase == "first"
    assert game.remaining() == 6


def test_timeout_position_is_seeded_and_legal():
    left = MainGame(3, difficulty=0, seed=9)
    right = MainGame(3, difficulty=0, seed=9)
    position = left.timeout_position()
    assert position == right.timeout_position()
    assert left.is_playable(position)
    left.over = True
    assert left.timeout_position() is None


if __name__ == "__main__":
    test_classic_controller_compatibility_aliases()
    test_classic_game_constructs_without_pygame()
    test_timeout_position_is_seeded_and_legal()
    print("classic headless checks passed")
