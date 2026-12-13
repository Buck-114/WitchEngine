"""卡牌记忆（U / P / D）：所有模式的自动标注共用。

- **U**：未知；
- **P**：一组两张牌，只记得“这两个值”（顺序不保证）——没配上的两张牌；
- **D**：已经确定的一张牌。

翻牌会更新记忆；有窥视的模式还能把 U / P 推成 D。辅助记忆开启后，画面照着
这份记忆画幽灵数字。
"""


# 功能：管理牌位的未知、成对和确定记忆。
# 输入：无构造参数；通过方法接收牌位和牌值。
# 输出：维护牌位记忆及已移除牌值的对象。
class CardMemory:
    """位置 -> U / P / D。"""

    # 功能：初始化空的牌位记忆和移除记录。
    # 输入：无额外参数。
    # 输出：无返回值；建立两个空容器。
    def __init__(self):
        self.entries = {}       # position -> {"state": "D"/"P", ...}
        self.removed_values = []  # 已收走牌的牌值（每张一条，补全时当“不可用”）

    # 功能：查询牌位的记忆状态。
    # 输入：牌位 position。
    # 输出：状态字符串 U、P 或 D。
    def status(self, position):
        entry = self.entries.get(position)
        return entry["state"] if entry else "U"

    # 功能：查询已确定的牌值。
    # 输入：牌位 position。
    # 输出：D 状态的牌值；未确定时为 None。
    def value(self, position):
        entry = self.entries.get(position)
        if entry is not None and entry["state"] == "D":
            return entry["value"]
        return None

    # 功能：查询成对记忆的候选牌值。
    # 输入：牌位 position。
    # 输出：P 状态的候选值元组；其他状态为空元组。
    def possible(self, position):
        entry = self.entries.get(position)
        if entry is not None and entry["state"] == "P":
            return entry["values"]
        return ()

    # 功能：记录翻牌值，并在候选匹配时确定同组搭档。
    # 输入：牌位 position 和观察到的牌值 value。
    # 输出：无返回值；更新该牌或整组的确定记忆。
    def observe(self, position, value):
        position, value = int(position), int(value)
        entry = self.entries.get(position)
        if entry is not None and entry["state"] == "P":
            values = entry["values"]
            if value in values:
                partner = values[1] if value == values[0] else values[0]
                self._determine_pair(entry["cells"], position, value, partner)
                return
        self.entries[position] = {"state": "D", "value": value}

    # 功能：记录窥视值，并在候选匹配时确定同组搭档。
    # 输入：牌位 position 和窥视到的牌值 value。
    # 输出：无返回值；更新或纠正确定记忆。
    def peek(self, position, value):
        position, value = int(position), int(value)
        entry = self.entries.get(position)
        if entry is not None and entry["state"] == "P":
            values = entry["values"]
            if value in values:
                partner = values[1] if value == values[0] else values[0]
                self._determine_pair(entry["cells"], position, value, partner)
                return
        self.entries[position] = {"state": "D", "value": value}

    # 功能：将成对记忆中的两张牌确定为已知值。
    # 输入：组内牌位 cells、当前牌位 position 及两张牌值。
    # 输出：无返回值；将组内牌位更新为 D 状态。
    def _determine_pair(self, cells, position, value, partner_value):
        for cell in cells:
            if cell == position:
                self.entries[cell] = {"state": "D", "value": value}
            else:
                self.entries[cell] = {"state": "D", "value": partner_value}

    # 功能：将未配对的两张牌记录为共享候选组。
    # 输入：两个牌位 first、second 及对应的两个牌值。
    # 输出：无返回值；两个牌位共享同一份 P 状态记录。
    def pair(self, first, second, first_value, second_value):
        values = tuple(sorted((int(first_value), int(second_value))))
        entry = {"state": "P", "values": values,
                 "cells": (int(first), int(second))}
        self.entries[int(first)] = entry
        self.entries[int(second)] = entry

    # 功能：清除已移除牌位的记忆，成对记录整组清除。
    # 输入：已移除牌位的可迭代对象 removed。
    # 输出：无返回值；删除相关记忆并记录其中的牌值。
    def prune(self, removed):
        removed = set(removed)
        recorded = set()
        for position in list(self.entries):
            entry = self.entries.get(position)
            if entry is None:
                continue
            cells = entry.get("cells", (position,))
            if position in removed or any(cell in removed for cell in cells):
                if id(entry) not in recorded:
                    recorded.add(id(entry))
                    if entry["state"] == "D":
                        self.removed_values.append(entry["value"])
                    else:
                        self.removed_values.extend(entry["values"])
                for cell in cells:
                    self.entries.pop(cell, None)

    # 功能：清空牌位记忆和已移除牌值。
    # 输入：无额外参数。
    # 输出：无返回值；两个记录容器均被清空。
    def clear(self):
        self.entries.clear()
        self.removed_values.clear()

    # 功能：将记忆转换为画面上的牌值标注。
    # 输入：牌组 deck 和接收牌值、牌组的转换函数 to_display。
    # 输出：{牌位: 显示数字元组} 字典。
    def display_marks(self, deck, to_display):
        marks = {}
        for position, entry in self.entries.items():
            if entry["state"] == "D":
                marks[position] = (to_display(entry["value"], deck),)
            else:
                marks[position] = tuple(
                    to_display(value, deck) for value in entry["values"])
        return marks


    # 功能：扣除已知及移除牌值，尝试补全剩余一至两个未知牌位。
    # 输入：场上牌位 active_positions 和牌对数 n（1..n 各两张）。
    # 输出：{牌位: 推导值集合}，无法补全时为空字典；同步更新记忆。
    def complete(self, active_positions, n):
        active = [int(position) for position in active_positions]
        open_positions = [position for position in active
                          if self.status(position) == "U"]
        if not open_positions or len(open_positions) > 2:
            return {}
        remaining = []
        for value in range(1, int(n) + 1):
            remaining.extend((value, value))
        for position in range(1, 2 * int(n) + 1):
            entry = self.entries.get(position)
            if entry is None:
                continue
            values = ((entry["value"],) if entry["state"] == "D"
                      else entry["values"])
            for value in values:
                if value in remaining:
                    remaining.remove(value)
        for value in self.removed_values:
            if value in remaining:
                remaining.remove(value)
        if len(remaining) != len(open_positions):
            return {}
        if len(open_positions) == 2:
            first, second = open_positions
            first_value, second_value = remaining
            if first_value == second_value:
                self.entries[first] = {"state": "D", "value": first_value}
                self.entries[second] = {"state": "D", "value": second_value}
            else:
                self.pair(first, second, first_value, second_value)
            return {first: frozenset([first_value]),
                    second: frozenset([second_value])}
        position = open_positions[0]
        self.entries[position] = {"state": "D", "value": remaining[0]}
        return {position: frozenset([remaining[0]])}
