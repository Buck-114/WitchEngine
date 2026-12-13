"""计分测试：理论回合数、实际/理论比值、四个模式、三条要求。

三条要求（对公式做解析检查，另用实测回合数做一组相邻参数的检查）：

1. 同一组参数，玩家强度越高分越高；
2. 同一个玩家强度，参数越难（n 越大、时间越短、对手越强）分越高；
3. 相邻参数之间，强玩家在弱参数上的分和弱玩家在强参数上的分有重合带。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scoring import (  # noqa: E402
    DECK_FACTOR,
    MODES,
    STRICT_FACTOR,
    player_factors,
    player_score,
    theoretical_turns,
    witch_factors,
    witch_score,
)


# 功能：理论回合数：单次配对 (n+1)//2+3，完全配对 (5n-1)//2。
def check_theoretical():
    assert theoretical_turns("single", 3) == 5
    assert theoretical_turns("single", 8) == 7
    assert theoretical_turns("single", 22) == 14
    assert theoretical_turns("full", 4) == 9
    assert theoretical_turns("full", 8) == 19
    assert theoretical_turns("full", 22) == 54
    for n in (3, 4, 5, 8, 12, 22):
        assert theoretical_turns("single", n) < theoretical_turns("full", n)


# 功能：四个模式都能算，且只走各自的计分轨道。
def check_four_modes():
    for mode in MODES:
        assert player_score(mode, 8, 2.0, 4, 7) > 0
        assert witch_score(mode, 8, 3.0, 2, 4) > 0
    # 两个模式共用公式：n / 时间 / 难度 / 比值都相同时分相同（各自单独记录）。
    assert player_score("full", 8, 2.0, 4, 19) == \
        player_score("single", 8, 2.0, 4, 7)


# 功能：得分 = 1000 × n × (理论/实际) × 时间 × 对手（倍率都取整）。
def check_shape():
    # 单次 n=4：理论回合 5；观察 2 秒 -> 10/2 = 5 倍。
    assert player_score("single", 4, 2.0, 0, 5) == 20000
    # 观察 10 秒 -> 10/10 = 1 倍。
    assert player_score("single", 4, 10.0, 0, 5) == 4000
    # 实际回合翻倍 -> 理论/实际 = 1/2。
    assert player_score("single", 4, 2.0, 0, 10) == 10000
    # 魔女档位 4 -> ×1.5^4 = ×5.0625。
    assert player_score("single", 4, 2.0, 4, 5) == 20000 * 1.5 ** 4
    # 时间越短分越高 / 对手越强分越高。
    assert player_score("single", 4, 1.0, 0, 5) > \
        player_score("single", 4, 2.0, 0, 5)
    assert player_score("single", 4, 2.0, 4, 5) > \
        player_score("single", 4, 2.0, 0, 5)
    # 魔女：n=8 理论回合 7，反应 3 秒 -> 30/3 = 10 倍，玩家档位 2 -> ×2.25。
    assert witch_score("single", 8, 3.0, 2, 7) == 180000


# 功能：牌组 ×2、严格 ×1.5 只作用于玩家模式。
def check_extra_factors():
    v = theoretical_turns("single", 4)
    plain = player_score("single", 4, 2.0, 2, v)
    fancy = player_score("single", 4, 2.0, 2, v, deck=1)
    strict = player_score("single", 4, 2.0, 2, v, strict=True)
    assert abs(fancy - plain * DECK_FACTOR) < 1e-6
    assert abs(strict - plain * STRICT_FACTOR) < 1e-6
    assert abs(player_score("single", 4, 2.0, 2, v, deck=1, strict=True)
               - plain * DECK_FACTOR * STRICT_FACTOR) < 1e-6
    factors = player_factors(4, 2.0, 2, deck=1, strict=True)
    assert factors["deck"] == DECK_FACTOR
    assert factors["strict"] == STRICT_FACTOR
    assert factors["total"] > player_factors(4, 2.0, 2)["total"]


# 功能：要求 1：同一组参数，玩家强度越高分越高。
def check_player_strength():
    for mode in ("single", "full"):
        v = theoretical_turns(mode, 8)
        base = player_score(mode, 8, 2.0, 3, v)
        assert player_score(mode, 8, 2.0, 3, v + 2) < base < \
            player_score(mode, 8, 2.0, 3, v - 1)
    for mode in ("single", "full"):
        v = theoretical_turns(mode, 8)
        assert witch_score(mode, 8, 3.0, 4, v) > \
            witch_score(mode, 8, 3.0, 2, v) > \
            witch_score(mode, 8, 3.0, 0, v)
        # 拖得越久，魔女分越高
        assert witch_score(mode, 8, 3.0, 2, v + 2) > \
            witch_score(mode, 8, 3.0, 2, v)


# 功能：要求 2：参数越难（n 越大、时间越短、对手越强）分越高。
def check_harder_parameters():
    for mode in ("single", "full"):
        for n in (3, 4, 5, 6, 8, 9, 12, 15, 18, 20, 22):
            v_new = theoretical_turns(mode, n)
            v_old = theoretical_turns(mode, n - 1)
            assert player_score(mode, n, 2.0, 2, v_new) > \
                player_score(mode, n - 1, 2.0, 2, v_old), (mode, n)
            assert witch_score(mode, n, 3.0, 2, v_new) > \
                witch_score(mode, n - 1, 3.0, 2, v_old), (mode, n)
        v = theoretical_turns(mode, 8)
        for obs in (0.3, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0):
            assert player_score(mode, 8, obs, 2, v) > \
                player_score(mode, 8, obs * 1.5, 2, v), (mode, obs)
        for reaction in (2, 3, 5, 10, 20, 30):
            assert witch_score(mode, 8, reaction, 2, v) > \
                witch_score(mode, 8, reaction + 1, 2, v), (mode, reaction)
        for difficulty in (1, 2, 3, 4):
            assert player_score(mode, 8, 2.0, difficulty, v) > \
                player_score(mode, 8, 2.0, difficulty - 1, v), mode
            assert witch_score(mode, 8, 3.0, difficulty, v) > \
                witch_score(mode, 8, 3.0, difficulty - 1, v), mode


# 功能：倍率各项随参数单调（不含比值）。
def check_factors():
    for difficulty in (1, 2, 3, 4):
        assert player_factors(8, 2.0, difficulty)["total"] > \
            player_factors(8, 2.0, difficulty - 1)["total"]
        assert witch_factors(8, 3.0, difficulty)["total"] > \
            witch_factors(8, 3.0, difficulty - 1)["total"]
    assert player_factors(9, 2.0, 2)["n"] > player_factors(8, 2.0, 2)["n"]
    assert player_factors(8, 1.0, 2)["t"] > player_factors(8, 2.0, 2)["t"]
    assert witch_factors(8, 2.0, 2)["t"] > witch_factors(8, 3.0, 2)["t"]
    assert witch_factors(9, 3.0, 2)["n"] > witch_factors(8, 3.0, 2)["n"]


# 功能：要求 3：单个参数只差一档时，两边的 [休闲难度得分, 地狱难度得分]
#        区间重叠。
# 说明：区间两端用实测回合数当模型——玩家模式（地狱玩家）在魔女档位 0 / 4
#      下约 1.74n / 2.375n 步；魔女模式（普通魔女）在 AI 玩家档位 0 / 4 下
#      约 4.3 / 3.75 回合（n=8），随 n 线性放大。
def check_overlap():
    def player_interval(n, obs):
        weak = player_score("full", n, obs, 0, 1.74 * n)
        strong = player_score("full", n, obs, 4, 2.375 * n)
        return weak, strong

    def witch_interval(n, reaction):
        weak = witch_score("single", n, reaction, 0, 4.3 * n / 8)
        strong = witch_score("single", n, reaction, 4, 3.75 * n / 8)
        return weak, strong

    def overlap(first, second):
        assert first[0] <= first[1] and second[0] <= second[1]
        assert not (first[1] < second[0] or second[1] < first[0]), (
            first, second)

    for n in (4, 5, 6, 8):
        overlap(player_interval(n, 2.0), player_interval(n + 1, 2.0))
        overlap(witch_interval(n, 3.0), witch_interval(n + 1, 3.0))
    for obs in (0.5, 1.0, 2.0, 3.0, 5.0, 10.0):
        overlap(player_interval(8, obs), player_interval(8, obs / 1.5))
    for reaction in (3.0, 5.0, 10.0):
        overlap(witch_interval(8, reaction),
                witch_interval(8, reaction / 1.5))


# 功能：测试入口。
def main():
    failed = 0
    for name, check in (("theoretical", check_theoretical),
                        ("four_modes", check_four_modes),
                        ("shape", check_shape),
                        ("extra_factors", check_extra_factors),
                        ("player_strength", check_player_strength),
                        ("harder_parameters", check_harder_parameters),
                        ("factors", check_factors),
                        ("overlap", check_overlap)):
        try:
            check()
        except AssertionError as error:
            failed += 1
            print(f"FAIL {name}: {error}")
        else:
            print(f"OK   {name}")
    print("all passed" if failed == 0 else f"{failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
