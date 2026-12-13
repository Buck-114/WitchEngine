"""Build public-only observations for TarotRace gameplay agents."""
from copy import deepcopy

from modes.tarot_race.public_state import PublicCardState


class PublicRaceObserver:
    """Track shared reveals and expose detached public decision snapshots."""

    def __init__(self, n):
        self.n = n
        self.state = PublicCardState(n)
        self.history = []
        self.memory = {}

    def reveal(self, seat, turn, position, value):
        """Record one card after its value has been revealed to all players."""
        self.state.reveal(position, value)
        step = len(self.history) + 1
        event = {
            "step": step,
            "turn": turn,
            "seat": seat,
            "position": position,
            "value": value,
        }
        self.history.append(event)
        self.memory[position] = {"value": value, "seen_step": step}

    def settle(self, matched, pair):
        """Apply the publicly visible result of the current two-card turn."""
        self.state.settle(bool(matched), pair)

    def observe(self, game, target_score):
        """Return only public game fields plus the tracked public card state."""
        removed = set(self.state.removed)
        legal = [position for position in range(1, 2 * self.n + 1)
                 if position not in removed and
                 not (game.phase == "second" and position == game.first)]
        first = (None if game.phase != "second" else
                 {"position": game.first, "value": game.first_value})
        steps = len(self.history)
        memory = [
            {
                "position": position,
                "value": item["value"],
                "seen_step": item["seen_step"],
                "age": steps - item["seen_step"],
                "removed": position in removed,
            }
            for position, item in sorted(self.memory.items())
        ]
        return {
            "n": self.n,
            "target_score": target_score,
            "turn": game.turn,
            "phase": game.phase,
            "scores": list(game.scores),
            "fate": game.fate_value,
            "claimed": [list(values) for values in game.claimed],
            "removed": sorted(removed),
            "first": first,
            "steps": steps,
            "steps_remaining": max(0, 512 - steps),
            "turns": game.step_count,
            "legal_actions": legal,
            "action_mask": [position in legal
                            for position in range(1, 2 * self.n + 1)],
            "history": deepcopy(self.history),
            "memory": memory,
            "card_state": self.state.snapshot(),
            "terminated": bool(game.over),
            "truncated": False,
            "winner": game.winner,
        }
