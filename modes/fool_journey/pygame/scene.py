"""愚者之旅 · 弹幕肉鸽 UI 原型。

界面结构：
- 中间：塔罗牌（与左右栏同高、略上移，底边露出桌布金框），牌面即战场；
- 左侧：左上 HP/MP、左中主/副三牌阵、左下 WASD（内沿贴牌、外端随窗口拉伸到金框内沿）；
- 右侧：右上星尘、右中属性、右下功能键（内沿贴牌、外端随窗口拉伸到金框内沿）。

操作：WASD 移动，J 连射，K 格挡/缩小，U 命运组。
通关间隙里走到平衡位置（下 1/3）后按 W 会把背景向下推、露出下一间；
进入下一间后保留 x，并播放 3 秒开场倒计时。
小怪 / Boss 会发射自动追踪玩家的弹幕。
"""
from __future__ import annotations

import math

import pygame

from game import metrics, style
from game.fonts import get_font
from game.paths import asset_path
from game.presentation import active as presentation_active
from .rooms import ROOMS
from ..judge.game import Bullet, Enemy, FoolJourneyGame, Player

W, H = 1440, 900
TABLE_FRAME = pygame.Rect(68, 36, 1304, 808)   # 桌布金框的内沿（1440×900 基准）
CARD_H = TABLE_FRAME.h - 8                      # 与左右栏同高，底部留出金框
CARD_W = int(round(CARD_H * 526 / 900))         # 保持原牌面比例
CARD = pygame.Rect(W // 2 - CARD_W // 2, TABLE_FRAME.y - 4, CARD_W, CARD_H)
CARD_IN = CARD.inflate(-64, -64)                # 牌面内的战斗区域
FRAME_INSET = 4                                 # 栏外端离金框内沿的留白
CARD_ASPECT = 185 / 108                         # 三牌阵小牌的高宽比
CARD_EDGE = 16                                  # 三张牌离栏边的间隔
CARD_GAP = 10                                   # 牌与牌之间的间隔
CARD_MIN_W = 88                                 # 再窄就按这个尺寸堆叠
LEFT = pygame.Rect(TABLE_FRAME.x + FRAME_INSET, CARD.y,
                   CARD.left - (TABLE_FRAME.x + FRAME_INSET), CARD.h)
RIGHT = pygame.Rect(CARD.right, CARD.y,
                    (TABLE_FRAME.right - FRAME_INSET) - CARD.right, CARD.h)
BALANCE_X = W / 2
BALANCE_Y = H * 2 / 3                    # 屏幕下 1/3：通关间隙的平衡位置
INTRO_TIME = 3.0                         # 进入下一关后的倒计时

BG = (10, 10, 12)
INK = (7, 7, 9)
GOLD = (200, 154, 99)
GOLD_HI = (235, 199, 142)
GOLD_DIM = (116, 89, 58)
TEXT = (238, 228, 210)
DIM = (156, 142, 122)
RED = (208, 88, 74)
RED_DIM = (110, 46, 40)
BLUE = (96, 156, 200)
BLUE_DIM = (42, 72, 98)
PURPLE = (152, 106, 190)
PINK = (255, 126, 188)
VIOLET = (96, 64, 126)
GREEN = (130, 204, 150)

PANEL_BG = (14, 12, 16)
PANEL_ALPHA = 170

# 通关间隙：先自动回到平衡位置；之后 W/S 正常前后走，
# 只有站在平衡位置时按 W 才会后移背景（露出下一张牌）。
CLEAR_CENTER_TIME = 0.35
SCROLL_SPEED = 900.0


# 作用：将数值限制在指定上下界之间。
# 输入：value 数值、low 下界、high 上界。
# 输出：限制后的数值。
def _clamp(value, low, high):
    return low if value < low else high if value > high else value


# 作用：按系数插值两个 RGB 颜色并取整数。
# 输入：a、b、t。
# 输出：插值后的 RGB 整数元组。
def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# 作用：绘制半透明面板和边框。
# 输入：surface 绘制目标、rect 绘制区域、alpha 透明度、edge 边框颜色、radius 半径或圆角尺寸。
# 输出：无（返回 None）。
def _panel(surface, rect, alpha=PANEL_ALPHA, edge=GOLD_DIM, radius=10):
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(layer, (*PANEL_BG, alpha), (0, 0, rect.w, rect.h),
                     border_radius=radius)
    pygame.draw.rect(layer, (*edge, 190), (0, 0, rect.w, rect.h), 1,
                     border_radius=radius)
    # 顶部一条极淡的金线，做出“牌面/面板”的质感
    pygame.draw.line(layer, (*GOLD, 90), (14, 1), (rect.w - 14, 1), 1)
    surface.blit(layer, rect.topleft)


# 作用：按指定位置和样式绘制文字。
# 输入：surface 绘制目标、text 文字、size、x 横坐标、y 纵坐标、colour 颜色、bold 粗体标记、anchor 定位锚点。
# 输出：文字绘制区域的 pygame.Rect。
def _text(surface, text, size, x, y, colour=TEXT, bold=False, anchor="topleft"):
    font = get_font(size, bold)
    image = font.render(text, True, colour)
    rect = image.get_rect()
    setattr(rect, anchor, (x, y))
    surface.blit(image, rect)
    return rect


# 作用：绘制背景、边框和限制到零至一的进度条。
# 输入：surface 绘制目标、rect 绘制区域、ratio 进度比例、fill 填充颜色、back 背景颜色、edge 边框颜色。
# 输出：无（返回 None）。
def _bar(surface, rect, ratio, fill, back=(38, 32, 36), edge=GOLD_DIM):
    pygame.draw.rect(surface, back, rect, border_radius=4)
    ratio = _clamp(ratio, 0.0, 1.0)
    if ratio > 0:
        inner = rect.inflate(-2, -2)
        inner.w = max(1, int(inner.w * ratio))
        pygame.draw.rect(surface, fill, inner, border_radius=3)
    pygame.draw.rect(surface, edge, rect, 1, border_radius=4)


# 作用：绘制可高亮的按键提示。
# 输入：surface 绘制目标、rect 绘制区域、label 标签文字、active。
# 输出：无（返回 None）。
def _keycap(surface, rect, label, active=False):
    colour = (30, 25, 28) if not active else (46, 35, 30)
    edge = GOLD if active else GOLD_DIM
    pygame.draw.rect(surface, colour, rect, border_radius=5)
    pygame.draw.rect(surface, edge, rect, 1, border_radius=5)
    _layout_rect = _text(surface, label, metrics.LAYOUT['journey.keycap.font_15'], rect.centerx, rect.centery, TEXT, True, "center")


# 作用：将无界面战斗状态映射为键盘输入和 pygame 展示。
# 输入：无。
# 输出：FoolJourneyScene 实例。
class FoolJourneyScene:
    # 作用：初始化场景或展示状态及所需资源。
    # 输入：无。
    # 输出：无（返回 None）。
    def __init__(self):
        self.game = FoolJourneyGame()
        self.card_img = None
        self.next_card_img = None
        self.particles = []
        self.texts = []
        self.parry_fx = []
        self.show_status = False
        self._thumb_cache = {}
        self.major_cards = [
            ("过去", "星星", self._load_thumb("18_The_Star.png")),
            ("现在", "月亮", self._load_thumb("19_The_Moon.png")),
            ("未来", "太阳", self._load_thumb("20_The_Sun.png")),
        ]
        self.minor_cards = [
            ("过去", "宝剑 A", self._load_thumb("23_Ace_of_Swords.png")),
            ("现在", "星币 A", self._load_thumb("37_Ace_of_Pentacles.png")),
            ("未来", "圣杯 A", self._load_thumb("51_Ace_of_Cups.png")),
        ]
        self.left_panel = LEFT.copy()
        self.right_panel = RIGHT.copy()
        self._consume_events()


    # 作用：从规则对象代理读取属性，可调用对象额外消费展示事件。
    # 输入：name 名称。
    # 输出：代理属性值或包装后的可调用对象。
    def __getattr__(self, name):
        game = self.__dict__.get("game")
        if game is None:
            raise AttributeError(name)
        value = getattr(game, name)
        if callable(value):
            # 作用：调用被代理方法并消费其产生的展示事件。
            # 输入：*args 位置参数、**kwargs 关键字参数。
            # 输出：原被代理方法的返回值。
            def delegated(*args, **kwargs):
                result = value(*args, **kwargs)
                self._consume_events()
                return result
            return delegated
        return value

    # 作用：将已有规则字段写回对局，其余字段写入场景自身。
    # 输入：name 名称、value 数值。
    # 输出：无（返回 None）。
    def __setattr__(self, name, value):
        game = self.__dict__.get("game")
        if game is not None and name in game.__dict__:
            setattr(game, name, value)
        else:
            object.__setattr__(self, name, value)

    # 作用：消费规则事件以更新贴图、粒子、浮字和格挡效果。
    # 输入：无。
    # 输出：无（返回 None）。
    def _consume_events(self):
        for event in self.game.drain_events():
            kind, payload = event["kind"], event["payload"]
            if kind == "reset":
                self.particles.clear()
                self.texts.clear()
                self.parry_fx.clear()
                self.show_status = False
            elif kind == "room_entered":
                self.card_img = self._load_card(payload["room"]["file"] + ".png")
                index = payload["index"] + 1
                self.next_card_img = (self._load_card(ROOMS[index]["file"] + ".png")
                                      if index < len(ROOMS) else None)
                self.parry_fx.clear()
            elif kind == "room_cleared":
                self.parry_fx.clear()
            elif kind == "particle":
                self.particles.append(payload["particle"])
            elif kind == "text":
                self.texts.append(payload["text"])
            elif kind == "parry":
                self.parry_fx.append(payload["effect"])

    # 作用：采样持续按键，推进规则模拟并更新展示粒子。
    # 输入：dt 时间步（秒）。
    # 输出：无（返回 None）。
    def update(self, dt):
        keys = pygame.key.get_pressed()
        mapping = ((pygame.K_w, "up"), (pygame.K_s, "down"),
                   (pygame.K_a, "left"), (pygame.K_d, "right"),
                   (pygame.K_j, "fire"))
        self.game.command("tick", dt=dt,
                          held=[action for key, action in mapping if keys[key]])
        self._consume_events()
        self._update_particles(dt)

    # 作用：加载并缩放房间牌面，读取失败时忽略。
    # 输入：name 名称。
    # 输出：缩放后的 Surface；加载失败为 None。
    def _load_card(self, name):
        try:
            image = pygame.image.load(asset_path("cards", "faces", "soul78", name))
            return pygame.transform.smoothscale(image.convert_alpha(),
                                                (CARD.w, CARD.h))
        except Exception:
            return None


    # 作用：加载并缩放牌阵缩略图，读取失败时忽略。
    # 输入：name 名称。
    # 输出：缩放后的 Surface；加载失败为 None。
    def _load_thumb(self, name):
        try:
            image = pygame.image.load(asset_path("cards", "faces", "soul78", name))
            return pygame.transform.smoothscale(image.convert_alpha(),
                                                (128, 220))
        except Exception:
            return None


    # 作用：按目标尺寸缩放缩略图并复用缓存。
    # 输入：image 原始图像、width 宽度、height 高度。
    # 输出：缓存的缩放 Surface；原图缺失为 None。
    def _thumb(self, image, width, height):
        """按当前牌阵尺寸缩放缩略图；相同尺寸只算一次。"""
        if image is None:
            return None
        key = (id(image), width, height)
        cached = self._thumb_cache.get(key)
        if cached is None:
            cached = pygame.transform.smoothscale(image, (width, height))
            self._thumb_cache[key] = cached
        return cached


    # 作用：按当前阶段处理键鼠事件并产生场景切换指令。
    # 输入：event 待处理事件。
    # 输出：场景切换指令字符串；无切换时为 None。
    def handle_event(self, event):
        if event.type == pygame.KEYUP and event.key == pygame.K_k:
            self.game.command("guard_up")
            self._consume_events()
            return None
        if event.type != pygame.KEYDOWN:
            return None
        actions = {pygame.K_j: "fire", pygame.K_k: "guard_down",
                   pygame.K_u: "ultimate"}
        if event.key in actions:
            self.game.command(actions[event.key])
            self._consume_events()
        elif event.key == pygame.K_TAB:
            self.show_status = not self.show_status
        elif event.key == pygame.K_r and (self.over or self.victory):
            self.game.command("restart")
            self._consume_events()
            return "restart"
        elif event.key == pygame.K_ESCAPE:
            return "menu"
        return None


    # 作用：推进粒子、浮字及格挡特效并清除过期项。
    # 输入：dt 时间步（秒）。
    # 输出：无（返回 None）。
    def _update_particles(self, dt):
        for particle in self.particles:
            particle["life"] -= dt
            particle["x"] += particle["vx"]
            particle["y"] += particle["vy"]
            particle["vx"] *= 0.93
            particle["vy"] *= 0.93
        self.particles = [p for p in self.particles if p["life"] > 0]
        for text in self.texts:
            text["life"] -= dt
            text["y"] -= 26 * dt
        self.texts = [t for t in self.texts if t["life"] > 0]
        for fx in self.parry_fx:
            fx["life"] -= dt
        self.parry_fx = [fx for fx in self.parry_fx if fx["life"] > 0]


    # 作用：依据实际显示缩放调整左右栏边界，内沿紧贴牌面。
    # 输入：无。
    # 输出：无（返回 None）。
    def _sync_panels(self):
        """把左右栏外端拉伸到桌布金框内沿，内端贴住卡牌；内容尺寸不变。"""
        left = float(TABLE_FRAME.left)
        right = float(TABLE_FRAME.right)
        pres = presentation_active()
        if pres is not None:
            pres.update()
            ww, _ = pres.window.get_size()
            scale = max(0.01, pres.scale)
            ox, _ = pres.offset
            # 背景按窗口拉伸，再把窗口坐标换算回 1440×900 的 UI 画布
            left = (left * ww / W - ox) / scale
            right = (right * ww / W - ox) / scale
        outer_left = max(0, int(round(left)) + metrics.LAYOUT['journey.panel_inset'])
        outer_right = min(W, int(round(right)) - metrics.LAYOUT['journey.panel_inset'])
        outer_left = min(outer_left, CARD.left - 80)
        outer_right = max(outer_right, CARD.right + 80)
        self.left_panel = pygame.Rect(outer_left, CARD.y + metrics.LAYOUT['journey.panel_dy'],
                                      CARD.left - outer_left, metrics.LAYOUT['journey.panel_h'])
        self.right_panel = pygame.Rect(CARD.right, CARD.y + metrics.LAYOUT['journey.panel_dy'],
                                       outer_right - CARD.right, metrics.LAYOUT['journey.panel_h'])


    # 作用：绘制当前场景及其状态和覆盖层。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def draw(self, surface):
        self._sync_panels()
        style.draw_table(surface, W, H)
        self._draw_backdrop(surface)
        if self.scroll > 0 and self.room_index + 1 < len(ROOMS):
            self._draw_card(surface, self.next_card_img,
                            CARD.y - CARD.h + self.scroll, True)
        self._draw_card(surface, self.card_img, CARD.y + self.scroll)
        self._draw_level_banner(surface)
        self._draw_arena(surface)
        self._draw_boss_bar(surface)
        for fx in self.parry_fx:
            ratio = fx["life"] / fx["max"]
            radius = 96
            glow = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            for yy in range(radius * 2):
                for xx in range(radius * 2):
                    dist = math.hypot(xx - radius, yy - radius)
                    if dist >= radius:
                        continue
                    alpha = int(150 * (1.0 - dist / radius) ** 2 * ratio)
                    if alpha > 0:
                        glow.set_at((xx, yy), (255, 255, 255, alpha))
            surface.blit(glow, (fx["x"] - radius, fx["y"] - radius))
        self._draw_ui(surface)
        if getattr(self, "show_status", False):
            self._draw_status_overlay(surface)
        self._draw_overlay(surface)


    # 作用：绘制战场背景及装饰。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_backdrop(self, surface):
        # 两侧的暗纹与星点
        for index in range(70):
            x = (index * 97 + 31) % W
            y = (index * 53 + 17) % H
            if CARD.left - 10 < x < CARD.right + 10:
                continue
            alpha = 25 + (index * 13) % 45
            dot = pygame.Surface((2, 2), pygame.SRCALPHA)
            dot.fill((*GOLD, alpha))
            surface.blit(dot, (x, y))


    # 作用：在指定纵坐标绘制房间牌面与可选遮罩。
    # 输入：surface 绘制目标、image 原始图像、top、shade。
    # 输出：无（返回 None）。
    def _draw_card(self, surface, image, top, shade=True):
        rect = pygame.Rect(CARD.x, int(top), CARD.w, CARD.h)
        if image is not None:
            surface.blit(image, rect.topleft)
        else:
            pygame.draw.rect(surface, INK, rect)
        pygame.draw.rect(surface, GOLD_DIM, rect, 2)
        pygame.draw.rect(surface, GOLD, rect, 1)
        if shade:
            top_shade = pygame.Surface((CARD.w, 120), pygame.SRCALPHA)
            for row in range(120):
                alpha = int(150 * (1 - row / 120))
                pygame.draw.line(top_shade, (5, 5, 7, alpha),
                                 (0, row), (CARD.w, row))
            surface.blit(top_shade, (rect.x, rect.y))
            bottom_shade = pygame.Surface((CARD.w, 120), pygame.SRCALPHA)
            for row in range(120):
                alpha = int(150 * (row / 120))
                pygame.draw.line(bottom_shade, (5, 5, 7, alpha),
                                 (0, row), (CARD.w, row))
            surface.blit(bottom_shade, (rect.x, rect.bottom - 120))


    # 作用：绘制战斗区域、房间牌面及场内对象。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_arena(self, surface):
        for enemy in self.enemies:
            if enemy.hp > 0:
                self._draw_enemy(surface, enemy)
        # 玩家拖尾
        for index, (x, y, life) in enumerate(self.player.trail):
            alpha = int(100 * (index / max(1, len(self.player.trail))))
            ghost = pygame.Surface((18, 18), pygame.SRCALPHA)
            pygame.draw.circle(ghost, (*GOLD, alpha), (9, 9), 7)
            surface.blit(ghost, (x - 9, y - 9))
        self._draw_player(surface)
        # 粉色场景物：月之灯
        lantern = self.lantern
        lx, ly = lantern["x"], lantern["y"]
        colour = GOLD_HI if lantern["active"] else PINK
        glow = pygame.Surface((96, 96), pygame.SRCALPHA)
        for radius in range(40, 10, -4):
            pygame.draw.circle(glow, (*colour, 16), (48, 48), radius)
        surface.blit(glow, (lx - 48, ly - 48))
        pygame.draw.circle(surface, colour, (lx, ly), 13, 2)
        pygame.draw.circle(surface, (24, 16, 28), (lx, ly), 9)
        pygame.draw.circle(surface, colour, (lx, ly), 4)
        for index in range(4):
            angle = index / 4 * math.tau + self.time
            pygame.draw.line(surface, colour, (lx, ly),
                             (lx + math.cos(angle) * 20,
                              ly + math.sin(angle) * 20), 1)

        # 子弹（尾迹合并到一张图层，避免每颗子弹都开全屏 Surface）
        trail_layer = pygame.Surface((W, H), pygame.SRCALPHA)
        for bullet in self.bullets:
            self._draw_bullet(surface, bullet, trail_layer)
        surface.blit(trail_layer, (0, 0))
        # 粒子
        for particle in self.particles:
            ratio = particle["life"] / particle["max"]
            colour = particle["colour"]
            alpha = int(220 * ratio)
            radius = max(1, int(particle["size"] * ratio + 0.5))
            dot = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            pygame.draw.circle(dot, (*colour, alpha), (radius, radius), radius)
            surface.blit(dot, (particle["x"] - radius, particle["y"] - radius))
        # 飘字
        for text in self.texts:
            alpha = _clamp(text["life"] / 0.8, 0, 1)
            _layout_rect = _text(surface, text["text"], metrics.LAYOUT['journey.arena.font_15'], text["x"], text["y"],
                  text["colour"], True, "center")
            metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_arena.939', ('journey.arena.font_15',))


    # 作用：绘制玩家、移动轨迹及战斗反馈。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_player(self, surface):
        player = self.player
        if player.invuln > 0 and int(player.invuln * 30) % 2 == 0:
            return
        x, y = player.x, player.y
        facing = player.facing
        # 光晕
        glow = pygame.Surface((72, 72), pygame.SRCALPHA)
        for radius in range(30, 6, -3):
            alpha = int(2 + (30 - radius) * 1.6)
            pygame.draw.circle(glow, (*GOLD, alpha), (36, 36), radius)
        surface.blit(glow, (x - 36, y - 36))
        # 小圆球本体（暂时取消帽子/披风）
        body = 8 if player.small else 13
        pygame.draw.circle(surface, (240, 228, 205), (int(x), int(y)), body)
        pygame.draw.circle(surface, GOLD_HI, (int(x), int(y)), body, 2)
        pygame.draw.circle(surface, (255, 250, 240),
                           (int(x - body * 0.3), int(y - body * 0.3)),
                           max(2, body // 3))
        if player.muzzle > 0:
            length = 18 + 8 * (player.muzzle / 0.12)
            end = (x + facing[0] * length, y + facing[1] * length)
            pygame.draw.line(surface, GOLD_HI, (x, y), end, 2)
            pygame.draw.circle(surface, GOLD_HI, (int(end[0]), int(end[1])), 3)
        if player.hit_flash > 0:
            pygame.draw.circle(surface, RED, (int(x), int(y)), 18, 2)
        if player.parry_time > 0:
            ang = self.time * 16.0
            radius = 30
            px = x + math.cos(ang) * radius
            py = y + math.sin(ang) * radius
            tip = (px + math.cos(ang + math.pi / 2) * 12,
                   py + math.sin(ang + math.pi / 2) * 12)
            pygame.draw.line(surface, PINK, (px, py), tip, 4)
            pygame.draw.circle(surface, (255, 230, 245), (int(px), int(py)), 3)


    # 作用：绘制敌人及其受击反馈。
    # 输入：surface 绘制目标、enemy 敌人对象。
    # 输出：无（返回 None）。
    def _draw_enemy(self, surface, enemy):
        x, y = int(enemy.x), int(enemy.y)
        if enemy.boss:
            # 大一圈的“月之祭司”：环 + 眼
            glow = pygame.Surface((160, 160), pygame.SRCALPHA)
            for radius in range(64, 30, -6):
                pygame.draw.circle(glow, (*VIOLET, 12), (80, 80), radius, 1)
            surface.blit(glow, (x - 80, y - 80))
            pygame.draw.circle(surface, (26, 18, 30), (x, y), 40)
            pygame.draw.circle(surface, PURPLE, (x, y), 40, 2)
            pygame.draw.circle(surface, GOLD_DIM, (x, y), 30, 1)
            for index in range(8):
                angle = index / 8 * math.tau + self.time * 0.5
                px = x + math.cos(angle) * 48
                py = y + math.sin(angle) * 48
                pygame.draw.circle(surface, VIOLET, (int(px), int(py)), 3)
            pygame.draw.ellipse(surface, GOLD, (x - 18, y - 8, 36, 16), 2)
            pygame.draw.circle(surface, GOLD_HI if enemy.hit_flash <= 0 else RED,
                               (x, y), 7)
            pygame.draw.circle(surface, (20, 14, 24), (x, y), 3)
        else:
            # 小怪：菱形 + 眼
            points = [(x, y - 16), (x + 14, y), (x, y + 16), (x - 14, y)]
            pygame.draw.polygon(surface, (30, 20, 36), points)
            pygame.draw.polygon(surface, PURPLE if enemy.hit_flash <= 0 else RED,
                                points, 2)
            pygame.draw.circle(surface, PURPLE, (x, y), 5)
            pygame.draw.circle(surface, (16, 10, 20), (x, y), 2)
            # 血条
            if enemy.hp < enemy.max_hp:
                rect = pygame.Rect(x - 16, y - 26, 32, 3)
                _bar(surface, rect, enemy.hp / enemy.max_hp, PURPLE,
                     (24, 18, 28), (60, 44, 70))
        if enemy.hit_flash > 0:
            pygame.draw.circle(surface, (255, 230, 190), (x, y),
                               enemy.radius + 2, 1)


    # 作用：绘制子弹及其尾迹，可复用尾迹图层。
    # 输入：surface 绘制目标、bullet 子弹对象、trail_layer 可复用尾迹表面。
    # 输出：无（返回 None）。
    def _draw_bullet(self, surface, bullet, trail_layer=None):
        # 尾迹
        for index in range(len(bullet.trail) - 1):
            start = bullet.trail[index]
            end = bullet.trail[index + 1]
            alpha = int(140 * (index / max(1, len(bullet.trail))))
            width = 1 if index < len(bullet.trail) - 3 else 2
            target = trail_layer if trail_layer is not None else surface
            pygame.draw.line(target, (*bullet.colour, alpha), start, end, width)
        # 光晕
        radius = bullet.radius
        glow = pygame.Surface((radius * 6, radius * 6), pygame.SRCALPHA)
        for step in range(3, 0, -1):
            pygame.draw.circle(glow, (*bullet.colour, 30),
                               (radius * 3, radius * 3), radius + step * 2)
        surface.blit(glow, (bullet.x - radius * 3, bullet.y - radius * 3))
        pygame.draw.circle(surface, bullet.colour,
                           (int(bullet.x), int(bullet.y)), radius)
        pygame.draw.circle(surface, (255, 240, 220),
                           (int(bullet.x), int(bullet.y)), max(1, radius - 2))


    # 作用：绘制当前首领名称和生命条。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_boss_bar(self, surface):
        if self.phase == "clear":
            # 间隙里 Boss 条让位给下面的「下一关」横幅
            return
        boss = self.boss
        rect = pygame.Rect(CARD.x + metrics.LAYOUT['journey.boss_margin'], CARD.y + metrics.LAYOUT['journey.boss_top'], CARD.w - 2 * metrics.LAYOUT['journey.boss_margin'], metrics.LAYOUT['journey.boss_h'])
        _layout_rect = _text(surface, f"{self.room['title']}", metrics.LAYOUT['journey.boss_bar.font_16'], rect.x, rect.y - 20,
              GOLD_HI, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_boss_bar.1042', ('journey.boss_bar.font_16', 'journey.boss_h', 'journey.boss_margin', 'journey.boss_top'))
        _layout_rect = _text(surface, f"第 {self.room_index + 1} / {len(ROOMS)} 间 · "
                       f"{self.room['role']}", metrics.LAYOUT['journey.boss_bar.font_12'], rect.right, rect.y - 18,
              DIM, False, "topright")
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_boss_bar.1044', ('journey.boss_bar.font_12', 'journey.boss_h', 'journey.boss_margin', 'journey.boss_top'))
        metrics.region(surface, rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_boss_bar.1047', ('journey.boss_h', 'journey.boss_margin', 'journey.boss_top'))
        _bar(surface, rect, boss.hp / boss.max_hp, (168, 76, 96),
             (26, 18, 26), GOLD_DIM)
        _layout_rect = _text(surface, f"{max(0, int(boss.hp))} / {boss.max_hp}", metrics.LAYOUT['journey.boss_bar.font_12'],
              rect.centerx, rect.centery, TEXT, True, "center")
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_boss_bar.1049', ('journey.boss_bar.font_12', 'journey.boss_h', 'journey.boss_margin', 'journey.boss_top'))


    # 作用：绘制房间标题及进入或清房阶段提示。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_level_banner(self, surface):
        """3/4 卡牌高处的「下一关」横幅；新房间倒计时也用它。"""
        if self.phase == "clear":
            if self.room_index + 1 >= len(ROOMS):
                title = "旅途终点"
            else:
                title = ROOMS[self.room_index + 1]["title"]
            countdown = None
        elif self.intro_timer > 0:
            title = self.room["title"]
            countdown = max(1, int(math.ceil(self.intro_timer)))
        else:
            return

        width = metrics.LAYOUT['journey.banner_w']       # 约 1/4 卡牌高度宽
        height = metrics.LAYOUT['journey.banner_h'] if countdown is None else metrics.LAYOUT['journey.countdown_h']
        rect = pygame.Rect(CARD.centerx - width // 2,
                           CARD.y + metrics.LAYOUT['journey.banner_y'], width, height)
        layer = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(layer, (10, 8, 12, 210), (0, 0, width, height),
                         border_radius=8)
        pygame.draw.rect(layer, (*GOLD_DIM, 220), (0, 0, width, height), 1,
                         border_radius=8)
        pygame.draw.line(layer, (*GOLD, 120), (12, 1), (width - 12, 1))
        _layout_rect = surface.blit(layer, rect.topleft)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_level_banner.1076', ('journey.banner_h', 'journey.banner_w', 'journey.banner_y', 'journey.countdown_h'))

        label = f"下一关：{title}"
        size = 17
        while size > 10 and get_font(size, True).size(label)[0] > width - 20:
            size -= 1
        if countdown is None:
            _layout_rect = _text(surface, label, size, rect.centerx, rect.centery,
                  GOLD_HI, True, "center")
            metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_level_banner.1083', ('journey.banner_h', 'journey.banner_w', 'journey.banner_y', 'journey.countdown_h'))
        else:
            _layout_rect = _text(surface, label, size, rect.centerx, rect.y + 8,
                  GOLD_HI, True, "midtop")
            metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_level_banner.1086', ('journey.banner_h', 'journey.banner_w', 'journey.banner_y', 'journey.countdown_h'))
            _layout_rect = _text(surface, str(countdown), metrics.LAYOUT['journey.level_banner.font_30'], rect.centerx, rect.y + 36,
                  TEXT, True, "midtop")
            metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_level_banner.1088', ('journey.banner_h', 'journey.banner_w', 'journey.banner_y', 'journey.countdown_h', 'journey.level_banner.font_30'))


    # 作用：绘制左右信息栏及各组状态组件。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_ui(self, surface):
        metrics.region(surface, self.left_panel, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_ui.1093', ('journey.panel_dy', 'journey.panel_h', 'journey.panel_inset'))
        _panel(surface, self.left_panel)
        metrics.region(surface, self.right_panel, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_ui.1094', ('journey.panel_dy', 'journey.panel_h', 'journey.panel_inset'))
        _panel(surface, self.right_panel)
        self._draw_hp_mp(surface)
        self._draw_spread(surface)
        self._draw_wasd(surface)
        self._draw_dust(surface)
        self._draw_stats(surface)
        self._draw_keys(surface)


    # 作用：绘制玩家生命、法力及相关状态。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_hp_mp(self, surface):
        player = self.player
        panel = self.left_panel
        x, y = panel.x + metrics.LAYOUT['journey.hud_pad'], panel.y + metrics.LAYOUT['journey.hud_top']
        bar_w = panel.right - metrics.LAYOUT['journey.hud_pad'] - (x + metrics.LAYOUT['journey.bar_label_w'])
        _layout_rect = _text(surface, "愚者", metrics.LAYOUT['journey.hp_mp.font_22'], x, y, TEXT, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1107', ('journey.hp_mp.font_22', 'journey.hud_pad', 'journey.hud_top'))
        _layout_rect = _text(surface, "Lv.1", metrics.LAYOUT['journey.hp_mp.font_13'], x + 66, y + 8, GOLD, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1108', ('journey.hp_mp.font_13', 'journey.hud_pad', 'journey.hud_top'))
        _layout_rect = _text(surface, self.room["title"].upper(), metrics.LAYOUT['journey.hp_mp.font_10'], x + 116, y + 9, DIM)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1109', ('journey.hp_mp.font_10', 'journey.hud_pad', 'journey.hud_top'))
        # HP
        _layout_rect = _text(surface, "HP", metrics.LAYOUT['journey.hp_mp.font_11'], x, y + metrics.LAYOUT['journey.hp_y'], DIM, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1111', ('journey.hp_mp.font_11', 'journey.hud_pad', 'journey.hud_top', 'journey.hp_y'))
        hp_rect = pygame.Rect(x + metrics.LAYOUT['journey.bar_label_w'], y + metrics.LAYOUT['journey.hp_y'], bar_w, metrics.LAYOUT['journey.hp_h'])
        metrics.region(surface, hp_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1113', ('journey.bar_label_w', 'journey.hp_h', 'journey.hp_y', 'journey.hud_pad', 'journey.hud_top'))
        _bar(surface, hp_rect, player.hp / player.max_hp, RED, (34, 20, 22),
             (80, 44, 44))
        _layout_rect = _text(surface, f"{int(player.hp)} / {player.max_hp}", metrics.LAYOUT['journey.hp_mp.font_11'],
              hp_rect.right - 4, hp_rect.centery, TEXT, True, "midright")
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1115', ('journey.bar_label_w', 'journey.hp_h', 'journey.hp_mp.font_11', 'journey.hp_y', 'journey.hud_pad', 'journey.hud_top'))
        # MP
        _layout_rect = _text(surface, "MP", metrics.LAYOUT['journey.hp_mp.font_11'], x, y + metrics.LAYOUT['journey.mp_y'], DIM, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1118', ('journey.hp_mp.font_11', 'journey.hud_pad', 'journey.hud_top', 'journey.mp_y'))
        mp_rect = pygame.Rect(x + metrics.LAYOUT['journey.bar_label_w'], y + metrics.LAYOUT['journey.mp_y'], bar_w, metrics.LAYOUT['journey.mp_h'])
        metrics.region(surface, mp_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1120', ('journey.bar_label_w', 'journey.hud_pad', 'journey.hud_top', 'journey.mp_h', 'journey.mp_y'))
        _bar(surface, mp_rect, player.mp / player.max_mp, BLUE, (18, 28, 38),
             (44, 70, 92))
        _layout_rect = _text(surface, f"{int(player.mp)} / {player.max_mp}", metrics.LAYOUT['journey.hp_mp.font_10'],
              mp_rect.right - 4, mp_rect.centery, TEXT, False, "midright")
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1122', ('journey.bar_label_w', 'journey.hp_mp.font_10', 'journey.hud_pad', 'journey.hud_top', 'journey.mp_h', 'journey.mp_y'))
        # 冲刺 / 命运组冷却
        _layout_rect = _text(surface, "格挡", metrics.LAYOUT['journey.hp_mp.font_10'], x, y + metrics.LAYOUT['journey.cooldown_y'], DIM)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1125', ('journey.hp_mp.font_10', 'journey.hud_pad', 'journey.hud_top', 'journey.cooldown_y', 'journey.cooldown_w', 'journey.parry_x', 'journey.ult_x'))
        dash_rect = pygame.Rect(x + metrics.LAYOUT['journey.parry_x'], y + metrics.LAYOUT['journey.cooldown_y'], metrics.LAYOUT['journey.cooldown_w'], metrics.LAYOUT['journey.cooldown_h'])
        metrics.region(surface, dash_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1127', ('journey.cooldown_h', 'journey.cooldown_w', 'journey.cooldown_y', 'journey.hud_pad', 'journey.hud_top', 'journey.parry_x'))
        _bar(surface, dash_rect,
             1 - min(1, player.parry_cd / 0.5), GOLD,
             (32, 26, 22), (60, 48, 30))
        _layout_rect = _text(surface, "K", metrics.LAYOUT['journey.hp_mp.font_11'], dash_rect.right + 8, y + metrics.LAYOUT['journey.cooldown_y'] - 3, GOLD if player.dash_ready else DIM, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1130', ('journey.hp_mp.font_11', 'journey.hud_pad', 'journey.hud_top', 'journey.cooldown_y', 'journey.cooldown_w', 'journey.parry_x', 'journey.ult_x'))
        _layout_rect = _text(surface, "命运组", metrics.LAYOUT['journey.hp_mp.font_10'], x + metrics.LAYOUT['journey.ult_x'] - 44, y + metrics.LAYOUT['journey.cooldown_y'], DIM)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1131', ('journey.hp_mp.font_10', 'journey.hud_pad', 'journey.hud_top', 'journey.cooldown_y', 'journey.cooldown_w', 'journey.parry_x', 'journey.ult_x'))
        ult_rect = pygame.Rect(x + metrics.LAYOUT['journey.ult_x'], y + metrics.LAYOUT['journey.cooldown_y'], metrics.LAYOUT['journey.cooldown_w'], metrics.LAYOUT['journey.cooldown_h'])
        metrics.region(surface, ult_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1133', ('journey.cooldown_h', 'journey.cooldown_w', 'journey.cooldown_y', 'journey.hud_pad', 'journey.hud_top', 'journey.ult_x'))
        _bar(surface, ult_rect, 1 - min(1, player.ult_cd / 3.0), GOLD,
             (32, 26, 22), (60, 48, 30))
        _layout_rect = _text(surface, "U", metrics.LAYOUT['journey.hp_mp.font_11'], ult_rect.right + 8, y + metrics.LAYOUT['journey.cooldown_y'] - 3, GOLD if player.mp >= 25 else DIM, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_hp_mp.1135', ('journey.hp_mp.font_11', 'journey.hud_pad', 'journey.hud_top', 'journey.cooldown_y', 'journey.cooldown_w', 'journey.parry_x', 'journey.ult_x'))


    # 作用：按栏宽和可用高度计算三牌尺寸，过窄时使用叠放。
    # 输入：panel 栏区域。
    # 输出：牌宽、牌高、三个中心横坐标和首行顶部坐标。
    def _spread_metrics(self, panel):
        """按栏宽/可用高度算三张牌的大小和中心；过窄时按最小尺寸堆叠。"""
        row1_top = panel.y + metrics.LAYOUT['journey.spread_top']
        wasd_top = panel.bottom - metrics.LAYOUT['journey.spread_bottom']
        max_h = max(metrics.LAYOUT['journey.spread_min_h'], (wasd_top - row1_top - metrics.LAYOUT['journey.spread_reserved']) // 2)
        fit_w = max(1, (panel.w - 2 * metrics.LAYOUT['journey.spread_edge'] - 2 * metrics.LAYOUT['journey.spread_gap']) // 3)
        card_h = min(int(round(fit_w * CARD_ASPECT)), max_h)
        if fit_w < metrics.LAYOUT['journey.spread_min_w']:
            # 尺寸过小：不再缩小，三张牌按 1→2→3 顺序自动叠放
            card_w = metrics.LAYOUT['journey.spread_min_w']
            card_h = int(round(card_w * CARD_ASPECT))
        else:
            card_w = max(1, int(round(card_h / CARD_ASPECT)))
            if card_w > fit_w:
                card_w = fit_w
                card_h = int(round(card_w * CARD_ASPECT))
        eps = max(0.0, (metrics.LAYOUT['journey.spread_edge'] + card_w / 2 - panel.w / 6) / panel.w)
        centers = (
            panel.x + panel.w * (1 / 6 + eps),
            panel.x + panel.w * 0.5,
            panel.x + panel.w * (5 / 6 - eps),
        )
        return card_w, card_h, centers, row1_top


    # 作用：绘制主、副三牌阵。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_spread(self, surface):
        panel = self.left_panel
        width, height, centers, row1_top = self._spread_metrics(panel)
        self._draw_spread_row(
            surface, panel, row1_top - 24, width, height, centers,
            "主三牌阵", "大阿卡纳", self.major_cards)
        self._draw_spread_row(
            surface, panel, row1_top + height + metrics.LAYOUT['journey.spread_row_gap'], width, height, centers,
            "副三牌阵", "小阿卡纳", self.minor_cards)


    # 作用：绘制一行三牌阵标题、缩略图及牌位标签。
    # 输入：surface 绘制目标、panel 栏区域、title_y、width 宽度、height 高度、centers、title、note、cards。
    # 输出：无（返回 None）。
    def _draw_spread_row(self, surface, panel, title_y, width, height,
                         centers, title, note, cards):
        _layout_rect = _text(surface, title, metrics.LAYOUT['journey.spread_row.font_15'], panel.x + 16, title_y, GOLD_HI, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_spread_row.1173', ('journey.spread_row.font_15', 'journey.spread_top', 'journey.spread_bottom', 'journey.spread_edge', 'journey.spread_gap', 'journey.spread_min_h', 'journey.spread_min_w', 'journey.spread_reserved', 'journey.spread_row_gap'))
        _layout_rect = _text(surface, note, metrics.LAYOUT['journey.spread_row.font_10'], panel.x + 94, title_y + 4, DIM)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_spread_row.1174', ('journey.spread_row.font_10', 'journey.spread_top', 'journey.spread_bottom', 'journey.spread_edge', 'journey.spread_gap', 'journey.spread_min_h', 'journey.spread_min_w', 'journey.spread_reserved', 'journey.spread_row_gap'))
        for index, center in enumerate(centers):
            card_rect = pygame.Rect(int(round(center - width / 2)),
                                    title_y + 24, width, height)
            metrics.region(surface, card_rect, f"journey.spread.{title}.{index}", (
                'journey.panel_inset', 'journey.panel_h', 'journey.panel_dy',
                'journey.spread_top', 'journey.spread_bottom',
                'journey.spread_edge', 'journey.spread_gap',
                'journey.spread_min_h', 'journey.spread_min_w',
                'journey.spread_reserved', 'journey.spread_row_gap'),
                label=title)
            image = cards[index][2]
            if image is not None:
                scaled = self._thumb(image, width, height)
                if scaled is not None:
                    surface.blit(scaled, card_rect.topleft)
            pygame.draw.rect(surface, GOLD_DIM, card_rect, 1, border_radius=3)
            pygame.draw.rect(surface, (*GOLD, 60), card_rect.inflate(4, 4), 1,
                             border_radius=4)
            _layout_rect = _text(surface, cards[index][0], metrics.LAYOUT['journey.spread_row.font_9'], card_rect.centerx,
                  card_rect.bottom + 5, DIM, False, "midtop")
            metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_spread_row.1186' + ':' + str(index), ('journey.spread_row.font_9', 'journey.spread_top', 'journey.spread_bottom', 'journey.spread_edge', 'journey.spread_gap', 'journey.spread_min_h', 'journey.spread_min_w', 'journey.spread_reserved', 'journey.spread_row_gap'))
            _layout_rect = _text(surface, cards[index][1], metrics.LAYOUT['journey.spread_row.font_10'], card_rect.centerx,
                  card_rect.bottom + 17, GOLD, True, "midtop")
            metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_spread_row.1188' + ':' + str(index), ('journey.spread_row.font_10', 'journey.spread_top', 'journey.spread_bottom', 'journey.spread_edge', 'journey.spread_gap', 'journey.spread_min_h', 'journey.spread_min_w', 'journey.spread_reserved', 'journey.spread_row_gap'))


    # 作用：绘制移动方向按键及实时按下状态。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_wasd(self, surface):
        size, gap = metrics.LAYOUT['journey.wasd_size'], metrics.LAYOUT['journey.wasd_gap']
        panel = self.left_panel
        pad_w = size * 3 + gap * 2
        pad_h = size * 2 + gap
        hint1 = "八方向移动"
        hint2 = "J 连射 · K 格挡"
        block_w = max(80, get_font(10, False).size(hint1)[0],
                      get_font(10, False).size(hint2)[0])
        total = block_w + 16 + pad_w
        start = panel.centerx - total // 2
        pad_x = start + block_w + 16
        pad_y = panel.bottom - metrics.LAYOUT['journey.wasd_bottom'] - pad_h
        text_y = pad_y + (pad_h - 50) // 2
        _layout_rect = _text(surface, "移动", metrics.LAYOUT['journey.wasd.font_14'], start, text_y, GOLD_HI, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_wasd.1205', ('journey.wasd.font_14', 'journey.wasd_bottom', 'journey.wasd_gap', 'journey.wasd_size'))
        _layout_rect = _text(surface, "WASD", metrics.LAYOUT['journey.wasd.font_11'], start + 44, text_y + 2, DIM)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_wasd.1206', ('journey.wasd.font_11', 'journey.wasd_bottom', 'journey.wasd_gap', 'journey.wasd_size'))
        _layout_rect = _text(surface, hint1, metrics.LAYOUT['journey.wasd.font_10'], start, text_y + 24, DIM)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_wasd.1207', ('journey.wasd.font_10', 'journey.wasd_bottom', 'journey.wasd_gap', 'journey.wasd_size'))
        _layout_rect = _text(surface, hint2, metrics.LAYOUT['journey.wasd.font_10'], start, text_y + 42, DIM)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_wasd.1208', ('journey.wasd.font_10', 'journey.wasd_bottom', 'journey.wasd_gap', 'journey.wasd_size'))
        metrics.region(surface, pygame.Rect(pad_x + size + gap, pad_y, size, size), 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_wasd.1209', ('journey.keycap.font_15', 'journey.wasd_bottom', 'journey.wasd_gap', 'journey.wasd_size'))
        _keycap(surface, pygame.Rect(pad_x + size + gap, pad_y, size, size), "W")
        metrics.region(surface, pygame.Rect(pad_x, pad_y + size + gap, size, size), 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_wasd.1210', ('journey.keycap.font_15', 'journey.wasd_bottom', 'journey.wasd_gap', 'journey.wasd_size'))
        _keycap(surface, pygame.Rect(pad_x, pad_y + size + gap, size, size), "A")
        metrics.region(surface, pygame.Rect(pad_x + size + gap, pad_y + size + gap, size, size), 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_wasd.1211', ('journey.keycap.font_15', 'journey.wasd_bottom', 'journey.wasd_gap', 'journey.wasd_size'))
        _keycap(surface, pygame.Rect(pad_x + size + gap,
                                     pad_y + size + gap, size, size), "S")
        metrics.region(surface, pygame.Rect(pad_x + (size + gap) * 2, pad_y + size + gap, size, size), 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_wasd.1213', ('journey.keycap.font_15', 'journey.wasd_bottom', 'journey.wasd_gap', 'journey.wasd_size'))
        _keycap(surface, pygame.Rect(pad_x + (size + gap) * 2,
                                     pad_y + size + gap, size, size), "D")


    # 作用：绘制星尘数量。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_dust(self, surface):
        panel = self.right_panel
        x, y = panel.x + metrics.LAYOUT['journey.hud_pad'], panel.y + metrics.LAYOUT['journey.hud_top']
        _layout_rect = _text(surface, "星尘", metrics.LAYOUT['journey.dust.font_13'], x, y, DIM, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_dust.1219', ('journey.dust.font_13', 'journey.hud_pad', 'journey.hud_top'))
        # 星形图标
        cx, cy = x + 24, y + 42
        points = []
        for index in range(10):
            angle = -math.pi / 2 + index * math.pi / 5
            radius = 13 if index % 2 == 0 else 5.5
            points.append((cx + math.cos(angle) * radius,
                           cy + math.sin(angle) * radius))
        pygame.draw.polygon(surface, GOLD, points)
        pygame.draw.polygon(surface, GOLD_HI, points, 1)
        _layout_rect = _text(surface, str(self.dust), metrics.LAYOUT['journey.dust.font_30'], x + 50, y + 26, GOLD_HI, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_dust.1230', ('journey.dust.font_30', 'journey.hud_pad', 'journey.hud_top'))
        _layout_rect = _text(surface, "本局获得", metrics.LAYOUT['journey.dust.font_10'], x + 50, y + 60, DIM)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_dust.1231', ('journey.dust.font_10', 'journey.hud_pad', 'journey.hud_top'))


    # 作用：绘制玩家战斗属性。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_stats(self, surface):
        panel = self.right_panel
        x, y = panel.x + metrics.LAYOUT['journey.hud_pad'], panel.y + metrics.LAYOUT['journey.stats_top']
        right = panel.right - metrics.LAYOUT['journey.hud_pad']
        _layout_rect = _text(surface, "属性", metrics.LAYOUT['journey.stats.font_15'], x, y, GOLD_HI, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_stats.1237', ('journey.hud_pad', 'journey.stats.font_15', 'journey.stats_top'))
        rows = [
            ("攻击", f"{self.player.atk}", GOLD),
            ("速度", f"{self.player.spd:.1f}", TEXT),
            ("暴击", f"{int(self.player.crit * 100)}%", TEXT),
            ("护甲", f"{self.player.armor}", TEXT),
            ("连击", f"{self.player.combo}", GOLD if self.player.combo else DIM),
        ]
        for index, (label, value, colour) in enumerate(rows):
            row_y = y + metrics.LAYOUT['journey.stats_rows_y'] + index * metrics.LAYOUT['journey.stats_row_step']
            _layout_rect = _text(surface, label, metrics.LAYOUT['journey.stats.font_13'], x, row_y, DIM)
            metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_stats.1247' + ':' + str(index), ('journey.hud_pad', 'journey.stats.font_13', 'journey.stats_row_step', 'journey.stats_rows_y', 'journey.stats_top'))
            _layout_rect = _text(surface, value, metrics.LAYOUT['journey.stats.font_15'], right, row_y - 1, colour, True, "topright")
            metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_stats.1248' + ':' + str(index), ('journey.hud_pad', 'journey.stats.font_15', 'journey.stats_row_step', 'journey.stats_rows_y', 'journey.stats_top'))
            pygame.draw.line(surface, (60, 50, 42), (x, row_y + 26),
                             (right, row_y + 26), 1)
        # 当前状态
        _layout_rect = _text(surface, "状态", metrics.LAYOUT['journey.stats.font_12'], x, y + 256, DIM, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_stats.1252', ('journey.hud_pad', 'journey.stats.font_12', 'journey.stats_top'))
        mode = "光" if int(self.time / 10) % 2 == 0 else "暗"
        _layout_rect = _text(surface, f"昼夜：{mode}", metrics.LAYOUT['journey.stats.font_12'], x, y + 276, GOLD)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_stats.1254', ('journey.hud_pad', 'journey.stats.font_12', 'journey.stats_top'))
        _layout_rect = _text(surface, "弹幕：纯弹幕", metrics.LAYOUT['journey.stats.font_12'], x + 150, y + 276, DIM)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_stats.1255', ('journey.hud_pad', 'journey.stats.font_12', 'journey.stats_top'))


    # 作用：绘制战斗功能键及状态。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_keys(self, surface):
        panel = self.right_panel
        x, y = panel.x + metrics.LAYOUT['journey.hud_pad'], panel.y + metrics.LAYOUT['journey.keys_top']
        _layout_rect = _text(surface, "操作", metrics.LAYOUT['journey.keys.font_14'], x, y, GOLD_HI, True)
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_keys.1260', ('journey.hud_pad', 'journey.keys.font_14', 'journey.keys_top'))
        items = [
            ("J", "连射", GOLD),
            ("K", "格挡/缩小", GOLD),
            ("U", "命运组", GOLD),
            ("Tab", "状态", DIM),
            ("Esc", "退出", DIM),
        ]
        for index, (key, label, colour) in enumerate(items):
            row_y = y + metrics.LAYOUT['journey.keys_rows_y'] + index * metrics.LAYOUT['journey.keys_row_step']
            metrics.region(surface, pygame.Rect(x, row_y, metrics.LAYOUT['journey.key_w'], metrics.LAYOUT['journey.key_h']), 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_keys.1270' + ':' + str(index), ('journey.hud_pad', 'journey.key_h', 'journey.key_w', 'journey.keycap.font_15', 'journey.keys_row_step', 'journey.keys_rows_y', 'journey.keys_top'))
            _keycap(surface, pygame.Rect(x, row_y, metrics.LAYOUT['journey.key_w'], metrics.LAYOUT['journey.key_h']), key,
                    colour == GOLD)
            _layout_rect = _text(surface, label, metrics.LAYOUT['journey.keys.font_12'], x + 50, row_y + 5, colour)
            metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_keys.1272' + ':' + str(index), ('journey.hud_pad', 'journey.keys.font_12', 'journey.keys_row_step', 'journey.keys_rows_y', 'journey.keys_top'))


    # 作用：绘制扩展状态覆盖面板。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_status_overlay(self, surface):
        layer = pygame.Surface((W, H), pygame.SRCALPHA)
        layer.fill((5, 5, 7, 170))
        surface.blit(layer, (0, 0))
        x, y = 420, metrics.LAYOUT['journey.status_y']
        _layout_rect = _text(surface, "愚者之旅 · 状态", metrics.LAYOUT['journey.status_overlay.font_28'], W // 2, y - 50, GOLD_HI, True, "center")
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_status_overlay.1279', ('journey.status_overlay.font_28', 'journey.status_y'))
        _layout_rect = _text(surface, f"HP {int(self.player.hp)}/{self.player.max_hp}    "
                       f"MP {int(self.player.mp)}/{self.player.max_mp}    "
                       f"星尘 {self.dust}", metrics.LAYOUT['journey.status_overlay.font_18'], W // 2, y + 10, TEXT, False, "center")
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_status_overlay.1280', ('journey.status_overlay.font_18', 'journey.status_y'))
        _layout_rect = _text(surface, f"攻击 {self.player.atk}    速度 {self.player.spd:.1f}    "
                       f"暴击 {int(self.player.crit * 100)}%    护甲 {self.player.armor}",
              metrics.LAYOUT['journey.status_overlay.font_18'], W // 2, y + 44, TEXT, False, "center")
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_status_overlay.1283', ('journey.status_overlay.font_18', 'journey.status_y'))
        _layout_rect = _text(surface, "主三牌阵：星星 / 月亮 / 太阳 · "
                       "副三牌阵：宝剑 / 星币 / 圣杯",
               metrics.LAYOUT['journey.status_overlay.font_15'], W // 2, y + 90, GOLD, False, "center")
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_status_overlay.1286', ('journey.status_overlay.font_15', 'journey.status_y'))
        _layout_rect = _text(surface, "Tab 关闭", metrics.LAYOUT['journey.status_overlay.font_14'], W // 2, y + 122, DIM, False, "center")
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_status_overlay.1289', ('journey.status_overlay.font_14', 'journey.status_y'))


    # 作用：绘制本模式的覆盖层或替代父类覆盖层。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def _draw_overlay(self, surface):
        if not (self.over or self.victory):
            return
        if self.over_timer < 0.2:
            return
        layer = pygame.Surface((W, H), pygame.SRCALPHA)
        layer.fill((5, 5, 7, 150))
        surface.blit(layer, (0, 0))
        title = "命运终结" if self.over else "命运组 · 成型"
        colour = RED if self.over else GOLD_HI
        _layout_rect = _text(surface, title, metrics.LAYOUT['journey.overlay.font_40'], W // 2, H // 2 - 50, colour, True, "center")
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_overlay.1301', ('journey.overlay.font_40',))
        _layout_rect = _text(surface, "按 R 重开 · Esc 退出", metrics.LAYOUT['journey.overlay.font_15'], W // 2, H // 2 + 10,
              TEXT, False, "center")
        metrics.region(surface, _layout_rect, 'modes.fool_journey.pygame.scene.FoolJourneyScene._draw_overlay.1302', ('journey.overlay.font_15',))



# 作用：运行独立 pygame 窗口与事件循环并在退出时清理。
# 输入：无。
# 输出：无（返回 None）。
def run():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("愚者之旅 · 命运弹幕")
    clock = pygame.time.Clock()
    scene = FoolJourneyScene()
    running = True
    while running:
        dt = min(clock.tick(60) / 1000.0, 0.05)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False
            else:
                scene.handle_event(event)
        scene.update(dt)
        scene.draw(screen)
        pygame.display.flip()
    pygame.quit()
