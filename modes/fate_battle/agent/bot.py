"""命运对战人机：按困难 AI 的顺序找 case，回合不够就花星辰补。

case 顺序（和经典贪心的``困难``档一致）：``XX`` → ``XYXY`` → ``XXY`` →
``XYXZ`` → 翻未知牌。每个 case 有一个“最多还要几回合”：

- ``XX``：两张确定同值，1 回合；
- ``XYXY``：两组值集合相同，2 回合；
- ``XXY``：确定 X + 含 X 的组，2 回合（先赌组里那张，落空下一回合补）；
- ``XYXZ``：两组共享 X，3 回合。

人机难度决定能用哪些 case（顺序不变）：

- 简单：只有 ``XX``；
- 普通：``XX`` / ``XYXY`` / ``XXY``；
- 困难、地狱：全部。

回合头由对局决定：先找 case，再看“自己本轮还剩几次行动”够不够；不够就在
预算（剩余行动 + 剩余星辰）里先花 1 点星辰换 1 次行动，用掉这次再看局面，
还差就再换——不平白多换。
"""
import random

CASE_ORDER = ("XX", "XYXY", "XXY", "XYXZ")
# 每个 case 最多还要几回合才能把它消掉。
CASE_TURNS = {"XX": 1, "XYXY": 2, "XXY": 2, "XYXZ": 3}

# 人机难度：每一档允许使用的 case（顺序仍按 CASE_ORDER）。
# 简单只会 XX；普通 XX / XYXY / XXY；困难、地狱全都会。
TIER_CASES = {
    0: ("XX",),
    1: ("XX", "XYXY", "XXY"),
    2: ("XX", "XYXY", "XXY", "XYXZ"),
    3: ("XX", "XYXY", "XXY", "XYXZ"),
}


# 作用：按难度和共享记忆选择配对策略。
# 输入：memory 共享牌面记忆、seed 随机种子、tier 难度档位。
# 输出：FateBot 实例。
class FateBot:
    """会记牌、按 case 出牌的人机。"""

    # 作用：初始化实例状态、配置及所需随机源。
    # 输入：memory 共享牌面记忆、seed 随机种子、tier 难度档位。
    # 输出：无（返回 None）。
    def __init__(self, memory, seed=None, tier=2):
        self.memory = memory
        self.rng = random.Random(seed)
        self.tier = max(0, min(len(TIER_CASES) - 1, int(tier)))
        self.allowed = TIER_CASES[self.tier]
        # 回合头由对局挑好的 case：("XX"/"XYXY"/..., data)。
        self.plan_case = None
        # 本回合第二张该去哪一组赌。
        self.plan = None
        # 兼容画面 / 测试：本回合有没有在走 case（不是纯探索）。
        self.adventurous = False

    # 作用：兼容观察通知接口，共享记忆无需重复更新。
    # 输入：position 牌位置、value 数值。
    # 输出：无（返回 None）。
    def observe(self, position, value):
        return None

    # 作用：兼容移除通知接口，共享记忆由对局维护。
    # 输入：pair 两张牌的位置。
    # 输出：无（返回 None）。
    def mark_removed(self, pair):
        return None

    # 作用：兼容回合结束接口，不额外修改状态。
    # 输入：matched 是否配对成功、pair 两张牌的位置。
    # 输出：无（返回 None）。
    def end_turn(self, matched, pair):
        return None

    # 作用：整理存活位置中的确定牌与有效的不确定牌组。
    # 输入：active。
    # 输出：按值归类的确定位置字典和不确定组列表。
    def _known(self, active):
        determined = {}
        groups = []
        seen = set()
        for position, entry in self.memory.entries.items():
            if position not in active:
                continue
            if entry["state"] == "D":
                determined.setdefault(entry["value"], []).append(position)
            elif entry["state"] == "P":
                cells = entry["cells"]
                if cells in seen:
                    continue
                seen.add(cells)
                if not all(cell in active for cell in cells):
                    continue
                if not all(self.memory.entries.get(cell) is entry
                           for cell in cells):
                    continue
                groups.append(entry)
        for positions in determined.values():
            positions.sort()
        return determined, groups

    # 作用：按难度允许的优先级枚举配对策略，每种仅保留首个候选。
    # 输入：active_positions 可选牌位置。
    # 输出：策略名、所需回合数与策略数据组成的列表。
    def find_cases(self, active_positions):
        active = set(active_positions)
        determined, groups = self._known(active)
        cases = []
        # ① XX
        if "XX" in self.allowed:
            for value in sorted(determined):
                if len(determined[value]) >= 2:
                    cases.append(("XX", CASE_TURNS["XX"], {
                        "value": value, "positions": determined[value]}))
                    break
        # ② XYXY
        if "XYXY" in self.allowed:
            for first in range(len(groups)):
                found = None
                for second in range(first + 1, len(groups)):
                    if groups[first]["values"] == groups[second]["values"]:
                        found = groups[second]
                        break
                if found is not None:
                    cases.append(("XYXY", CASE_TURNS["XYXY"], {
                        "first": groups[first], "target": found}))
                    break
        # ③ XXY
        if "XXY" in self.allowed:
            for value in sorted(determined):
                found = None
                for entry in groups:
                    if value in entry["values"]:
                        found = entry
                        break
                if found is not None:
                    cases.append(("XXY", CASE_TURNS["XXY"], {
                        "value": value, "group": found,
                        "determined": determined[value]}))
                    break
        # ④ XYXZ
        if "XYXZ" in self.allowed:
            for first in range(len(groups)):
                found = None
                for second in range(first + 1, len(groups)):
                    if set(groups[first]["values"]) & set(
                            groups[second]["values"]):
                        found = groups[second]
                        break
                if found is not None:
                    shared = set(groups[first]["values"]) & set(
                        found["values"])
                    cases.append(("XYXZ", CASE_TURNS["XYXZ"], {
                        "first": groups[first], "target": found,
                        "shared": shared}))
                    break
        return cases

    # 作用：检查当前是否存在允许的配对策略。
    # 输入：active_positions 可选牌位置。
    # 输出：是否存在策略的布尔值。
    def has_case(self, active_positions):
        return bool(self.find_cases(active_positions))

    # 作用：执行预定配对策略，否则优先探索未知牌。
    # 输入：active_positions 可选牌位置、step 回合序号。
    # 输出：所选位置；无可用牌时为 None。
    def choose_first(self, active_positions, step):
        active = set(active_positions)
        if not active:
            return None
        self.plan = None
        plan_case, self.plan_case = self.plan_case, None
        if plan_case is None:
            cases = self.find_cases(active_positions)
            if cases:
                plan_case = (cases[0][0], cases[0][2])
        if plan_case is not None:
            case, data = plan_case
            self.adventurous = case != "EXPLORE"
            if case == "XX":
                self.plan = {"kind": "mate", "value": data["value"]}
                return data["positions"][0]
            if case == "XYXY":
                self.plan = {"kind": "group",
                             "target": data["target"]["cells"],
                             "values": data["target"]["values"]}
                return data["first"]["cells"][0]
            if case == "XXY":
                self.plan = {"kind": "mate", "value": data["value"]}
                return data["group"]["cells"][0]
            if case == "XYXZ":
                self.plan = {"kind": "group",
                             "target": data["target"]["cells"],
                             "values": data["target"]["values"]}
                return data["first"]["cells"][0]
        # ⑤ 翻未知牌
        self.adventurous = False
        unknown = [position for position in active
                   if self.memory.status(position) == "U"]
        if unknown:
            return self.rng.choice(unknown)
        return self.rng.choice(sorted(active))

    # 作用：优先匹配已知同值牌，再执行牌组猜测或探索。
    # 输入：active_positions 可选牌位置、first_position 首张牌位置、first_value 首张牌值。
    # 输出：所选位置；无可用牌时为 None。
    def choose_second(self, active_positions, first_position, first_value):
        active = [position for position in active_positions
                  if position != first_position]
        if not active:
            return None
        determined, _groups = self._known(set(active_positions))
        # 有同值的确定牌就配（第一张是 P 组时，记忆已经把它推成 D 了）
        mates = [position for position in determined.get(first_value, [])
                 if position != first_position]
        if mates:
            return mates[0]
        # 赌的 case：第一张从一组里翻出来，第二张去另一组赌同一个值
        plan, self.plan = self.plan, None
        if plan is not None and plan["kind"] == "group":
            if first_value in plan["values"]:
                target = [position for position in plan["target"]
                          if position in active]
                if target:
                    return self.rng.choice(target)
        unknown = [position for position in active
                   if self.memory.status(position) == "U"]
        if unknown:
            return self.rng.choice(unknown)
        return self.rng.choice(active)
