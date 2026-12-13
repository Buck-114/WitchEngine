"""78 间房：22 张大阿卡纳 + 56 张小阿卡纳（14 个间隔 3 间 + 7 个间隔 2 间）。

小牌顺序：宝剑 A–K、星币 A–K、圣杯 A–K、权杖 A–K。
每间当前都放怪物，血量按房间序号线性增长。
"""

MAJORS = [
    ("The Fool", "01_The_Fool"),
    ("The Magician", "02_The_Magician"),
    ("The High Priestess", "03_The_High_Priestess"),
    ("The Empress", "04_The_Empress"),
    ("The Emperor", "05_The_Emperor"),
    ("The Hierophant", "06_The_Hierophant"),
    ("The Lovers", "07_The_Lovers"),
    ("The Chariot", "08_The_Chariot"),
    ("Strength", "09_Strength"),
    ("The Hermit", "10_The_Hermit"),
    ("The Wheel of Fortune", "11_The_Wheel_of_Fortune"),
    ("Justice", "12_Justice"),
    ("The Hanged Man", "13_The_Hanged_Man"),
    ("Death", "14_Death"),
    ("Temperance", "15_Temperance"),
    ("The Devil", "16_The_Devil"),
    ("The Tower", "17_The_Tower"),
    ("The Star", "18_The_Star"),
    ("The Moon", "19_The_Moon"),
    ("The Sun", "20_The_Sun"),
    ("Judgement", "21_Judgement"),
    ("The World", "22_The_World"),
]

MINORS = [
    ("Ace of Swords", "23_Ace_of_Swords", "Swords"),
    ("Two of Swords", "24_Two_of_Swords", "Swords"),
    ("Three of Swords", "25_Three_of_Swords", "Swords"),
    ("Four of Swords", "26_Four_of_Swords", "Swords"),
    ("Five of Swords", "27_Five_of_Swords", "Swords"),
    ("Six of Swords", "28_Six_of_Swords", "Swords"),
    ("Seven of Swords", "29_Seven_of_Swords", "Swords"),
    ("Eight of Swords", "30_Eight_of_Swords", "Swords"),
    ("Nine of Swords", "31_Nine_of_Swords", "Swords"),
    ("Ten of Swords", "32_Ten_of_Swords", "Swords"),
    ("Page of Swords", "33_Page_of_Swords", "Swords"),
    ("Knight of Swords", "34_Knight_of_Swords", "Swords"),
    ("Queen of Swords", "35_Queen_of_Swords", "Swords"),
    ("King of Swords", "36_King_of_Swords", "Swords"),
    ("Ace of Pentacles", "37_Ace_of_Pentacles", "Pentacles"),
    ("Two of Pentacles", "38_Two_of_Pentacles", "Pentacles"),
    ("Three of Pentacles", "39_Three_of_Pentacles", "Pentacles"),
    ("Four of Pentacles", "40_Four_of_Pentacles", "Pentacles"),
    ("Five of Pentacles", "41_Five_of_Pentacles", "Pentacles"),
    ("Six of Pentacles", "42_Six_of_Pentacles", "Pentacles"),
    ("Seven of Pentacles", "43_Seven_of_Pentacles", "Pentacles"),
    ("Eight of Pentacles", "44_Eight_of_Pentacles", "Pentacles"),
    ("Nine of Pentacles", "45_Nine_of_Pentacles", "Pentacles"),
    ("Ten of Pentacles", "46_Ten_of_Pentacles", "Pentacles"),
    ("Page of Pentacles", "47_Page_of_Pentacles", "Pentacles"),
    ("Knight of Pentacles", "48_Knight_of_Pentacles", "Pentacles"),
    ("Queen of Pentacles", "49_Queen_of_Pentacles", "Pentacles"),
    ("King of Pentacles", "50_King_of_Pentacles", "Pentacles"),
    ("Ace of Cups", "51_Ace_of_Cups", "Cups"),
    ("Two of Cups", "52_Two_of_Cups", "Cups"),
    ("Three of Cups", "53_Three_of_Cups", "Cups"),
    ("Four of Cups", "54_Four_of_Cups", "Cups"),
    ("Five of Cups", "55_Five_of_Cups", "Cups"),
    ("Six of Cups", "56_Six_of_Cups", "Cups"),
    ("Seven of Cups", "57_Seven_of_Cups", "Cups"),
    ("Eight of Cups", "58_Eight_of_Cups", "Cups"),
    ("Nine of Cups", "59_Nine_of_Cups", "Cups"),
    ("Ten of Cups", "60_Ten_of_Cups", "Cups"),
    ("Page of Cups", "61_Page_of_Cups", "Cups"),
    ("Knight of Cups", "62_Knight_of_Cups", "Cups"),
    ("Queen of Cups", "63_Queen_of_Cups", "Cups"),
    ("King of Cups", "64_King_of_Cups", "Cups"),
    ("Ace of Wands", "65_Ace_of_Wands", "Wands"),
    ("Two of Wands", "66_Two_of_Wands", "Wands"),
    ("Three of Wands", "67_Three_of_Wands", "Wands"),
    ("Four of Wands", "68_Four_of_Wands", "Wands"),
    ("Five of Wands", "69_Five_of_Wands", "Wands"),
    ("Six of Wands", "70_Six_of_Wands", "Wands"),
    ("Seven of Wands", "71_Seven_of_Wands", "Wands"),
    ("Eight of Wands", "72_Eight_of_Wands", "Wands"),
    ("Nine of Wands", "73_Nine_of_Wands", "Wands"),
    ("Ten of Wands", "74_Ten_of_Wands", "Wands"),
    ("Page of Wands", "75_Page_of_Wands", "Wands"),
    ("Knight of Wands", "76_Knight_of_Wands", "Wands"),
    ("Queen of Wands", "77_Queen_of_Wands", "Wands"),
    ("King of Wands", "78_King_of_Wands", "Wands"),
]

ROLE = {"Swords": "战斗", "Pentacles": "商店", "Cups": "奖励", "Wands": "游戏"}

ROOMS = []
_minor = 0
for _i, (_title, _file) in enumerate(MAJORS):
    ROOMS.append({"kind": "major", "title": _title, "file": _file,
                  "role": "大阿卡纳"})
    if _i < len(MAJORS) - 1:
        _count = 3 if _i % 3 != 2 else 2
        for _ in range(_count):
            _t, _f, _suit = MINORS[_minor]
            _minor += 1
            ROOMS.append({"kind": "minor", "title": _t, "file": _f,
                          "role": ROLE[_suit]})

assert _minor == 56, _minor
assert len(ROOMS) == 78, len(ROOMS)
