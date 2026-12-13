"""Exact finite-horizon solver for tiny public-information Tarot Race games.

This research prototype keeps the real sequential reveal order and hidden 0.5
swap. It is deliberately separate from the production game, whose minimum board
size is eight pairs.
"""
from collections import defaultdict
from functools import lru_cache
from itertools import permutations
from math import gcd
from fractions import Fraction


FATE = 0
REMOVED = -1


def _normalize(weighted_boards):
    """Merge identical worlds and divide integer weights by their gcd."""
    merged = defaultdict(int)
    for board, weight in weighted_boards:
        if weight > 0:
            merged[tuple(board)] += int(weight)
    if not merged:
        raise ValueError("a public belief must contain at least one board")
    divisor = 0
    for weight in merged.values():
        divisor = gcd(divisor, weight)
    return tuple(sorted((board, weight // divisor)
                        for board, weight in merged.items()))


def initial_belief(n=3):
    """Return the uniform prior over labeled boards, with fate value fixed at 0."""
    if type(n) is not int or not 2 <= n <= 3:
        raise ValueError("the exact prototype supports 2 or 3 pairs")
    deck = tuple(value for value in range(n) for _ in range(2))
    return _normalize((board, 1) for board in set(permutations(deck)))


def _miss_transition(belief, first, second):
    """Apply the unobserved fair swap after a failed pair of picks."""
    outcomes = []
    for board, weight in belief:
        outcomes.append((board, weight))
        swapped = list(board)
        swapped[first], swapped[second] = swapped[second], swapped[first]
        outcomes.append((tuple(swapped), weight))
    return _normalize(outcomes)


def solve_small_game(n=3, target_score=4, horizon=2):
    """Solve the public-belief game exactly for a bounded number of turns.

    ``horizon`` counts complete turns (each is two sequential picks). Player 0
    maximizes and player 1 minimizes the probability-difference payoff for
    player 0. Reaching the target is +/-1; board exhaustion or horizon expiry
    without a winner is a draw (0). The return includes the exact Fraction value
    and the value of each possible first position at the root.
    """
    if type(target_score) is not int or target_score < 1:
        raise ValueError("target_score must be a positive integer")
    if type(horizon) is not int or not 0 <= horizon <= 4:
        raise ValueError("horizon must be an integer in 0..4")

    prior = initial_belief(n)

    def active_positions(belief):
        active = tuple(i for i, value in enumerate(belief[0][0])
                       if value != REMOVED)
        if any(tuple(i for i, value in enumerate(board)
                    if value != REMOVED) != active for board, _ in belief):
            raise AssertionError("publicly removed positions differ across worlds")
        return active

    def terminal_score(scores):
        if scores[0] >= target_score:
            return Fraction(1)
        if scores[1] >= target_score:
            return Fraction(-1)
        return None

    def choose(values, player):
        return (max if player == 0 else min)(values)

    @lru_cache(maxsize=None)
    def turn_value(belief, scores, player, turns_left):
        terminal = terminal_score(scores)
        if terminal is not None:
            return terminal
        active = active_positions(belief)
        if turns_left == 0 or len(active) < 2:
            return Fraction(0)
        return choose((first_value(belief, scores, player, turns_left, first)
                       for first in active), player)

    def first_value(belief, scores, player, turns_left, first):
        total = sum(weight for _, weight in belief)
        by_value = defaultdict(list)
        for board, weight in belief:
            by_value[board[first]].append((board, weight))
        value = Fraction(0)
        for worlds in by_value.values():
            mass = sum(weight for _, weight in worlds)
            posterior = _normalize(worlds)
            value += Fraction(mass, total) * second_value(
                posterior, scores, player, turns_left, first)
        return value

    @lru_cache(maxsize=None)
    def second_value(belief, scores, player, turns_left, first):
        active = tuple(position for position in active_positions(belief)
                       if position != first)
        if not active:
            return Fraction(0)
        return choose((second_action_value(belief, scores, player, turns_left,
                                           first, second)
                       for second in active), player)

    def second_action_value(belief, scores, player, turns_left, first, second):
        total = sum(weight for _, weight in belief)
        by_pair = defaultdict(list)
        for board, weight in belief:
            by_pair[(board[first], board[second])].append((board, weight))
        value = Fraction(0)
        for (first_value_seen, second_value_seen), worlds in by_pair.items():
            mass = sum(weight for _, weight in worlds)
            posterior = _normalize(worlds)
            probability = Fraction(mass, total)
            if first_value_seen == second_value_seen:
                next_boards = []
                for board, weight in posterior:
                    changed = list(board)
                    changed[first] = changed[second] = REMOVED
                    next_boards.append((tuple(changed), weight))
                next_belief = _normalize(next_boards)
                updated = list(scores)
                updated[player] += 2 if first_value_seen == FATE else 1
                terminal = terminal_score(tuple(updated))
                continuation = (terminal if terminal is not None else
                                turn_value(next_belief, tuple(updated),
                                           1 - player, turns_left - 1))
            else:
                next_belief = _miss_transition(posterior, first, second)
                continuation = turn_value(next_belief, scores, 1 - player,
                                          turns_left - 1)
            value += probability * continuation
        return value

    root_actions = {}
    if horizon == 0:
        value = Fraction(0)
    else:
        for first in active_positions(prior):
            root_actions[first] = first_value(prior, (0, 0), 0, horizon, first)
        value = choose(root_actions.values(), 0)

    return {
        "n": n,
        "target_score": target_score,
        "horizon_turns": horizon,
        "initial_labeled_boards": len(prior),
        "player0_value": value,
        "root_first_position_values": root_actions,
        "turn_states_cached": turn_value.cache_info().currsize,
        "second_pick_states_cached": second_value.cache_info().currsize,
        "payoff_convention": "player0 win=+1, player1 win=-1, draw=0",
        "draw_convention": "board exhaustion or horizon expiry before target",
    }
