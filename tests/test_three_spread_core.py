import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modes.three_spread.agent.simple import choose_slot
from modes.three_spread.judge.game import SLOTS, ThreeSpreadGame


def _match(game):
    positions = {}
    for position, value in enumerate(game.card_values()[1:], 1):
        if value < 0:
            continue
        if value in positions:
            return positions[value], position
        positions[value] = position
    raise AssertionError("no matching pair")


def _resolve_match(game):
    first, second = _match(game)
    game.pick(first)
    game.pick(second)
    return game.settle()


def test_spread_rules_and_completion():
    game = ThreeSpreadGame(n=8, seed=2)
    assert _resolve_match(game)
    value = game.pending_value
    assert game.timeout_position() is None
    assert choose_slot(game, value) in game.empty_slots
    index = choose_slot(game, value)
    assert game.place(index) == {
        "value": value,
        "upright": SLOTS[index][1] <= value <= SLOTS[index][2],
    }
    assert game.slots[index]["value"] == value
    assert game.empty_slots == tuple(i for i in range(3) if i != index)

    for _ in range(2):
        assert _resolve_match(game)
        game.place(game.empty_slots[0])
    assert game.complete
    assert game.over and game.won and game.phase == "over"
    assert game.turn_count == 3


def test_spread_rejects_placement_without_match_or_in_invalid_slot():
    try:
        ThreeSpreadGame(n=2, seed=1)
    except ValueError:
        pass
    else:
        raise AssertionError("spread with fewer than three pairs accepted")

    game = ThreeSpreadGame(n=4, seed=1)
    for index in (-1, 3, 0):
        try:
            game.place(index)
        except ValueError:
            pass
        else:
            raise AssertionError("placement without a match accepted")

    assert _resolve_match(game)
    game.place(game.empty_slots[0])
    assert _resolve_match(game)
    try:
        game.place(0)
    except ValueError:
        pass
    else:
        raise AssertionError("occupied slot accepted")


def test_three_pair_game_waits_for_last_placement():
    game = ThreeSpreadGame(n=3, seed=4)
    for slot in range(3):
        assert _resolve_match(game)
        if slot == 2:
            assert not game.over
            assert game.phase == "placing"
        game.place(slot)
    assert game.over and game.won and game.complete


if __name__ == "__main__":
    test_spread_rules_and_completion()
    test_spread_rejects_placement_without_match_or_in_invalid_slot()
    test_three_pair_game_waits_for_last_placement()
    print("three-spread core checks passed")
