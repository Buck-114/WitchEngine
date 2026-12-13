"""Pure conversions between internal card values and printed labels."""

DECK_SIMPLE = 0


# 作用：判断牌组是否使用从零开始的奥秘编号。
# 输入：deck 牌组标识。
# 输出：布尔值。
def _uses_arcana_numbers(deck):
    # Import only when converting so importing a mode core stays UI-independent.
    from game.assets import uses_arcana_numbers
    return uses_arcana_numbers(deck)


# 作用：返回指定牌组可显示的数字范围。
# 输入：n 牌值数量；deck 牌组标识。
# 输出：包含最小值和最大值的二元组。
def number_range(n, deck=DECK_SIMPLE):
    n = int(n)
    if _uses_arcana_numbers(deck):
        return 0, n - 1
    return 1, n


# 作用：将内部牌值转换为牌面数字。
# 输入：value 内部牌值；deck 牌组标识。
# 输出：牌面数字。
def to_display(value, deck=DECK_SIMPLE):
    value = int(value)
    return value - 1 if _uses_arcana_numbers(deck) else value


# 作用：将牌面数字转换为内部牌值。
# 输入：number 牌面数字；deck 牌组标识。
# 输出：内部牌值。
def from_display(number, deck=DECK_SIMPLE):
    number = int(number)
    return number + 1 if _uses_arcana_numbers(deck) else number
