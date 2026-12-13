"""精美模式：像素塔罗牌、万圣节主题的占卜桌、面板与按钮。

样式照搬旧工程的 ``visuals/ui/styles/exquisite.py``，只把取素材的路径换成
``game.paths``，并补上本项目的注释格式。
"""
import math
import os

import pygame

from game.assets import (get_back_surface, get_blank_surface,
                         get_front_surface, get_magic_frames)
from game.fonts import get_font
from game.presentation import active as presentation_active
from game.presentation import display_mouse_pos
from game.paths import asset_path

# ---------- 颜色 ----------
C_BG = (18, 12, 24)
C_TEXT = (247, 236, 214)
C_TEXT_DIM = (208, 190, 168)
C_ACCENT = (255, 184, 76)
C_BTN = (182, 88, 26)
C_BTN_HOVER = (214, 114, 38)
C_BTN_EDGE = (246, 174, 88)
C_BTN_SEC = (44, 27, 50)
C_BTN_SEC_HOV = (64, 39, 68)
C_BTN_SEC_EDG = (150, 106, 58)
C_SUCCESS = (150, 224, 128)
C_DANGER = (240, 108, 92)
C_DEBUG = (255, 132, 122)
C_ORANGE = (198, 96, 30)
C_ORANGE_EDGE = (250, 178, 96)

# ---------- 面板 ----------
PANEL_TOP = (44, 24, 50)
PANEL_BOT = (19, 10, 25)
PANEL_EDGE = (200, 112, 44)
PANEL_HI = (250, 202, 128)
PANEL_ALPHA = 214

_panel_cache = {}
_button_cache = {}


# 功能：按比例线性插值两种 RGB 颜色。
# 参数：first/second 起止颜色；t 插值比例。
# 返回：整数 RGB 三元组。
def _lerp(first, second, t):
    return tuple(int(first[i] + (second[i] - first[i]) * t)
                 for i in range(3))


# 功能：创建用于裁剪渐变的圆角透明遮罩。
# 参数：w/h 宽高；radius 圆角半径。
# 返回：圆角白色遮罩 Surface。
def _rounded_mask(w, h, radius):
    mask = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, w, h),
                     border_radius=radius)
    return mask


# 功能：生成从顶部到底部的竖直渐变。
# 参数：w/h 宽高；top/bot 起止颜色；alpha 透明度。
# 返回：渐变 Surface。
def _grad_surface(w, h, top, bot, alpha):
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(h):
        colour = _lerp(top, bot, y / max(1, h - 1))
        pygame.draw.line(surf, (*colour, alpha), (0, y), (w, y))
    return surf


# 功能：生成并缓存渐变、描边和铆钉装饰的面板底图。
# 参数：w/h 宽高；radius 圆角半径。
# 返回：面板 Surface，可复用缓存。
def _panel_surface(w, h, radius):
    key = (w, h, radius)
    surf = _panel_cache.get(key)
    if surf is not None:
        return surf

    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    grad = _grad_surface(w, h, PANEL_TOP, PANEL_BOT, PANEL_ALPHA)
    grad.blit(_rounded_mask(w, h, radius), (0, 0),
              special_flags=pygame.BLEND_RGBA_MULT)
    surf.blit(grad, (0, 0))

    pygame.draw.rect(surf, (*PANEL_EDGE, 255), (0, 0, w, h), 2,
                     border_radius=radius)
    pygame.draw.rect(surf, (*PANEL_HI, 60), (4, 4, w - 8, h - 8), 1,
                     border_radius=max(2, radius - 4))
    for px, py in ((7, 7), (w - 9, 7), (7, h - 9), (w - 9, h - 9)):
        pygame.draw.rect(surf, (*PANEL_HI, 150), (px, py, 2, 2))

    _panel_cache[key] = surf
    return surf


# 功能：绘制半透明主题面板。
# 参数：surface 目标画面；rect 面板区域；radius 圆角半径。
# 返回：无。
def draw_panel(surface, rect, radius=14):
    surface.blit(_panel_surface(rect.w, rect.h, radius), rect.topleft)


# 功能：生成并缓存带悬停明暗变化的按钮底图。
# 参数：w/h 宽高；base 底色；edge 边框色；hover 是否悬停。
# 返回：按钮 Surface，可复用缓存。
def _button_surface(w, h, base, edge, hover):
    key = (w, h, base, edge, hover)
    surf = _button_cache.get(key)
    if surf is not None:
        return surf

    top = tuple(min(255, c + (26 if hover else 14)) for c in base)
    bot = tuple(max(0, c - (10 if hover else 20)) for c in base)
    radius = max(4, int(round(h * 0.16)))
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    grad = _grad_surface(w, h, top, bot, 236)
    grad.blit(_rounded_mask(w, h, radius), (0, 0),
              special_flags=pygame.BLEND_RGBA_MULT)
    surf.blit(grad, (0, 0))

    pygame.draw.rect(surf, (*edge, 255), (0, 0, w, h), 2,
                     border_radius=radius)
    pygame.draw.line(surf, (255, 226, 170, 90), (10, 3), (w - 11, 3))
    for rx, ry in ((7, 6), (w - 9, 6), (7, h - 8), (w - 9, h - 8)):
        pygame.draw.rect(surf, (*edge, 170), (rx, ry, 2, 2))
    _button_cache[key] = surf
    return surf


# 功能：在按钮外圈绘制橙色悬停光晕。
# 参数：surface 目标画面；rect 按钮区域。
# 返回：无。
def _draw_glow(surface, rect):
    gw, gh = rect.w + 16, rect.h + 16
    glow = pygame.Surface((gw, gh), pygame.SRCALPHA)
    for inset, alpha in ((8, 22), (5, 30), (2, 38)):
        pygame.draw.rect(
            glow, (255, 150, 60, alpha),
            (inset, inset, gw - 2 * inset, gh - 2 * inset),
            border_radius=12)
    surface.blit(glow, (rect.x - 8, rect.y - 8))


# 功能：居中绘制带深色投影的按钮文字。
# 参数：surface 目标画面；rect 按钮区域；text 文字；size 字号；colour 文字颜色。
# 返回：无。
def _draw_label(surface, rect, text, size, colour):
    font = get_font(size, bold=True)
    shadow = font.render(text, True, (26, 10, 12))
    label = font.render(text, True, colour)
    pos = label.get_rect(center=rect.center).topleft
    surface.blit(shadow, (pos[0] + 1, pos[1] + 1))
    surface.blit(label, pos)


# 功能：按主次、强调和鼠标悬停状态绘制按钮。
# 参数：surface 目标画面；rect 区域；text 文字；big 大号；primary 主按钮；accent 紫金强调；text_size 可选字号。
# 返回：无。
def draw_button(surface, rect, text, big=False, primary=False,
                accent=False, text_size=None):
    hover = rect.collidepoint(display_mouse_pos())
    if accent:
        base, edge = (92, 42, 110), (198, 144, 214)
    elif primary:
        base, edge = (C_BTN_HOVER if hover else C_BTN), C_BTN_EDGE
    else:
        base, edge = (C_BTN_SEC_HOV if hover else C_BTN_SEC), C_BTN_SEC_EDG
    if hover:
        _draw_glow(surface, rect)
    surface.blit(_button_surface(rect.w, rect.h, base, edge, hover),
                 rect.topleft)
    _draw_label(surface, rect, text,
                text_size or (28 if big else 22), C_TEXT)


# 功能：绘制设置页的左右箭头按钮。
# 参数：surface 目标画面；center 中心；side 为 minus 时向左，否则向右；hover 是否悬停；size 边长。
# 返回：无。
def draw_arrow_button(surface, center, side, hover, size=44):
    rect = pygame.Rect(0, 0, size, size)
    rect.center = center
    tile = pygame.Surface((size, size), pygame.SRCALPHA)
    fill = (56, 31, 60, 215) if hover else (30, 17, 36, 190)
    edge = C_ORANGE_EDGE if hover else (120, 78, 40)
    pygame.draw.rect(tile, fill, (0, 0, size, size), border_radius=12)
    pygame.draw.rect(tile, edge, (0, 0, size, size), 2, border_radius=12)
    surface.blit(tile, rect.topleft)
    colour = (255, 226, 150) if hover else C_TEXT
    x, y = center
    hw = max(4, int(round(size * 0.18)))
    hh = max(5, int(round(size * 0.23)))
    if side == "minus":
        points = [(x + hw, y - hh), (x - hw, y), (x + hw, y + hh)]
    else:
        points = [(x - hw, y - hh), (x + hw, y), (x - hw, y + hh)]
    pygame.draw.polygon(surface, colour, points)


_intro_bg_cache = {}
_intro_overlay_cache = {}
_INTRO_VARIANTS = (("intro_bg_high.png", 99999),)


# 功能：按窗口宽度选取存在的开始界面背景路径。
# 参数：width 窗口宽度。
# 返回：适配背景路径，未匹配时返回默认路径。
def _intro_bg_path(width):
    for name, limit in _INTRO_VARIANTS:
        if width < limit:
            path = asset_path("images", name)
            if os.path.exists(path):
                return path
            break
    return asset_path("images", "intro_bg.png")


# 功能：填充场景底色，启用合成层时保持画布透明。
# 参数：surface 目标画面。
# 返回：无；合成背景由 draw_intro_bg 或 draw_table 绘制。
def fill_bg(surface):
    if presentation_active() is not None:
        surface.fill((0, 0, 0, 0))
    else:
        surface.fill(C_BG)


# 功能：绘制开始背景和压暗遮罩，缺图时使用纯色。
# 参数：surface 目标画面；width/height 尺寸；合成模式改绘真实窗口。
# 返回：无。
def draw_intro_bg(surface, width, height):
    # 有合成层时背景画到真实窗口上，并拉伸到整个窗口（覆盖黑边）；
    # 场景的 UI 画在 1440x900 的 canvas 上，保持尺寸 / 位置不变。
    presentation = presentation_active()
    if presentation is not None:
        surface = presentation.window
        width, height = surface.get_size()
    path = _intro_bg_path(width)
    if os.path.exists(path):
        key = (path, width, height)
        if key not in _intro_bg_cache:
            try:
                img = pygame.image.load(path).convert()
                _intro_bg_cache[key] = pygame.transform.smoothscale(
                    img, (width, height))
            except Exception:
                _intro_bg_cache[key] = None
        if _intro_bg_cache[key]:
            surface.blit(_intro_bg_cache[key], (0, 0))
            overlay_key = (width, height)
            if overlay_key not in _intro_overlay_cache:
                overlay = pygame.Surface((width, height), pygame.SRCALPHA)
                overlay.fill((12, 10, 18, 155))
                _intro_overlay_cache[overlay_key] = overlay
            surface.blit(_intro_overlay_cache[overlay_key], (0, 0))
            return
    surface.fill(C_BG)


_TABLE_BG_FILES = ("divination_table.png", "wood_bg.png")
_PIXEL_ART_FILES = {"divination_table.png"}
_table_bg_cache = {}


# 功能：加载并缓存缩放背景，像素素材使用最近邻缩放。
# 参数：name 图片名；width/height 目标尺寸。
# 返回：背景 Surface，加载失败时为 None。
def _scale_bg(name, width, height):
    key = (name, width, height)
    if key not in _table_bg_cache:
        try:
            img = pygame.image.load(asset_path("images", name)).convert()
            if name in _PIXEL_ART_FILES:
                _table_bg_cache[key] = pygame.transform.scale(
                    img, (width, height))
            else:
                _table_bg_cache[key] = pygame.transform.smoothscale(
                    img, (width, height))
        except Exception:
            _table_bg_cache[key] = None
    return _table_bg_cache[key]


# 功能：绘制占卜桌布，缺素材时回退纯色。
# 参数：surface 目标画面；width/height 尺寸；合成模式改绘真实窗口。
# 返回：无。
def draw_table(surface, width, height):
    presentation = presentation_active()
    if presentation is not None:
        surface = presentation.window
        width, height = surface.get_size()
    for name in _TABLE_BG_FILES:
        if not os.path.exists(asset_path("images", name)):
            continue
        bg = _scale_bg(name, width, height)
        if bg:
            surface.blit(bg, (0, 0))
            return
    surface.fill((26, 14, 20))


# 功能：按翻面、飞出和消失进度绘制卡牌。
# 参数：surface 目标画面；card 卡牌状态；base_rect 网格区域；top_y 飞出终点；deck 牌面类型；back 牌背类型。
# 返回：无。
def draw_card(surface, card, base_rect, top_y=20, deck=0, back=0):
    shrink_x = int(base_rect.w * 0.04)
    shrink_y = int(base_rect.h * 0.04)
    card_rect = base_rect.inflate(-shrink_x * 2, -shrink_y * 2)

    w, h = card_rect.size
    y = int(card_rect.y + (top_y - card_rect.y) * card.fly)

    scale = max(abs(math.cos(math.pi * card.flip)), 0.03)
    sw = max(3, int(w * scale))
    sx = card_rect.centerx - sw // 2
    rect = pygame.Rect(sx, y, sw, h)

    base_img = None
    alpha = getattr(card, "num_alpha", 1.0)
    if card.flip < 0.5:
        img = get_back_surface(back, (w, h))
    else:
        img = get_front_surface(deck, card.value, (w, h))
        if alpha < 0.999:
            base_img = get_blank_surface(deck, card.value, (w, h))

    vanish = getattr(card, "vanish", 0.0)
    if vanish > 0.001:
        k = 1.0 - 0.5 * vanish
        nw, nh = max(1, int(sw * k)), max(1, int(h * k))
        rect = pygame.Rect(0, 0, nw, nh)
        rect.center = (sx + sw // 2, y + h // 2)
        sw, h = nw, nh

    if base_img:
        surface.blit(pygame.transform.scale(base_img, (sw, h)),
                     rect.topleft)
    if img and alpha > 0.004:
        scaled = pygame.transform.scale(img, (sw, h))
        if alpha < 0.999:
            scaled = scaled.copy()
            scaled.set_alpha(int(255 * max(0.0, alpha)))
        if vanish > 0.001:
            fade = max(0.0, 2.0 * (1.0 - 0.5 * vanish) - 1.0)
            scaled = scaled.copy()
            scaled.set_alpha(int(255 * fade))
        surface.blit(scaled, rect.topleft)
    elif not base_img and rect.w > 2 and rect.h > 2:
        pygame.draw.rect(surface, (26, 20, 34), rect,
                         border_radius=max(2, rect.w // 10))


# 功能：绘制魔法阵的旋转缩小、停顿及放大消散阶段。
# 参数：surface 目标画面；rect 卡牌区域；phase 为 vanish/hold/appear；t 阶段进度 0..1。
# 返回：无。
def draw_teleport_fx(surface, rect, phase, t):
    t = max(0.0, min(1.0, t))
    radius = math.hypot(rect.w / 2, rect.h / 2)

    if phase == "vanish":
        k = 1.0 - 0.88 * t
        kind, index = "appear", int(t * 12)
    elif phase == "hold":
        k = 0.12
        kind, index = "loop", int(t * 4)
    else:
        k = 0.12 + 0.88 * t
        kind, index = "vanish", int(t * 9)

    frames = get_magic_frames(kind)
    if not frames:
        return
    img = frames[min(index, len(frames) - 1)]
    size = max(8, int(radius * 2 * k))
    img = pygame.transform.scale(img, (size, size))
    surface.blit(img, img.get_rect(center=rect.center))
