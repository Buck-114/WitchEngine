"""Deterministic, presentation-only opening for the preselected fate card."""
import pygame

from game import assets, layout, metrics, style
from game.card import Card


# 作用：将指定时间段映射为平滑的零到一插值。
# 输入：elapsed 已过秒数、start、end。
# 输出：零到一之间的浮点插值。
def _ease(elapsed, start, end):
    t = max(0.0, min(1.0, (elapsed - start) / (end - start)))
    return t * t * (3.0 - 2.0 * t)


# 作用：绘制预选命运牌的展开、抽出、翻面与停留动画。
# 输入：surface 绘制目标、ui 布局缩放工具、fate_value 命运牌值、elapsed 已过秒数、duration 总时长、deck 牌组标识。
# 输出：无（返回 None）。
def draw_fate_intro(surface, ui, *, fate_value, elapsed, duration, deck):
    """Autoplay a fan, draw, flip and hold without accessing game state."""
    width, height = surface.get_size()
    elapsed = max(0.0, min(duration, elapsed))
    # Normalize to the existing three-second phase, including its final hold.
    t = elapsed * 3.0 / max(duration, 0.001)
    veil = pygame.Surface((width, height), pygame.SRCALPHA)
    veil.fill((0, 0, 0, 205))
    surface.blit(veil, (0, 0))
    card_w = max(12, min(ui.px(metrics.LAYOUT['race.fate_card_w']),
                         int(width * 0.32),
                         int(height * 0.55 / layout.CARD_ASPECT_RATIO)))
    card_h = int(card_w * layout.CARD_ASPECT_RATIO)
    target = pygame.Rect(0, 0, card_w, card_h)
    target.center = (width // 2,
                     height // 2 + ui.px(metrics.LAYOUT['race.fate_card_dy']))
    opening = _ease(t, 0.0, 0.65)
    travel = _ease(t, 0.75, 1.5)
    fan_alpha = round(255 * (1.0 - _ease(t, 1.05, 1.5)))
    small_w, small_h = round(card_w * 0.64), round(card_h * 0.64)
    origin_y = target.centery + card_h * 0.16
    fan = pygame.Surface((width, height), pygame.SRCALPHA)
    back = Card(0)
    # The central card remains on top throughout, so lifting it never reorders
    # overlapping cards. The fan closes/fades behind its continuous trajectory.
    for index in (-3, -2, -1, 1, 2, 3):
        image = pygame.Surface((small_w, small_h), pygame.SRCALPHA)
        style.draw_card(image, back, image.get_rect(), deck=deck,
                        back=assets.BACK_SIMPLE)
        rotated = pygame.transform.rotate(image, -index * 9 * opening)
        center = (round(target.centerx + index * small_w * 0.48 * opening),
                  round(origin_y + abs(index) * small_h * 0.055 * opening))
        fan.blit(rotated, rotated.get_rect(center=center))
    fan.set_alpha(fan_alpha)
    surface.blit(fan, (0, 0))
    rect = pygame.Rect(0, 0,
                       round(small_w + (card_w - small_w) * travel),
                       round(small_h + (card_h - small_h) * travel))
    rect.center = (target.centerx,
                   round(origin_y + (target.centery - origin_y) * travel))
    card = Card(0)
    card.value = fate_value
    card.flip = _ease(t, 1.5, 2.05)
    style.draw_card(surface, card, rect, deck=deck, back=assets.BACK_SIMPLE)
    metrics.region(surface, rect, 'race.fate_intro.card',
                   ('race.fate_card_w', 'race.fate_card_dy'))
    title = ui.font(metrics.LAYOUT['race.fate.font_34'], bold=True).render(
        '\u672c\u5c40\u547d\u8fd0\u724c', True, style.C_ACCENT)
    surface.blit(title, title.get_rect(center=(width // 2,
        target.top - ui.px(metrics.LAYOUT['race.fate_title_gap']))))
    # Reveal the scoring caption with the face, rather than suggesting a choice.
    note = ui.font(metrics.LAYOUT['race.fate.font_18']).render(
        '\u914d\u5bf9\u6210\u529f\u5f97 2 \u5206', True, style.C_TEXT)
    note.set_alpha(round(255 * _ease(t, 1.8, 2.05)))
    surface.blit(note, note.get_rect(center=(width // 2,
        target.bottom + ui.px(metrics.LAYOUT['race.fate_note_gap']))))
    count = ui.font(metrics.LAYOUT['race.fate.font_16']).render(
        f'{max(0.0, duration - elapsed):.1f} \u79d2\u540e\u5f00\u59cb',
        True, style.C_TEXT_DIM)
    surface.blit(count, count.get_rect(center=(width // 2,
        target.bottom + ui.px(metrics.LAYOUT['race.fate_timer_gap']))))
