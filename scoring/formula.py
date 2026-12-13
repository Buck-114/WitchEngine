"""四个模式的计分：先拿实际回合数和理论回合数比，再乘参数难度。

理论回合数（最优玩家的最坏情况）：

* 单次配对：``(n+1)//2 + 3``（n≥3 时就是精确的最小最大；地狱玩家每局都打到它）；
* 完全配对：``(5n-1)//2``（n≥2 的精确最小值）。

分数（倍率都取整倍数）：

```
玩家   ratio = 理论回合 / 实际回合      (>1 = 比理论还快)
       得分  = 1000 × n × ratio × (10 / 观察时间) × 1.5^魔女档位
               × (非简化牌组 2) × (严格计时 1.5)
魔女   ratio = 实际回合 / 理论回合      (>1 = 拖过了理论最坏)
       得分  = 1000 × n × ratio × (30 / 反应时间) × 1.5^玩家档位
```

这样 n 只走“棋盘规模”一个正贡献，实际回合数只出现在和理论回合数的比值
里，不会出现“n 和回合数一起涨、各加一次分”的双重计数。

三条要求（``tests/test_scoring.py`` 会验证）：

1. 同一组参数，玩家强度越高分越高；
2. 同一个玩家强度，参数越难（n 越大、时间越短、对手越强）分越高；
3. 单个参数只差一档时，两边的 ``[休闲得分, 地狱得分]`` 区间有重叠。
"""

SCORING_VERSION = 4

MODES = ("single", "full", "witch_single", "witch_full")

# 棋盘规模分 / 实际回合数比值的指数（都是 1 次方，倍率尽量整）。
BOARD_POWER = 1.0
RATIO_POWER = 1.0

# 时间因子：10 / 观察时间、30 / 反应时间（取最大值时正好是 ×1）。
PLAYER_TIME_REF = 10.0
WITCH_TIME_REF = 30.0

# 对手强度：每档 ×1.5（玩家模式的魔女档位 / 魔女模式的玩家档位）。
WITCH_DIFF = (1.0, 1.5, 2.25, 3.375, 5.0625)
PLAYER_DIFF = (1.0, 1.5, 2.25, 3.375, 5.0625)

# 只影响真人的设置：非简化牌组 / 严格计时（只作用于玩家模式）。
DECK_FACTOR = 2.0
STRICT_FACTOR = 1.5

SCORE_SCALE = 1000.0


# 作用：理论回合数（最优玩家的最坏情况）。
# 输入：mode single / full；n 对数。
# 输出：回合数。
def theoretical_turns(mode, n):
    n = max(int(n), 1)
    if mode == "full":
        return max(1, (5 * n - 1) // 2)
    return max(1, (n + 1) // 2 + 3)


# 作用：玩家模式的倍率各项（设置页显示倍率用）。
# 输入：n 对数；obs_time 观察时间；witch_difficulty 魔女档位下标；
#       deck 牌组下标；strict 是否严格计时。
# 输出：{"n", "t", "diff", "deck", "strict", "total"}。
def player_factors(n, obs_time, witch_difficulty, deck=0, strict=False):
    n_f = max(int(n), 1) ** BOARD_POWER
    t_f = PLAYER_TIME_REF / max(float(obs_time), 0.1)
    index = max(0, min(len(WITCH_DIFF) - 1, int(witch_difficulty)))
    d_f = WITCH_DIFF[index]
    deck_f = DECK_FACTOR if int(deck or 0) != 0 else 1.0
    strict_f = STRICT_FACTOR if strict else 1.0
    return {"n": n_f, "t": t_f, "diff": d_f, "deck": deck_f,
            "strict": strict_f,
            "total": n_f * t_f * d_f * deck_f * strict_f}


# 作用：玩家模式的单局得分。
# 输入：mode single / full；n 对数；obs_time 观察时间；
#       witch_difficulty 魔女档位下标；steps 回合数；deck 牌组；
#       strict 是否严格计时。
# 输出：得分（float）。
def player_score(mode, n, obs_time, witch_difficulty, steps, deck=0,
                 strict=False):
    v = theoretical_turns(mode, n)
    ratio = v / max(1, int(steps))
    score = (SCORE_SCALE * max(int(n), 1) ** BOARD_POWER
             * ratio ** RATIO_POWER)
    score *= PLAYER_TIME_REF / max(float(obs_time), 0.1)
    index = max(0, min(len(WITCH_DIFF) - 1, int(witch_difficulty)))
    score *= WITCH_DIFF[index]
    if int(deck or 0) != 0:
        score *= DECK_FACTOR
    if strict:
        score *= STRICT_FACTOR
    return score


# 作用：魔女模式的倍率各项（设置页显示倍率用）。
# 输入：n 对数；reaction 反应时间；player_difficulty 玩家档位下标。
# 输出：{"n", "t", "diff", "total"}。
def witch_factors(n, reaction, player_difficulty):
    n_f = max(int(n), 1) ** BOARD_POWER
    t_f = WITCH_TIME_REF / max(float(reaction), 0.1)
    index = max(0, min(len(PLAYER_DIFF) - 1, int(player_difficulty)))
    d_f = PLAYER_DIFF[index]
    return {"n": n_f, "t": t_f, "diff": d_f,
            "total": n_f * t_f * d_f}


# 作用：魔女模式的单局得分。
# 输入：mode single / full；n 对数；reaction 反应时间；
#       player_difficulty 玩家档位下标；turns 实际回合数。
# 输出：得分（float）。
def witch_score(mode, n, reaction, player_difficulty, turns):
    v = theoretical_turns(mode, n)
    ratio = max(1, int(turns)) / v
    score = (SCORE_SCALE * max(int(n), 1) ** BOARD_POWER
             * ratio ** RATIO_POWER)
    score *= WITCH_TIME_REF / max(float(reaction), 0.1)
    index = max(0, min(len(PLAYER_DIFF) - 1, int(player_difficulty)))
    return score * PLAYER_DIFF[index]
