"""Mode-specific TarotRace bot tiers and public-policy factories."""
from pathlib import Path

RACE_AGENT_TIERS = (
    "简单", "普通", "困难", "地狱", "进度贪心", "关系学习",
)
RACE_CLASSIC_TIER_COUNT = 4
MAX_RACE_AGENT_TIER = len(RACE_AGENT_TIERS) - 1
_CONTINUATION_MODEL = (
    Path(__file__).resolve().parents[3] / "artifacts" /
    "race_dual_continuation_v2" / "relational_final.npz")


def make_public_race_agent(tier, seed=0):
    """Build one public-observation policy for a TarotRace-only tier."""
    if (type(tier) is not int or
            not RACE_CLASSIC_TIER_COUNT <= tier <= MAX_RACE_AGENT_TIER):
        raise ValueError("tier is not a public TarotRace agent tier")
    if tier == RACE_CLASSIC_TIER_COUNT:
        from modes.tarot_race.agent.teachers import ProgressGreedyRacePolicy
        return ProgressGreedyRacePolicy(seed=seed)
    from modes.tarot_race.relational import Policy
    return Policy(_CONTINUATION_MODEL, seed=seed)
