"""两回合联机对局的规则：合并参数、划拳、比较输赢。

双方各自选一套“玩家的偏好”（n / 配对方式 / 观察时间 / 观察模式 / 反应时间），
然后：

1. 数值项按“哪种平均更合理”逐项合并：n 是张数，用**算术平均**（4 对和
   16 对取平均 10，再吸附到最近的已有档位 9 对）；观察时间 / 反应时间比的
   是倍数，用**几何平均**（1 秒和 4 秒取 2 秒），再吸附到已有档位；
   两边一样接近时选难度低的那个。''MERGE_MODES'' 里改一个字母就能换成
   另一种平均；
2. 离散项（配对方式、观察模式）用划拳胜者的；
3. 划拳胜者第一回合当玩家，输者第二回合当玩家；
4. 比输赢：先比“当玩家时用了多少回合”（少者胜），回合一样再比“当玩家时用了
   多少秒”（少者胜），还一样就算平局。
"""
import math

PROFILE_KEYS = ("n", "mode", "obs_time", "strict", "reaction", "assist")

# 联机参数最终要落回游戏里已有的档位。和 game/config.py 的
# N_CHOICES / OBS_TIMES / NET_REACTION_TIMES 保持一致。
N_CHOICES = (2, 3, 4, 5, 6, 7, 8, 9, 12, 15, 18, 20, 22)
OBS_TIME_CHOICES = (0.1, 0.3, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0)
REACTION_CHOICES = (2.0, 4.0, 6.0, 10.0, 20.0, 40.0, 60.0)

# 各数值的合并方式：gm 几何平均 / am 算术平均。
MERGE_MODES = {
    "n": "am",
    "obs_time": "gm",
    "reaction": "gm",
}

# 各项取值范围（合并后夹一下）。
PROFILE_LIMITS = {
    "n": (2, 22),
    "obs_time": (0.1, 10.0),
    "reaction": (2.0, 60.0),
}

RPS_CHOICES = ("rock", "scissors", "paper")
RPS_NAMES = {"rock": "石头", "scissors": "剪刀", "paper": "布"}
RPS_BEATS = {"rock": "scissors", "scissors": "paper", "paper": "rock"}

TIME_EPSILON = 0.05


# 作用：默认的偏好。
# 输出：dict。
# 输入：无。
def default_profile():
    return {
        "n": 4,
        "mode": "single",
        "obs_time": 2.0,
        "strict": False,
        "reaction": 3.0,
        "assist": False,
    }


# 作用：规范化一份偏好（夹取值、补默认项）。
# 输入：profile 原始偏好。
# 输出：dict。
def clean_profile(profile):
    merged = default_profile()
    merged.update(profile or {})
    for key, (low, high) in PROFILE_LIMITS.items():
        if key == "n":
            merged[key] = max(low, min(high, int(merged[key])))
        else:
            merged[key] = max(low, min(high, float(merged[key])))
    if merged["mode"] not in ("single", "full"):
        merged["mode"] = "single"
    merged["strict"] = bool(merged["strict"])
    merged["assist"] = bool(merged.get("assist"))
    return merged


# 作用：按方式合并一个数值项。
# 输入：key 项名；first / second 两边选的值。
# 输出：float。
def merge_value(key, first, second):
    first = float(first)
    second = float(second)
    if MERGE_MODES.get(key, "gm") == "am":
        value = (first + second) / 2.0
    else:
        value = math.sqrt(max(0.0, first * second))
    low, high = PROFILE_LIMITS[key]
    return max(low, min(high, value))


# 作用：把平均值吸附到最近的已有档位。
# 输入：value 平均值；choices 档位；easier_lower True 表示数值越小越简单
#      （n），False 表示数值越大越简单（观察 / 反应时间）。
# 说明：两边一样接近时选难度低的那个，避免联机把参数抬到更难的一档。
# 输出：对应操作的结果；无显式结果时为 None。
def snap_choice(value, choices, easier_lower):
    value = float(value)
    distances = [(abs(value - choice), choice) for choice in choices]
    nearest = min(distance for distance, _choice in distances)
    candidates = [choice for distance, choice in distances
                  if abs(distance - nearest) < 1e-9]
    return min(candidates) if easier_lower else max(candidates)


# 作用：合并两份偏好。
# 输入：first / second 两份偏好；winner "first" / "second"（划拳胜者）。
# 输出：合并后的设置 dict（n / mode / obs_time / strict / reaction）。
def merge_profiles(first, second, winner):
    first = clean_profile(first)
    second = clean_profile(second)
    winner_profile = first if winner == "first" else second
    n = snap_choice(merge_value("n", first["n"], second["n"]),
                    N_CHOICES, easier_lower=True)
    obs_time = snap_choice(
        merge_value("obs_time", first["obs_time"], second["obs_time"]),
        OBS_TIME_CHOICES, easier_lower=False)
    reaction = snap_choice(
        merge_value("reaction", first["reaction"], second["reaction"]),
        REACTION_CHOICES, easier_lower=False)
    return {
        "n": int(n),
        "mode": winner_profile["mode"],
        "strict": bool(winner_profile["strict"]),
        "obs_time": float(obs_time),
        "reaction": float(reaction),
        "assist": bool(first["assist"] or second["assist"]),
    }


# 作用：划拳判定。
# 输入：first / second 各自出的拳。
# 输出："first" / "second" / "draw"。
def rps_result(first, second):
    if first not in RPS_BEATS or second not in RPS_BEATS:
        return "draw"
    if first == second:
        return "draw"
    return "first" if RPS_BEATS[first] == second else "second"


# 作用：比较两份“当玩家”的成绩。
# 输入：first / second 各 {"turns", "time"}。
# 输出：1 表示 first 赢，-1 表示 second 赢，0 平。
def compare_results(first, second):
    if first["turns"] != second["turns"]:
        return 1 if first["turns"] < second["turns"] else -1
    if abs(first["time"] - second["time"]) > TIME_EPSILON:
        return 1 if first["time"] < second["time"] else -1
    return 0
