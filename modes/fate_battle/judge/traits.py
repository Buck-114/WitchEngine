"""命运对战：特殊卡牌的正位效果。

规则 iii：配对成功、牌放进过去 / 现在 / 未来之后，判断这张牌自身的特性，
**只有正位才立刻执行**。

特性表按牌值登记（1..22，对应阿卡纳 0..21）：

    CARD_TRAITS[<牌值>] = fn(game, player) -> "描述"

处理函数返回一句短描述，画面提示“XX触发 N 号牌正位效果，<描述>”；
返回 `None` 就只执行、不提示。

特殊牌（其余牌没有效果）：

- 0 愚者：随机 星辰+1 / 星辰+2 / HP+1 / HP+2；
- 2 女祭司：获得两张随机牌的值（记进自己的记忆，不公开）；
- 10 命运之轮：随机触发过去 / 现在 / 未来正位效果之一；
- 13 死神：对除自己外所有人各 1 点伤害；
- 16 塔：对随机一名其他人 2 点伤害；
- 17 星星：星辰 +1；
- 18 月亮：随机 HP+1 或 星辰+1；
- 19 太阳：HP+1；
- 20 审判：对“向自己造成伤害最多”的敌人造成 2 点伤害（没有就无伤害）；
- 21 世界：随机获得另一个特殊牌的效果。

随机数一律走 `game.rng`，联机时同一颗种子、同一串操作 → 结果一致。
"""


# 作用：随机增加一或二点星辰或生命。
# 输入：game 对局对象、player 玩家对象。
# 输出：本次特性的中文效果描述。
def _fool(game, player):
    choice = game.rng.choice(("mp1", "mp2", "hp1", "hp2"))
    if choice == "mp1":
        player.gain_dust(1)
        return "愚者：星辰+1"
    if choice == "mp2":
        player.gain_dust(2)
        return "愚者：星辰+2"
    if choice == "hp1":
        player.heal(1)
        return "愚者：HP+1"
    player.heal(2)
    return "愚者：HP+2"


# 作用：随机窥视至多两个不同未知记忆组并记录牌值。
# 输入：game 对局对象、player 玩家对象。
# 输出：效果描述；无候选牌时为 None。
def _priestess(game, player):
    candidates = []
    seen = set()
    for position in range(1, game.size + 1):
        if not game.judge.board.is_playable(position):
            continue
        if player.memory.status(position) == "D":
            continue
        entry = player.memory.entries.get(position)
        key = entry.get("cells") if entry is not None else position
        if key in seen:
            continue
        seen.add(key)
        candidates.append(position)
    if not candidates:
        return None
    picks = game.rng.sample(candidates, min(2, len(candidates)))
    for position in picks:
        value = game.card_values()[position]
        player.memory.peek(position, value)
    return f"女祭司：获得了两张随机牌的值（{len(picks)} 张已记入记忆）"


# 作用：随机执行过去、现在或未来的正位效果。
# 输入：game 对局对象、player 玩家对象。
# 输出：本次特性的中文效果描述。
def _wheel(game, player):
    from modes.fate_battle.judge.game import DAMAGE_BONUS

    choice = game.rng.choice(("past", "present", "future"))
    if choice == "past":
        player.heal(2)
        return "命运之轮：随机触发过去正位效果，HP+2"
    if choice == "present":
        player.damage_bonus += DAMAGE_BONUS
        return (f"命运之轮：随机触发现在正位效果，"
                f"下次伤害+{DAMAGE_BONUS}")
    player.free_peeks += 1
    return "命运之轮：随机触发未来正位效果，获得一次免费窥视"


# 作用：对其余存活玩家各造成一点特性伤害。
# 输入：game 对局对象、player 玩家对象。
# 输出：本次特性的中文效果描述。
def _death(game, player):
    targets = [other for other in game.alive_players()
               if other is not player]
    for target in targets:
        game._trait_hit(player, target, 1)
    return (f"死神：对其他人各造成1点伤害（{len(targets)} 人）"
            if targets else "死神：没有可命中的目标")


# 作用：随机对一名其他存活玩家造成两点特性伤害。
# 输入：game 对局对象、player 玩家对象。
# 输出：效果描述；无目标时为 None。
def _tower(game, player):
    choices = [other for other in game.alive_players()
               if other is not player]
    if not choices:
        return None
    target = game.rng.choice(choices)
    game._trait_hit(player, target, 2)
    return f"塔：对{target.name}造成2点伤害"


# 作用：为触发玩家增加一点星辰。
# 输入：game 对局对象、player 玩家对象。
# 输出：本次特性的中文效果描述。
def _star(game, player):
    player.gain_dust(1)
    return "星星：星辰+1"


# 作用：随机增加一点生命或星辰。
# 输入：game 对局对象、player 玩家对象。
# 输出：本次特性的中文效果描述。
def _moon(game, player):
    if game.rng.choice(("hp", "mp")) == "hp":
        player.heal(1)
        return "月亮：HP+1"
    player.gain_dust(1)
    return "月亮：星辰+1"


# 作用：为触发玩家恢复一点生命。
# 输入：game 对局对象、player 玩家对象。
# 输出：本次特性的中文效果描述。
def _sun(game, player):
    player.heal(1)
    return "太阳：HP+1"


# 作用：对累计伤害来源最多的存活敌人造成两点伤害，同分优先低座位。
# 输入：game 对局对象、player 玩家对象。
# 输出：本次特性的中文效果描述。
def _judgement(game, player):
    candidates = [other for other in game.alive_players()
                  if other is not player
                  and player.damage_taken.get(other.index, 0) > 0]
    if not candidates:
        return "审判：没有伤害过你的敌人"
    target = max(candidates, key=lambda other: (
        player.damage_taken.get(other.index, 0), -other.index))
    taken = player.damage_taken.get(target.index, 0)
    game._trait_hit(player, target, 2)
    return (f"审判：对{target.name}造成2点伤害"
            f"（他曾对你造成{taken}点伤害）")


# 作用：随机执行世界以外的一种特殊牌效果。
# 输入：game 对局对象、player 玩家对象。
# 输出：本次特性的中文效果描述。
def _world(game, player):
    choices = sorted(value for value in CARD_TRAITS if value != 22)
    value = game.rng.choice(choices)
    name = CARD_NAMES.get(value, f"{value}号牌")
    desc = CARD_TRAITS[value](game, player)
    return f"世界：随机获得「{name}」效果" + (f"，{desc}" if desc else "")


# 功能：牌值 -> 名称（世界随机效果、日志用）。
CARD_NAMES = {
    1: "愚者",
    3: "女祭司",
    11: "命运之轮",
    14: "死神",
    17: "塔",
    18: "星星",
    19: "月亮",
    20: "太阳",
    21: "审判",
    22: "世界",
}

# 功能：牌值 -> 特性处理函数。
CARD_TRAITS = {
    1: _fool,        # 0 愚者
    3: _priestess,   # 2 女祭司
    11: _wheel,      # 10 命运之轮
    14: _death,      # 13 死神
    17: _tower,      # 16 塔
    18: _star,       # 17 星星
    19: _moon,       # 18 月亮
    20: _sun,        # 19 太阳
    21: _judgement,  # 20 审判
    22: _world,      # 21 世界
}


# 作用：按牌值查找并执行正位特性，未登记时跳过。
# 输入：game 对局对象、player 玩家对象、value 数值。
# 输出：效果描述或 None。
def apply_trait(game, player, value):
    handler = CARD_TRAITS.get(value)
    if handler is None:
        return None
    return handler(game, player)
