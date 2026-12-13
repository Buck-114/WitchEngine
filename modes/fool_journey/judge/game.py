"""Headless Fool Journey simulation; input is semantic actions and explicit time.

Coordinates are fixed world units, independent of the display. Presentation
feedback is emitted as data; importing this module never imports Pygame.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import math
import random

from .rooms import ROOMS

W, H = 1440, 900

# 作用：保存不可变的矩形边界数据。
# 输入：left 左坐标、top 上坐标、w 宽度、h 高度。
# 输出：Bounds 实例。
@dataclass(frozen=True)
class Bounds:
    left: float
    top: float
    w: float
    h: float

    # 作用：计算矩形右边界。
    # 输入：无。
    # 输出：右边界坐标。
    @property
    def right(self):
        return self.left + self.w

    # 作用：计算矩形下边界。
    # 输入：无。
    # 输出：下边界坐标。
    @property
    def bottom(self):
        return self.top + self.h

CARD = Bounds(486, 32, 468, 800)
CARD_IN = Bounds(518, 64, 404, 736)
BALANCE_X, BALANCE_Y = 720.0, 600.0
INTRO_TIME = 3.0
CLEAR_CENTER_TIME = 0.35
SCROLL_SPEED = 900.0

# Legacy presentation tokens remain data, never collision predicates.
GOLD = (200, 154, 99)
GOLD_HI = (235, 199, 142)
TEXT = (238, 228, 210)
RED = (208, 88, 74)
PURPLE = (152, 106, 190)
PINK = (255, 126, 188)
VIOLET = (96, 64, 126)


# 作用：将数值限制在给定上下界之间。
# 输入：value 数值、low 下界、high 上界。
# 输出：限制后的数值。
def _clamp(value, low, high):
    return low if value < low else high if value > high else value


# 作用：保存子弹运动、追踪及伤害状态。
# 输入：x 横坐标、y 纵坐标、vx 横向速度、vy 纵向速度、friendly 友方子弹标记、colour 颜色、radius 半径或圆角尺寸、speed 速度、turn、life 存活秒数、damage 伤害值、parryable 可格挡标记。
# 输出：Bullet 实例。
class Bullet:
    # 作用：初始化实例状态、配置及所需随机源。
    # 输入：x 横坐标、y 纵坐标、vx 横向速度、vy 纵向速度、friendly 友方子弹标记、colour 颜色、radius 半径或圆角尺寸、speed 速度、turn、life 存活秒数、damage 伤害值、parryable 可格挡标记。
    # 输出：无（返回 None）。
    def __init__(self, x, y, vx, vy, friendly, colour,
                 radius=4, speed=520.0, turn=8.0, life=3.0, damage=0, parryable=None):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.friendly = friendly
        self.colour = colour
        self.parryable = colour == PINK if parryable is None else bool(parryable)
        self.radius = radius
        self.speed = speed
        self.turn = turn
        self.life = life
        self.damage = damage
        self.trail: list[tuple[float, float]] = []

    # 作用：推进子弹追踪方向、位置、尾迹及寿命。
    # 输入：dt 时间步（秒）、target 目标。
    # 输出：无（返回 None）。
    def update(self, dt, target=None):
        if target is not None and self.turn > 0:
            desired = math.atan2(target.y - self.y, target.x - self.x)
            current = math.atan2(self.vy, self.vx)
            diff = (desired - current + math.pi) % (2 * math.pi) - math.pi
            current += _clamp(diff, -self.turn * dt, self.turn * dt)
            self.vx = math.cos(current) * self.speed
            self.vy = math.sin(current) * self.speed
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.trail.append((self.x, self.y))
        if len(self.trail) > 9:
            self.trail.pop(0)
        self.life -= dt

    # 作用：判断子弹寿命及其位置是否仍在容许边界内。
    # 输入：无。
    # 输出：是否存活的布尔值。
    def alive(self):
        return self.life > 0 and (-40 < self.x < W + 40) and (-40 < self.y < H + 40)


# 作用：保存玩家战斗属性、冷却和操作状态。
# 输入：无。
# 输出：Player 实例。
class Player:
    # 作用：初始化实例状态、配置及所需随机源。
    # 输入：无。
    # 输出：无（返回 None）。
    def __init__(self):
        self.x = 720.0
        self.y = 660.0
        self.radius = 12
        self.speed = 268.0
        self.max_hp = 100
        self.hp = 100
        self.max_mp = 50
        self.mp = 50
        self.atk = 12
        self.crit = 0.15
        self.armor = 3
        self.spd = 5.2
        self.combo = 0
        self.combo_timer = 0.0
        self.fire_cd = 0.0
        self.dash_cd = 0.0
        self.dash_time = 0.0
        self.dash_dir = (0.0, -1.0)
        self.invuln = 0.0
        self.facing = (0.0, -1.0)
        self.muzzle = 0.0
        self.hit_flash = 0.0
        self.trail: list[tuple[float, float, float]] = []
        self.ult_cd = 0.0
        self.parry_time = 0.0
        self.parry_cd = 0.0
        self.parry_flash = 0.0
        self.k_hold = 0.0
        self.small = False
        self.k_down = False

    # 作用：判断冲刺冷却是否结束。
    # 输入：无。
    # 输出：冲刺是否可用的布尔值。
    @property
    def dash_ready(self):
        return self.dash_cd <= 0


# 作用：保存敌人位置、生命及弹幕计时状态。
# 输入：x 横坐标、y 纵坐标、kind 操作或事件类型、hp、radius 半径或圆角尺寸、name 名称、rng 随机源。
# 输出：Enemy 实例。
class Enemy:
    # 作用：初始化实例状态、配置及所需随机源。
    # 输入：x 横坐标、y 纵坐标、kind 操作或事件类型、hp、radius 半径或圆角尺寸、name 名称、rng 随机源。
    # 输出：无（返回 None）。
    def __init__(self, x, y, kind="mob", hp=12, radius=14, name="月兔", rng=None):
        rng = random if rng is None else rng
        self.x = float(x)
        self.y = float(y)
        self.kind = kind
        self.name = name
        self.max_hp = hp
        self.hp = hp
        self.radius = radius
        self.fire_cd = rng.uniform(0.6, 1.6)
        self.move_t = rng.uniform(0, math.tau)
        self.hit_flash = 0.0
        self.orbit = rng.choice((-1, 1))
        self.aim_cd = rng.uniform(1.0, 2.2)
        self.dead = False

    # 作用：判断敌人是否为首领。
    # 输入：无。
    # 输出：是否首领的布尔值。
    @property
    def boss(self):
        return self.kind == "boss"



# 作用：提供与显示无关的房间推进、战斗模拟及事件输出。
# 输入：seed 随机种子、rng 随机源。
# 输出：FoolJourneyGame 实例。
class FoolJourneyGame:
    # 作用：初始化实例状态、配置及所需随机源。
    # 输入：seed 随机种子、rng 随机源。
    # 输出：无（返回 None）。
    def __init__(self, seed=None, rng=None):
        if seed is not None and rng is not None:
            raise ValueError("Pass seed or rng, not both")
        self.rng = rng if rng is not None else (random if seed is None else random.Random(seed))
        self.held = frozenset()
        self.events = []
        self.reset()

    # 作用：将语义事件及载荷加入事件队列。
    # 输入：kind 操作或事件类型、**payload 事件载荷。
    # 输出：无（返回 None）。
    def _emit(self, kind, **payload):
        self.events.append({"kind": kind, "payload": payload})

    # 作用：取出并清空待消费事件。
    # 输入：无。
    # 输出：按生成顺序排列的事件元组。
    def drain_events(self):
        events = tuple(self.events)
        self.events.clear()
        return events

    # 作用：深拷贝当前模拟状态用于观察和回放。
    # 输入：无。
    # 输出：与内部状态独立的深拷贝字典。
    def snapshot(self):
        return deepcopy({
            "room_index": self.room_index, "room": self.room,
            "phase": self.phase, "time": self.time,
            "player": vars(self.player), "enemies": [vars(e) for e in self.enemies],
            "bullets": [vars(b) for b in self.bullets], "dust": self.dust,
            "over": self.over, "victory": self.victory,
            "scroll": self.scroll, "intro_timer": self.intro_timer,
            "clear_timer": self.clear_timer, "clear_centered": self.clear_centered,
            "lantern": self.lantern, "hitstop": self.hitstop,
        })

    # 作用：校验并执行语义指令后返回当前快照。
    # 输入：kind 操作或事件类型、**payload 事件载荷。
    # 输出：执行后的状态快照字典。
    def command(self, kind, **payload):
        if kind == "tick":
            dt = payload.get("dt", 0.0)
            if not isinstance(dt, (int, float)) or not math.isfinite(dt) or dt < 0:
                raise ValueError("dt must be finite and non-negative")
            held = frozenset(payload.get("held", ()))
            if not held <= {"up", "down", "left", "right", "fire"}:
                raise ValueError("Unknown held action")
            self.held = held
            self.update(dt)
        elif kind == "fire":
            self._fire()
        elif kind == "guard_down":
            self._k_down()
        elif kind == "guard_up":
            self._k_up()
        elif kind == "ultimate":
            self._ultimate()
        elif kind == "restart":
            self.reset()
        else:
            raise ValueError(f"Unknown Fool Journey command: {kind}")
        return self.snapshot()

    # 作用：执行协议命令并封装返回值、事件及快照。
    # 输入：command。
    # 输出：包含结果、事件及快照的 Transition。
    def handle(self, command):
        from modes.protocol import Event, Transition
        value = self.command(command.kind, **command.payload)
        events = tuple(Event(e["kind"], e["payload"]) for e in self.drain_events())
        return Transition(value, events, self.snapshot())

    # 作用：重置战斗状态并进入首个房间。
    # 输入：无。
    # 输出：无（返回 None）。
    def reset(self):
        self.events.clear()
        self.held = frozenset()
        self._emit("reset")
        self.player = Player()
        self.time = 0.0
        self.dust = 128
        self.bullets: list[Bullet] = []
        self.shake = 0.0
        self.flash = 0.0
        self.hitstop = 0.0
        self.over = False
        self.victory = False
        self.over_timer = 0.0
        self.lantern = {"x": 846, "y": 566, "active": False}
        self.phase = "play"
        self.scroll = 0.0
        self.clear_timer = 0.0
        self.clear_centered = False
        self._enter_room(0)


    # 作用：装载房间并按类型生成敌人及开场状态。
    # 输入：index 下标。
    # 输出：无（返回 None）。
    def _enter_room(self, index):
        """进入第 index 间房；玩家状态保留，位置回到平衡位置。"""
        self.room_index = max(0, min(index, len(ROOMS) - 1))
        self.room = ROOMS[self.room_index]
        self._emit("room_entered", index=self.room_index, room=dict(self.room))
        # 只回到平衡位置，不强行把 x 拉回中央
        self.player.x = _clamp(self.player.x, CARD_IN.left, CARD_IN.right)
        self.player.y = BALANCE_Y
        self.player.trail.clear()
        self.bullets = []
        self.phase = "play"
        self.scroll = 0.0
        self.clear_timer = 0.0
        self.clear_centered = False
        self.intro_timer = 0.0
        self.pattern_index = 0
        self.wave = 1
        base = 14 + self.room_index * 2
        self.enemies = [
            Enemy(646, 330, "mob", base, 14, "月兔", rng=self.rng),
            Enemy(792, 300, "mob", base, 14, "月兔", rng=self.rng),
            Enemy(720, 400, "mob", base + 4, 16, "月蟹", rng=self.rng),
            Enemy(720, 190, "boss", 90 + self.room_index * 4, 42,
                  self.room["title"], rng=self.rng),
        ]
        self.boss = next(enemy for enemy in self.enemies if enemy.boss)


    # 作用：恢复首领生命并将波次重置为一。
    # 输入：无。
    # 输出：无（返回 None）。
    def _start_wave(self):
        for enemy in self.enemies:
            if enemy.boss:
                enemy.hp = enemy.max_hp
        self.wave = 1


    # 作用：进入清房阶段、清除弹幕和轨迹并奖励二十星尘。
    # 输入：无。
    # 输出：无（返回 None）。
    def _clear_room(self):
        """一间房清空：清掉所有弹幕；间隙里不禁止任何操作。"""
        self.phase = "clear"
        self.clear_timer = 0.0
        self.clear_centered = False
        self.scroll = 0.0
        self.bullets.clear()
        self._emit("room_cleared", index=self.room_index)
        self.player.trail.clear()
        self.dust += 20
        self.shake = 6.0


    # 作用：推进到下一房间或标记最终胜利。
    # 输入：无。
    # 输出：无（返回 None）。
    def _advance_room(self):
        """牌面完全翻到下一张后立刻进入新房间，并给一个开场倒计时。"""
        if self.room_index + 1 >= len(ROOMS):
            self.victory = True
            self._emit("game_over", victory=True)
            self.phase = "done"
            self.over_timer = 0.0
        else:
            self._enter_room(self.room_index + 1)
            self.intro_timer = INTRO_TIME


    # 作用：推进清房归位和背景滚动，满足条件时换房。
    # 输入：dt 时间步（秒）。
    # 输出：无（返回 None）。
    def _update_clear(self, dt):
        """通关间隙：自动回到平衡位置；之后自由行动，平衡位置按 W 后移背景。"""
        self.clear_timer += dt
        player = self.player
        if not self.clear_centered:
            player.x += (BALANCE_X - player.x) * min(1.0, dt * 10.0)
            player.y += (BALANCE_Y - player.y) * min(1.0, dt * 10.0)
            player.trail.clear()
            if self.clear_timer >= CLEAR_CENTER_TIME:
                player.x = BALANCE_X
                player.y = BALANCE_Y
                self.clear_centered = True
        else:
            self._update_clear_move(dt)

        self._update_bullets(dt)
        self._update_lantern()

        if self.room_index + 1 >= len(ROOMS):
            # 最后一间没有下一张牌：稍作停留后结算
            if self.clear_timer > CLEAR_CENTER_TIME + 0.8:
                self.victory = True
                self._emit("game_over", victory=True)
                self.phase = "done"
                self.over_timer = 0.0
            return
        if self.scroll >= CARD.h:
            self._advance_room()


    # 作用：处理清房阶段的移动及背景推进输入。
    # 输入：dt 时间步（秒）。
    # 输出：无（返回 None）。
    def _update_clear_move(self, dt):
        """间隙里的移动：W/S 正常前后走；只有人在平衡位置时 W 才推背景。"""
        player = self.player
        keys = self.held
        dx = (1.0 if ("right" in keys) else 0.0) \
            - (1.0 if ("left" in keys) else 0.0)
        dy = (1.0 if ("down" in keys) else 0.0) \
            - (1.0 if ("up" in keys) else 0.0)
        at_balance = abs(player.y - BALANCE_Y) <= 0.75
        if (("up" in keys) and not ("down" in keys) and at_balance
                and self.room_index + 1 < len(ROOMS)):
            # 已经位于平衡位置：W 不向前，改为后移背景
            self.scroll = min(CARD.h, self.scroll + SCROLL_SPEED * dt)
            player.y = BALANCE_Y
            dy = 0.0
        if dx or dy:
            length = math.hypot(dx, dy)
            player.facing = (dx / length, dy / length)
            player.x += dx / length * player.speed * dt
            player.y += dy / length * player.speed * dt
        player.x = _clamp(player.x, CARD_IN.left, CARD_IN.right)
        # 平衡位置是间隙里的上限：S 可以退下去，W 只会走回平衡位置
        player.y = _clamp(player.y, BALANCE_Y, CARD_IN.bottom)


    # 作用：按距离寻找最近的存活敌人。
    # 输入：无。
    # 输出：最近的存活 Enemy；没有时为 None。
    def _nearest_enemy(self):
        alive = [enemy for enemy in self.enemies if enemy.hp > 0 and not enemy.dead]
        if not alive:
            return None
        return min(alive, key=lambda e: (e.x - self.player.x) ** 2 +
                   (e.y - self.player.y) ** 2)


    # 作用：冷却允许时发射两颗始终向上的玩家子弹，缩小时降低伤害。
    # 输入：无。
    # 输出：无（返回 None）。
    def _fire(self):
        player = self.player
        if self.over or self.victory or player.fire_cd > 0:
            return
        angle = -math.pi / 2          # 普通子弹始终向上
        player.fire_cd = 0.11
        player.muzzle = 0.1
        self._emit("player_fired", x=player.x, y=player.y, small=player.small)
        damage = player.atk * (0.55 if player.small else 1.0)
        for offset in (-0.05, 0.05):
            self.bullets.append(Bullet(
                player.x + math.cos(angle) * 14,
                player.y + math.sin(angle) * 14,
                math.cos(angle + offset) * 660,
                math.sin(angle + offset) * 660,
                True, GOLD_HI, radius=5, speed=660, turn=0.0, life=2.4,
                damage=damage))


    # 作用：记录格挡键按下并重置长按计时。
    # 输入：无。
    # 输出：无（返回 None）。
    def _k_down(self):
        player = self.player
        if self.over or self.victory:
            return
        player.k_down = True
        player.k_hold = 0.0


    # 作用：短按松开且冷却允许时触发格挡，随后恢复常规体型与速度。
    # 输入：无。
    # 输出：无（返回 None）。
    def _k_up(self):
        player = self.player
        # 点按（<0.18 秒）格挡；长按是缩小，松开不触发格挡
        if player.k_down and player.k_hold < 0.18 and player.parry_cd <= 0:
            player.parry_time = 0.32
            player.parry_cd = 0.5
            player.parry_flash = 0.3
        player.k_down = False
        player.small = False
        player.k_hold = 0.0
        player.radius = 12
        player.speed = 268.0


    # 作用：消耗法力发动环形与追踪弹幕，并给予短暂无敌。
    # 输入：无。
    # 输出：无（返回 None）。
    def _ultimate(self):
        player = self.player
        if (self.over or self.victory
                or player.ult_cd > 0 or player.mp < 25):
            return
        player.mp -= 25
        self._emit("ultimate_used", x=player.x, y=player.y, mp=player.mp)
        player.ult_cd = 3.0
        player.invuln = 0.8
        self.shake = 9.0
        self.flash = 0.25
        target = self._nearest_enemy()
        for index in range(24):
            angle = index / 24 * math.tau
            self.bullets.append(Bullet(
                player.x, player.y, math.cos(angle) * 360, math.sin(angle) * 360,
                True, GOLD, radius=7, speed=360, turn=4.0, life=2.4,
                damage=player.atk * 0.7))
        if target is not None:
            for index in range(6):
                angle = math.atan2(target.y - player.y, target.x - player.x)
                angle += (index - 2.5) * 0.12
                self.bullets.append(Bullet(
                    player.x, player.y, math.cos(angle) * 520,
                    math.sin(angle) * 520, True, GOLD_HI, radius=7,
                    speed=520, turn=9.0, life=2.4, damage=player.atk))


    # 作用：生成随机粒子参数并发布展示事件。
    # 输入：x 横坐标、y 纵坐标、colour 颜色、speed 速度、life 存活秒数。
    # 输出：无（返回 None）。
    def _particle(self, x, y, colour, speed=3.0, life=0.5):
        angle = self.rng.uniform(0, math.tau)
        self._emit("particle", particle={
            "x": x, "y": y,
            "vx": math.cos(angle) * self.rng.uniform(0.4, speed),
            "vy": math.sin(angle) * self.rng.uniform(0.4, speed),
            "life": life, "max": life, "colour": colour,
            "size": self.rng.uniform(1.5, 3.4),
        })


    # 作用：按时间步推进房间、玩家、敌人、弹幕和碰撞状态。
    # 输入：dt 时间步（秒）。
    # 输出：无（返回 None）。
    def update(self, dt):
        self.time += dt
        self.shake = max(0.0, self.shake - dt * 24)
        self.flash = max(0.0, self.flash - dt * 3)
        if self.hitstop > 0:
            self.hitstop -= dt
            return
        if self.over or self.victory:
            self.over_timer += dt
            return

        self._tick_player(dt)
        if self.phase == "clear":
            self._update_clear(dt)
            return

        player = self.player
        intro = self.intro_timer > 0
        if intro:
            self.intro_timer = max(0.0, self.intro_timer - dt)

        # 移动 / 冲刺
        keys = self.held
        dx, dy = 0.0, 0.0
        if ("up" in keys):
            dy -= 1
        if ("down" in keys):
            dy += 1
        if ("left" in keys):
            dx -= 1
        if ("right" in keys):
            dx += 1
        if dx or dy:
            length = math.hypot(dx, dy)
            player.facing = (dx / length, dy / length)
        if player.dash_time > 0:
            player.dash_time -= dt
            speed = 620
            player.x += player.dash_dir[0] * speed * dt
            player.y += player.dash_dir[1] * speed * dt
            player.trail.append((player.x, player.y, 0.35))
            if len(player.trail) > 12:
                player.trail.pop(0)
        elif dx or dy:
            length = math.hypot(dx, dy)
            player.x += dx / length * player.speed * dt
            player.y += dy / length * player.speed * dt
        player.x = _clamp(player.x, CARD_IN.left, CARD_IN.right)
        player.y = _clamp(player.y, CARD_IN.top, CARD_IN.bottom)

        # 敌人；开场倒计时期间不动也不开火
        if not intro:
            for enemy in self.enemies:
                if enemy.hp <= 0:
                    continue
                self._update_enemy(enemy, dt)

        # 子弹
        self._update_bullets(dt)

        # 碰撞；开场倒计时期间不结算伤害
        if not intro:
            self._collide()

        # 粒子 / 飘字

        # 粉色场景物：月之灯（格挡交互）
        self._update_lantern()

        # 敌人全灭 / Boss 死亡
        if (self.phase == "play" and not self.over
                and all(enemy.hp <= 0 for enemy in self.enemies)):
            self._clear_room()


    # 作用：递减冷却、恢复法力并处理连射及长按缩小。
    # 输入：dt 时间步（秒）。
    # 输出：无（返回 None）。
    def _tick_player(self, dt):
        """角色计时器 / 资源 / 按住 J 连射；战斗与间隙共用。"""
        player = self.player
        player.fire_cd = max(0.0, player.fire_cd - dt)
        player.dash_cd = max(0.0, player.dash_cd - dt)
        player.ult_cd = max(0.0, player.ult_cd - dt)
        player.muzzle = max(0.0, player.muzzle - dt)
        player.invuln = max(0.0, player.invuln - dt)
        player.hit_flash = max(0.0, player.hit_flash - dt)
        player.combo_timer = max(0.0, player.combo_timer - dt)
        if player.combo_timer <= 0:
            player.combo = 0
        player.mp = min(player.max_mp, player.mp + dt * 3.0)
        player.parry_cd = max(0.0, player.parry_cd - dt)
        player.parry_time = max(0.0, player.parry_time - dt)
        player.parry_flash = max(0.0, player.parry_flash - dt)
        if player.k_down:
            player.k_hold += dt
            player.small = player.k_hold >= 0.18
        else:
            player.small = False
        player.radius = 7 if player.small else 12
        player.speed = 360.0 if player.small else 268.0
        if "fire" in self.held:
            self._fire()


    # 作用：更新子弹位置与追踪并清除失效子弹。
    # 输入：dt 时间步（秒）。
    # 输出：无（返回 None）。
    def _update_bullets(self, dt):
        target = self._nearest_enemy()
        for bullet in self.bullets:
            bullet.update(dt, target if bullet.friendly else self.player)
        self.bullets = [b for b in self.bullets if b.alive()]


    # 作用：玩家近距离格挡时点亮灯笼并奖励星尘与法力。
    # 输入：无。
    # 输出：无（返回 None）。
    def _update_lantern(self):
        """粉色场景物：月之灯（格挡交互）。"""
        player = self.player
        lantern = self.lantern
        if lantern["active"] or player.parry_time <= 0:
            return
        if math.hypot(player.x - lantern["x"], player.y - lantern["y"]) >= 58:
            return
        lantern["active"] = True
        self.dust += 20
        player.mp = min(player.max_mp, player.mp + 15)
        self.shake = 6.0
        self.flash = 0.2
        self._text(lantern["x"], lantern["y"] - 26, "月之灯 · 点亮", PINK)
        for _ in range(18):
            self._particle(lantern["x"], lantern["y"], PINK, 4.0, 0.6)


    # 作用：推进敌人移动、冷却及攻击模式。
    # 输入：enemy 敌人对象、dt 时间步（秒）。
    # 输出：无（返回 None）。
    def _update_enemy(self, enemy, dt):
        player = self.player
        enemy.hit_flash = max(0.0, enemy.hit_flash - dt)
        if enemy.boss:
            enemy.x = 720 + math.sin(self.time * 0.7) * 120
            enemy.y = 186 + math.sin(self.time * 1.3) * 16
            enemy.fire_cd -= dt
            if enemy.fire_cd <= 0:
                enemy.fire_cd = 2.0
                index = getattr(self, "pattern_index", 0)
                self.pattern_index = (index + 1) % 4
                self._boss_pattern(enemy, index)
        else:
            enemy.move_t += dt * (1.1 + 0.25 * enemy.orbit)
            base_x = 720 + math.cos(enemy.move_t) * 52
            base_y = 350 + math.sin(enemy.move_t * 1.3) * 38
            enemy.x += (base_x - enemy.x) * min(1.0, dt * 3.2)
            enemy.y += (base_y - enemy.y) * min(1.0, dt * 3.2)
            enemy.fire_cd -= dt
            if enemy.fire_cd <= 0:
                enemy.fire_cd = self.rng.uniform(1.9, 2.5)
                self._fan(enemy.x, enemy.y, 3, 0.24, 180, PURPLE)


    # 作用：生成一颗指定方向和速度的敌方子弹。
    # 输入：x 横坐标、y 纵坐标、angle 方向弧度、speed 速度、colour 颜色、radius 半径或圆角尺寸、damage 伤害值。
    # 输出：无（返回 None）。
    def _bullet(self, x, y, angle, speed, colour, radius=6, damage=7):
        self.bullets.append(Bullet(
            x, y, math.cos(angle) * speed, math.sin(angle) * speed,
            False, colour, radius=radius, speed=speed, turn=0.0,
            life=4.5, damage=damage))


    # 作用：均匀生成环形弹幕。
    # 输入：x 横坐标、y 纵坐标、count 数量、speed 速度、phase、colour 颜色、radius 半径或圆角尺寸、damage 伤害值。
    # 输出：无（返回 None）。
    def _ring(self, x, y, count, speed, phase, colour, radius=7, damage=7):
        for index in range(count):
            angle = index / count * math.tau + phase
            c = PINK if index % 4 == 0 else colour
            self._bullet(x, y, angle, speed, c, radius, damage)


    # 作用：按相位生成多臂螺旋弹幕。
    # 输入：x 横坐标、y 纵坐标、arms 螺旋臂数、speed 速度、phase、colour 颜色、radius 半径或圆角尺寸、damage 伤害值。
    # 输出：无（返回 None）。
    def _spiral(self, x, y, arms, speed, phase, colour, radius=6, damage=7):
        for index in range(arms):
            angle = index / arms * math.tau + phase * 2.2
            self._bullet(x, y, angle, speed, colour, radius, damage)
            self._bullet(x, y, angle + 0.18, speed * 0.85, colour, radius, damage)


    # 作用：朝玩家方向生成扇形弹幕。
    # 输入：x 横坐标、y 纵坐标、count 数量、spread 弹幕角间距、speed 速度、colour 颜色、radius 半径或圆角尺寸、damage 伤害值。
    # 输出：无（返回 None）。
    def _fan(self, x, y, count, spread, speed, colour, radius=6, damage=6):
        player = self.player
        base = math.atan2(player.y - y, player.x - x)
        for index in range(count):
            offset = (index - (count - 1) / 2) * spread
            c = PINK if index == count // 2 and count >= 5 else colour
            self._bullet(x, y, base + offset, speed, c, radius, damage)


    # 作用：沿牌面宽度生成一排向下移动的子弹。
    # 输入：y 纵坐标、count 数量、speed 速度、colour 颜色、radius 半径或圆角尺寸、damage 伤害值。
    # 输出：无（返回 None）。
    def _wall(self, y, count, speed, colour, radius=6, damage=6):
        gap = self.rng.randrange(1, count - 1)
        for index in range(count):
            if index == gap:
                self._bullet(560 + index * 40, y, math.pi / 2, speed,
                             PINK, radius, damage)
            else:
                self._bullet(560 + index * 40, y, math.pi / 2, speed,
                             colour, radius, damage)


    # 作用：按模式下标发射对应首领弹幕。
    # 输入：enemy 敌人对象、index 下标。
    # 输出：无（返回 None）。
    def _boss_pattern(self, enemy, index):
        if index == 0:
            self._ring(enemy.x, enemy.y, 18, 150, self.time * 0.6, PURPLE)
        elif index == 1:
            self._spiral(enemy.x, enemy.y, 4, 210, self.time, VIOLET)
        elif index == 2:
            self._fan(enemy.x, enemy.y, 7, 0.32, 220, PURPLE)
        else:
            self._wall(enemy.y, 9, 170, RED)


    # 作用：处理子弹、格挡及接触碰撞，结算伤害与死亡。
    # 输入：无。
    # 输出：无（返回 None）。
    def _collide(self):
        player = self.player
        for bullet in list(self.bullets):
            if bullet.friendly:
                for enemy in self.enemies:
                    if enemy.hp <= 0:
                        continue
                    if math.hypot(bullet.x - enemy.x, bullet.y - enemy.y) < \
                            enemy.radius + bullet.radius:
                        crit = self.rng.random() < player.crit
                        damage = bullet.damage * (2.0 if crit else 1.0)
                        enemy.hp -= damage
                        self._emit("enemy_damaged", index=self.enemies.index(enemy), damage=damage, hp=enemy.hp, critical=crit)
                        enemy.hit_flash = 0.1
                        player.combo += 1
                        player.combo_timer = 1.6
                        self._text(enemy.x, enemy.y - enemy.radius,
                                   f"{int(damage)}" + ("!" if crit else ""),
                                   GOLD_HI if crit else TEXT)
                        for _ in range(3):
                            self._particle(bullet.x, bullet.y, GOLD, 2.0, 0.3)
                        try:
                            self.bullets.remove(bullet)
                        except ValueError:
                            pass
                        if enemy.hp <= 0:
                            enemy.dead = True
                            self._emit("enemy_defeated", index=self.enemies.index(enemy), boss=enemy.boss)
                            self.dust += 12 if enemy.boss else 2
                            self.shake = 8.0 if enemy.boss else 2.0
                            for _ in range(14 if enemy.boss else 6):
                                self._particle(enemy.x, enemy.y,
                                               PURPLE if enemy.boss else VIOLET,
                                               4.0, 0.7)
                        break
            else:
                if (bullet.parryable and player.parry_time > 0
                        and math.hypot(bullet.x - player.x,
                                       bullet.y - player.y) < 48):
                    player.mp = min(player.max_mp, player.mp + 5)
                    self.dust += 1
                    player.invuln = max(player.invuln, 0.2)  # 格挡后 0.2 秒免疫
                    self._emit("parry", effect={"x": bullet.x, "y": bullet.y,
                                          "life": 0.2, "max": 0.2})
                    self.hitstop = 0.06
                    self.shake = 3.0
                    self._text(bullet.x, bullet.y, "格挡!", PINK)
                    for _ in range(8):
                        self._particle(bullet.x, bullet.y, PINK, 3.5, 0.4)
                    try:
                        self.bullets.remove(bullet)
                    except ValueError:
                        pass
                    continue
                if math.hypot(bullet.x - player.x, bullet.y - player.y) < \
                        player.radius + bullet.radius and player.invuln <= 0:
                    damage = max(1, bullet.damage - player.armor // 2)
                    player.hp -= damage
                    self._emit("player_damaged", damage=damage, hp=max(0, player.hp))
                    player.hit_flash = 0.18
                    player.invuln = 0.55
                    self.shake = 5.0
                    self._text(player.x, player.y - 24, f"-{int(damage)}", RED)
                    for _ in range(5):
                        self._particle(player.x, player.y, RED, 3.0, 0.4)
                    try:
                        self.bullets.remove(bullet)
                    except ValueError:
                        pass
                    if player.hp <= 0:
                        player.hp = 0
                        if not self.over:
                            self._emit("game_over", victory=False)
                        self.over = True
                        self.over_timer = 0.0

        # 接触伤害
        for enemy in self.enemies:
            if enemy.hp <= 0:
                continue
            if math.hypot(enemy.x - player.x, enemy.y - player.y) < \
                    enemy.radius + player.radius and player.invuln <= 0:
                player.hp -= 8 if enemy.boss else 5
                self._emit("player_damaged", damage=8 if enemy.boss else 5, hp=max(0, player.hp))
                player.invuln = 0.6
                self.shake = 4.0
                self._text(player.x, player.y - 24, "-5", RED)
                if player.hp <= 0:
                    player.hp = 0
                    if not self.over:
                        self._emit("game_over", victory=False)
                    self.over = True
                    self.over_timer = 0.0


    # 作用：发布浮动文字展示事件。
    # 输入：x 横坐标、y 纵坐标、content 文字内容、colour 颜色。
    # 输出：无（返回 None）。
    def _text(self, x, y, content, colour):
        self._emit("text", text={"x": x, "y": y, "text": content,
                           "colour": colour, "life": 0.8})

