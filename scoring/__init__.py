"""计分：四个模式（single / full × 玩家 / 魔女）各自的得分公式 + 最高分记录。"""
from . import records
from .formula import (BOARD_POWER, DECK_FACTOR, MODES, PLAYER_DIFF,
                      PLAYER_TIME_REF, RATIO_POWER, SCORING_VERSION,
                      SCORE_SCALE, STRICT_FACTOR, WITCH_DIFF, WITCH_TIME_REF,
                      player_factors, player_score, theoretical_turns,
                      witch_factors, witch_score)

__all__ = [
    "BOARD_POWER",
    "DECK_FACTOR",
    "MODES",
    "PLAYER_DIFF",
    "PLAYER_TIME_REF",
    "RATIO_POWER",
    "SCORING_VERSION",
    "SCORE_SCALE",
    "STRICT_FACTOR",
    "WITCH_DIFF",
    "WITCH_TIME_REF",
    "player_factors",
    "player_score",
    "records",
    "theoretical_turns",
    "witch_factors",
    "witch_score",
]
