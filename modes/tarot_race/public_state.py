"""Replay the public tarot-race history into classic dual-array card knowledge.

The tracker reads only the observation's public history and removed positions.
"""
from modes.classic.agent.greedy.player.base import (
    complete_open_positions,
    update_pair_map_after_failed_turn,
)


class PublicCardState:
    """Incremental public knowledge for a board with ``n`` value pairs."""

    def __init__(self, n):
        if type(n) is not int or n < 1:
            raise ValueError("n must be a positive integer")
        self.n = n
        self.pair_map = [0] * (2 * n + 1)
        self.possible_values = [set() for _ in range(2 * n + 1)]
        self.removed = set()
        self._pending = []

    def reveal(self, position, value):
        """Record one reveal and wait for explicit settlement after two picks."""
        if type(position) is not int or not 1 <= position <= 2 * self.n:
            raise ValueError("position is outside the board")
        if type(value) is not int or not 1 <= value <= self.n:
            raise ValueError("value is outside the deck")
        if len(self._pending) >= 2:
            raise ValueError("settle the current pair before another reveal")
        if position in self.removed or any(p == position for p, _ in self._pending):
            raise ValueError("position is unavailable")
        self._resolve_reveal(position, value)
        self._pending.append((position, value))

    def _resolve_reveal(self, position, value):
        """Apply a reveal to its prior pair before replacing its support."""
        support = self.possible_values[position]
        if support and value not in support:
            raise ValueError("revealed value contradicts public card knowledge")
        partner = self.pair_map[position]
        if partner not in (0, position):
            partner_support = self.possible_values[partner]
            if support and partner_support:
                remaining = partner_support - {value}
                if len(remaining) != 1:
                    raise ValueError("reveal contradicts the known pair values")
                self.possible_values[partner] = set(remaining)
            self.pair_map[partner] = partner
            self.pair_map[position] = position
        self.pair_map[position] = position
        self.possible_values[position] = {value}
        self._complete()

    def settle(self, matched, pair):
        """Apply the public round result for the two pending revealed cards."""
        if type(matched) is not bool or len(self._pending) != 2:
            raise ValueError("settle requires two pending reveals and a bool result")
        pair = tuple(pair)
        expected = tuple(position for position, _ in self._pending)
        if pair != expected:
            raise ValueError("settled pair does not match pending reveal order")
        (first, first_value), (second, second_value) = self._pending
        if matched != (first_value == second_value):
            raise ValueError("settlement disagrees with the public card values")
        if matched:
            self.remove(pair)
        else:
            self._fail(first, second, first_value, second_value)
        self._pending.clear()

    def remove(self, positions):
        """Mark a publicly matched pair removed and detach its old links."""
        positions = tuple(positions)
        for position in positions:
            partner = self.pair_map[position]
            if partner not in (0, position):
                self.pair_map[partner] = partner
            self.pair_map[position] = position
            self.removed.add(position)
        self._complete()

    def _fail(self, first, second, first_value, second_value):
        update_pair_map_after_failed_turn(first, second, self.pair_map)
        self.possible_values[first] = {first_value, second_value}
        self.possible_values[second] = {first_value, second_value}
        self._complete()

    def _complete(self):
        """Use classic endgame completion only when at most two slots are open."""
        # Feed one copy of each determined card and one unordered value set per
        # uncertain pair. The classic helper subtracts each supplied candidate
        # once, so supplying both endpoints would double-count that pair.
        values = {}
        seen_pairs = set()
        for position in range(1, 2 * self.n + 1):
            candidates = self.possible_values[position]
            if not candidates:
                continue
            partner = self.pair_map[position]
            if partner not in (0, position):
                key = (min(position, partner), max(position, partner))
                if key in seen_pairs:
                    continue
                seen_pairs.add(key)
            values[position] = frozenset(candidates)
        # The classic helper models two copies of each value and handles the
        # final one/two unknown positions. Don't force a completion midgame.
        active = [p for p in range(1, 2 * self.n + 1) if p not in self.removed]
        open_positions = [p for p in active if self.pair_map[p] == 0]
        if len(open_positions) not in (1, 2):
            return
        inferred = complete_open_positions(
            self.pair_map, active, values, unavailable_values=(),
            allow_uncertain=True)
        for position, candidates in inferred.items():
            self.possible_values[position] = set(candidates)

    def snapshot(self):
        """Return detached classic dual-array state."""
        return {
            "pair_map": self.pair_map.copy(),
            "possible_values": [sorted(values) for values in self.possible_values],
            "removed": sorted(self.removed),
        }


def public_state_from_observation(observation):
    """Replay shared public events in ``observation['history']`` into a snapshot."""
    if not isinstance(observation, dict):
        raise ValueError("observation must be a dictionary")
    n = observation.get("n")
    state = PublicCardState(n)
    history = observation.get("history")
    if not isinstance(history, list):
        raise ValueError("observation history must be a list")
    for index, event in enumerate(history, 1):
        if not isinstance(event, dict) or event.get("step") != index:
            raise ValueError("history must contain ordered public reveal events")
        if event.get("seat") not in (0, 1):
            raise ValueError("history event has an invalid seat")
        state.reveal(event.get("position"), event.get("value"))
        if len(state._pending) == 2:
            first_value, second_value = (state._pending[0][1], state._pending[1][1])
            state.settle(first_value == second_value,
                         (state._pending[0][0], state._pending[1][0]))
    # Observations can end between picks; preserve that pending reveal. Removed
    # positions are already determined from match events, not hidden board data.
    public_removed = observation.get("removed", [])
    if not isinstance(public_removed, list):
        raise ValueError("removed must be a list")
    if set(public_removed) != state.removed:
        raise ValueError("removed positions disagree with public history")
    return state.snapshot()
