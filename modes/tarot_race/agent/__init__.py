"""塔罗竞速 public-observation agents."""
from .random_player import RandomPlayer
from .two_ply_greedy import TwoPlyGreedyRacePolicy

__all__ = ["RandomPlayer", "TwoPlyGreedyRacePolicy"]
