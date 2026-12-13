"""B2 lunar score header, rendered procedurally with pygame only."""
from functools import lru_cache
import math

import pygame

from game.fonts import get_font

HEADER_HEIGHT = 146


# 作用：按窗口尺寸计算计分栏边界。
# 输入：width 宽度、height 高度。
# 输出：计分栏 pygame.Rect。
def header_rect(width, height):
    from game.metrics import Ui
    ui = Ui(width, height)
    margin = round(width * 0.05)
    top = round(height * 0.04) - ui.px(7)
    return pygame.Rect(margin, top, width - 2 * margin, ui.px(HEADER_HEIGHT))


GOLD = (204, 152, 86)
LIGHT = (240, 210, 154)
DIM = (97, 75, 54)
PURPLE = (56, 36, 66)
LILAC = (189, 145, 207)
EMPTY = (33, 23, 39)


# 作用：将月相亮格数量限制在零到四之间。
# 输入：score。
# 输出：零到四之间的整数。
def filled_score(score):
    """Clamp the four illuminated slots, without changing the displayed score."""
    return max(0, min(4, int(score)))


# 作用：按可用宽度截断文字并添加省略号。
# 输入：font 字体、text 文字、width 宽度。
# 输出：截断后的字符串，宽度不足时为空串。
def truncate_name(font, text, width):
    text = str(text)
    if font.size(text)[0] <= width:
        return text
    while text and font.size(text + "...")[0] > width:
        text = text[:-1]
    return text + "..." if font.size("...")[0] <= width else ""


# 作用：绘制菱形描边。
# 输入：surface 绘制目标、x 横坐标、y 纵坐标、radius 半径或圆角尺寸、colour 颜色。
# 输出：无（返回 None）。
def _diamond(surface, x, y, radius, colour):
    pygame.draw.polygon(surface, colour,
                        [(x, y - radius), (x + radius, y),
                         (x, y + radius), (x - radius, y)], 1)


# 作用：生成并缓存指定阶段的月相图像，调用方不可修改缓存表面。
# 输入：stage、filled。
# 输出：缓存的月相 Surface。
@lru_cache(maxsize=8)
def moon_surface(stage, filled=True):
    """Cached 65x73 crescent, half, gibbous or full disk (stages 0..3).

    Returned surfaces are cache-owned and must not be mutated by callers.
    The orthographic terminator matches the approved B2 reference.
    """
    if stage not in range(4):
        raise ValueError("moon stage must be 0..3")
    image = pygame.Surface((65, 73), pygame.SRCALPHA)
    x, y, radius = 32, 37, 15
    edge = GOLD if filled else DIM
    pygame.draw.circle(image, edge, (x, y), 25, 1)
    pygame.draw.circle(image, PURPLE if filled else EMPTY, (x, y), 21)
    pygame.draw.circle(image, DIM, (x, y), 21, 1)
    for dx, height in ((-7, 3), (0, 6), (7, 3)):
        pygame.draw.line(image, edge, (x + dx, y - 29 - height),
                         (x + dx, y - 29))
    terminator = (0.66, 0.0, -0.66, -1.0)[stage]
    for yy in range(-radius, radius + 1):
        half = math.sqrt(max(0, radius * radius - yy * yy))
        for xx in range(math.ceil(-half), math.floor(half) + 1):
            colour = LIGHT if filled and xx >= terminator * half else (
                (30, 20, 37) if filled else (35, 25, 42))
            image.set_at((x + xx, y + yy), colour)
    if filled:
        for dx, dy in ((7, -5), (9, -4), (7, -4), (4, 7), (5, 7), (4, 8)):
            if image.get_at((x + dx, y + dy))[:3] == LIGHT:
                image.set_at((x + dx, y + dy), (204, 167, 111))
    else:
        pygame.draw.circle(image, (73, 53, 79), (x, y), radius, 1)
    return image


# 作用：生成并缓存四格月相轨道，可水平镜像。
# 输入：filled、mirrored、width 宽度。
# 输出：缓存的轨道 Surface。
@lru_cache(maxsize=60)
def _track(filled, mirrored, width=576):
    image = pygame.Surface((width, 100), pygame.SRCALPHA)
    xs, y = tuple(round(x * width / 576) for x in (54, 190, 326, 462)), 48
    for index in range(3):
        a, b = xs[index] + 30, xs[index + 1] - 30
        colour = GOLD if index < filled - 1 else DIM
        for dy in (-2, 3):
            pygame.draw.line(image, colour, (a, y + dy), (b, y + dy))
        for x in (a + 10, b - 10):
            pygame.draw.line(image, DIM, (x, y - 5), (x, y + 7))
    for stage, x in enumerate(xs):
        image.blit(moon_surface(stage, stage < filled), (x - 32, y - 37))
    end = round(527 * width / 576)
    pygame.draw.line(image, DIM, (xs[-1] + 32, y), (end, y))
    pygame.draw.lines(image, GOLD, False, [(end - 8, y - 5), (end - 1, y), (end - 8, y + 5)])
    _diamond(image, round(543 * width / 576), y, 7, GOLD)
    return pygame.transform.flip(image, True, False) if mirrored else image


# 作用：按锚点绘制文字，可按宽度截断。
# 输入：surface 绘制目标、text 文字、position 绘制坐标、size 字号、colour 颜色、anchor 定位锚点、width 宽度。
# 输出：无（返回 None）。
def _text(surface, text, position, size, colour=LIGHT, anchor="topleft", width=None):
    font = get_font(size)
    if width is not None:
        text = truncate_name(font, text, width)
    label = font.render(str(text), True, colour)
    surface.blit(label, label.get_rect(**{anchor: position}))


# 作用：按本地玩家在左的顺序绘制姓名、得分和月相状态。
# 输入：surface 绘制目标、ui 布局缩放工具、scores 得分列表、player_names 玩家姓名、local_seat 本机座位、statuses 座位状态。
# 输出：绘制区域的 Rect。
def draw_lunar_header(surface, ui, *, scores, player_names, local_seat, statuses):
    """Draw local-left/opponent-right HUD; all input sequences are seat-indexed.

    Scores stay numeric and unbounded in the label; only moon fills clamp to
    0..4. Status strings are supplied by the scene's actual game/animation state.
    """
    local = local_seat if local_seat in (0, 1) else 0
    seats = (local, 1 - local)
    bounds = header_rect(*surface.get_size())
    logical_width = round(bounds.width / ui.s)
    center = logical_width // 2
    track_width = (logical_width - 224) // 2
    header = pygame.Surface((logical_width, HEADER_HEIGHT), pygame.SRCALPHA)
    for right, seat in enumerate(seats):
        header.blit(_track(filled_score(scores[seat]), bool(right), track_width),
                    (logical_width - track_width if right else 0, 38))
        name = str(player_names[seat])
        if seat == local:
            name = "\u4f60 \u00b7 " + name
        _text(header, name, (logical_width - 24 if right else 24, 12), 22,
              anchor="topright" if right else "topleft", width=max(1, track_width - 160))
        score_text = f"{scores[seat]} / 4"
        score_size = 24
        while score_size > 8 and get_font(score_size).size(score_text)[0] > 128:
            score_size -= 1
        _text(header, score_text, (logical_width - track_width if right else track_width, 12), score_size,
              anchor="topleft" if right else "topright")
        _text(header, statuses[seat], (logical_width - 24 if right else 24, 119), 13, LILAC,
              anchor="topright" if right else "topleft", width=track_width - 24)
    _text(header, "\u5854\u7f57\u7ade\u901f", (center, 18), 24, anchor="midtop")
    _text(header, "\u5148\u5f97 4 \u5206", (center, 58), 17, anchor="midtop")
    _text(header, "\u547d\u8fd0\u914d\u5bf9 +2", (center, 100), 14,
          (173, 140, 187), anchor="midtop")
    for x in (center - 76, center + 76):
        _diamond(header, x, 70, 3, GOLD)
    pygame.draw.line(header, DIM, (0, 143), (logical_width - 1, 143))
    # Reflow horizontally first, then scale both axes by the same UI factor.
    if header.get_size() != bounds.size:
        header = pygame.transform.smoothscale(header, bounds.size)
    return surface.blit(header, bounds.topleft)
