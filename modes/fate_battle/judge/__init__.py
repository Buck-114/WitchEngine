"""命运对战评测机：行动条、三牌位、星辰技能、命运裁判和淘汰。"""
from .game import FateBattleGame
from .traits import CARD_TRAITS, apply_trait

__all__ = ["CARD_TRAITS", "FateBattleGame", "apply_trait"]
