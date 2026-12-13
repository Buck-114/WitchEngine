"""Production pygame renderer for fate-battle broadcast events."""
import pygame

from game import assets, metrics

GOLD = (240, 193, 109)
MUTED = (124, 96, 57)
WHITE = (249, 239, 218)
DIM = (194, 182, 166)
GREEN = (126, 219, 181)
RED = (255, 145, 135)
BG = (20, 17, 26)


# 作用：计算有效矩形的最小联合边界。
# 输入：rects 矩形集合。
# 输出：联合 Rect；无有效矩形时为 None。
def _rect_union(rects):
    values = list(rects.values()) if isinstance(rects, dict) else list(rects or ())
    values = [pygame.Rect(rect) for rect in values if rect is not None]
    return values[0].unionall(values[1:]) if values else None


# 作用：递减字号以适配文字宽度，无法适配时使用兜底字号。
# 输入：ui 布局缩放工具、text 文字、size、max_width 最大文字宽度、bold 粗体标记。
# 输出：适配后的字体对象。
def _fit_font(ui, text, size, max_width, bold=True):
    font_size = max(8, ui.px(size))
    while font_size > 8:
        font = ui.font(round(size * font_size / max(1, ui.px(size))), bold=bold)
        if font.size(str(text))[0] <= max_width:
            return font
        font_size -= 1
    return ui.font(10, bold=bold)


# 作用：按指定位置和样式绘制文字。
# 输入：surface 绘制目标、ui 布局缩放工具、text 文字、size、center 中心坐标、color 颜色、max_width 最大文字宽度。
# 输出：无（返回 None）。
def _text(surface, ui, text, size, center, color=WHITE, max_width=None):
    text = str(text)
    max_width = max_width if max_width is not None else surface.get_width()
    font = _fit_font(ui, text, size, max_width)
    if font.size(text)[0] > max_width:
        ellipsis = "…"
        while text and font.size(text + ellipsis)[0] > max_width:
            text = text[:-1]
        text = text + ellipsis if text else ""
    image = font.render(text, True, color)
    surface.blit(image, image.get_rect(center=center))


# 作用：按缩放尺寸生成面板并限制在画布内。
# 输入：surface 绘制目标、anchor 定位锚点、width 宽度、height 高度、ui 布局缩放工具。
# 输出：限制在画布内的 pygame.Rect。
def _panel_rect(surface, anchor, width, height, ui):
    w, h = min(ui.px(width), surface.get_width()), min(ui.px(height), surface.get_height())
    rect = pygame.Rect(0, 0, w, h)
    rect.center = anchor
    rect.clamp_ip(surface.get_rect())
    return rect


# 作用：绘制半透明面板和边框。
# 输入：surface 绘制目标、rect 绘制区域、ui 布局缩放工具、ornate。
# 输出：无（返回 None）。
def _panel(surface, rect, ui, ornate=False):
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    layer.fill((*BG, 246))
    surface.blit(layer, rect)
    pygame.draw.rect(surface, MUTED, rect, 1)
    inner = rect.inflate(-max(2, ui.px(10)), -max(2, ui.px(10)))
    if inner.width > 0 and inner.height > 0:
        pygame.draw.rect(surface, GOLD, inner, 1 if not ornate else max(1, ui.px(2)))
    if ornate:
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            x = rect.left if sx == 1 else rect.right - 1
            y = rect.top if sy == 1 else rect.bottom - 1
            arm, short = ui.px(28), ui.px(8)
            points = [(x, y + sy * arm), (x, y + sy * short),
                      (x + sx * short, y + sy * short),
                      (x + sx * short, y), (x + sx * arm, y)]
            pygame.draw.lines(surface, GOLD, False, points, max(1, ui.px(2)))


# 作用：绘制回合开始或结束的徽章。
# 输入：surface 绘制目标、rect 绘制区域、end、ui 布局缩放工具。
# 输出：无（返回 None）。
def _round_badge(surface, rect, end, ui):
    x, y = rect.centerx, rect.top - ui.px(2)
    rx, ry = ui.px(46), ui.px(34)
    pts = [(x-rx+ui.px(12), y-ry), (x+rx-ui.px(12), y-ry),
           (x+rx, y-ry+ui.px(12)), (x+rx, y+ry-ui.px(12)),
           (x+rx-ui.px(12), y+ry), (x-rx+ui.px(12), y+ry),
           (x-rx, y+ry-ui.px(12)), (x-rx, y-ry+ui.px(12))]
    pygame.draw.polygon(surface, BG, pts)
    pygame.draw.polygon(surface, GOLD, pts, max(1, ui.px(2)))
    icon_color = (207, 198, 174) if end else GOLD
    icon = pygame.Surface((25, 25), pygame.SRCALPHA)
    if end:
        pygame.draw.circle(icon, icon_color, (12, 12), 9)
        pygame.draw.circle(icon, BG, (16, 8), 8)
    else:
        pygame.draw.circle(icon, icon_color, (12, 12), 5)
        for a, b in (((12,1),(12,4)),((12,20),(12,23)),((1,12),(4,12)),
                     ((20,12),(23,12)),((4,4),(6,6)),((18,18),(20,20)),
                     ((4,20),(6,18)),((18,6),(20,4))):
            pygame.draw.line(icon, icon_color, a, b, 2)
    size = ui.px(50)
    surface.blit(pygame.transform.scale(icon, (size, size)),
                 (x - size // 2, y - size // 2))


# 作用：绘制指定牌值与正逆位的卡牌。
# 输入：surface 绘制目标、value 数值、upright 正位状态或数量、rect 绘制区域。
# 输出：无（返回 None）。
def _card(surface, value, upright, rect):
    art = assets.get_front_surface(assets.DECK_TAROT, value, rect.size)
    if art is not None:
        if not upright:
            art = pygame.transform.rotate(art, 180)
        surface.blit(art, rect)
    else:
        pygame.draw.rect(surface, MUTED, rect, 1)
        _text(surface, metrics.Ui(*surface.get_size()), value, 24, rect.center)


# 作用：绘制正位效果或命运裁判的详细播报。
# 输入：surface 绘制目标、rect 绘制区域、event 待处理事件、ui 布局缩放工具。
# 输出：无（返回 None）。
def _draw_c_event(surface, rect, event, ui):
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    layer.fill((*BG, 246))
    surface.blit(layer, rect)
    for y, sy in ((rect.top, 1), (rect.bottom - 1, -1)):
        pygame.draw.line(surface, MUTED, (rect.left + ui.px(25), y),
                         (rect.right - ui.px(25), y), max(1, ui.px(1)))
        for x, sx in ((rect.left, 1), (rect.right - 1, -1)):
            pygame.draw.lines(surface, GOLD, False,
                [(x, y + sy*ui.px(32)), (x, y + sy*ui.px(8)),
                 (x + sx*ui.px(8), y + sy*ui.px(8)),
                 (x + sx*ui.px(8), y), (x + sx*ui.px(34), y)], max(1, ui.px(2)))
    left = rect.left + ui.px(34)
    right_edge = rect.right - ui.px(34)
    divider = min(rect.left + ui.px(422), rect.right - ui.px(320))
    pygame.draw.line(surface, MUTED, (divider, rect.top + ui.px(42)),
                     (divider, rect.bottom - ui.px(42)), max(1, ui.px(1)))
    center_x = (left + divider) // 2
    slots = event.get("slots") or []
    if event.get("kind") == "upright" and event.get("value") is not None:
        slots = [{"value": event["value"], "upright": True}]
    cards = [item for item in slots if isinstance(item, dict) and item.get("value") is not None]
    if len(cards) >= 3:
        card_w, card_h = ui.px(110), ui.px(187)
        gap = ui.px(16)
        total = 3 * card_w + 2 * gap
        x0 = center_x - total // 2
        labels = ("过去", "现在", "未来")
        for i, slot in enumerate(cards[:3]):
            x = x0 + i * (card_w + gap)
            _text(surface, ui, labels[i], 17, (x + card_w//2, rect.top + ui.px(70)), DIM, card_w)
            card_rect = pygame.Rect(x, rect.top + ui.px(94), card_w, card_h)
            _card(surface, slot["value"], bool(slot.get("upright")), card_rect)
            _text(surface, ui, "正位" if slot.get("upright") else "逆位", 16,
                  (x + card_w//2, card_rect.bottom + ui.px(22)),
                  GREEN if slot.get("upright") else RED, card_w)
        _text(surface, ui, "三牌阵已集齐", 18,
              (center_x, rect.bottom - ui.px(42)), GOLD, divider-left-ui.px(20))
    elif cards:
        card_w, card_h = ui.px(150), ui.px(255)
        card_rect = pygame.Rect(0, 0, card_w, card_h)
        card_rect.center = (center_x, rect.centery)
        _card(surface, cards[0]["value"], bool(cards[0].get("upright")), card_rect)
        slot_label = ("过去", "现在", "未来")[max(0, min(2, int(event.get("slot", 0))))]
        _text(surface, ui, slot_label, 17,
              (center_x, card_rect.top - ui.px(24)), DIM, card_w + ui.px(20))
        _text(surface, ui, "正位" if cards[0].get("upright") else "逆位", 17,
              (center_x, card_rect.bottom + ui.px(22)),
              GREEN if cards[0].get("upright") else RED, card_w + ui.px(20))
    else:
        _text(surface, ui, "命运裁判", 28, (center_x, rect.centery), GOLD,
              divider-left-ui.px(20))

    x = divider + ui.px(32)
    width = right_edge - x
    upright_event = event.get("kind") == "upright"
    slot = max(0, min(2, int(event.get("slot", 0))))
    slot_labels = ("过去", "现在", "未来")
    title = "正位效果宣告" if upright_event else "命运裁判宣告"
    _text(surface, ui, title, 19, (x + width//2, rect.top + ui.px(42)), GOLD, width)
    name = str(event.get("name", ""))
    heading = f"{slot_labels[slot]} · 正位" if upright_event else "命运裁判"
    _text(surface, ui, heading, 30,
          (x + width//2, rect.top + ui.px(94)), GREEN if upright_event else GOLD, width)
    _text(surface, ui, f"宣告者 · {name}", 20,
          (x + width//2, rect.top + ui.px(126)), WHITE, width)
    y = rect.top + ui.px(166)
    line_gap = ui.px(36)
    if upright_event:
        if slot == 0:
            delta = int(event.get("hp_after", 0)) - int(event.get("hp_before", 0))
            _text(surface, ui, f"生命 {'+' if delta >= 0 else ''}{delta}", 32,
                  (x + width//2, y), GREEN if delta >= 0 else RED, width)
            y += line_gap
            _text(surface, ui, f"HP {event.get('hp_before', '?')} → {event.get('hp_after', '?')}",
                  18, (x + width//2, y), WHITE, width)
        elif slot == 1:
            _text(surface, ui, f"下次伤害 +{int(event.get('bonus', 0))}", 30,
                  (x + width//2, y), GOLD, width)
        else:
            _text(surface, ui, "免费窥视 +1", 30, (x + width//2, y), GOLD, width)
        y += line_gap
        _text(surface, ui, "正位放置 · 立即追加一次行动", 19,
              (x + width//2, y), DIM, width)
        trait = str(event.get("trait", "")).strip()
        if trait:
            y += line_gap
            _text(surface, ui, trait, 16, (x + width//2, y), DIM, width)
    else:
        _text(surface, ui, f"对目标造成 {event.get('damage', 0)} 点伤害", 30,
              (x + width//2, y), RED, width)
        y += ui.px(42)
        formula = (f"基础 2 + 正位 {event.get('upright', 0)} + 组合 "
                   f"{event.get('combo_bonus', 0)} + 加成 {event.get('bonus', 0)}")
        _text(surface, ui, formula, 16, (x + width//2, y), DIM, width)
        if event.get("combo"):
            y += ui.px(31)
            _text(surface, ui, event.get("combo"), 16, (x + width//2, y), GOLD, width)
        targets = event.get("targets") or []
        names = "    ".join(f"{t.get('name', '')} −{t.get('damage', 0)}" for t in targets if isinstance(t, dict))
        if names:
            y += ui.px(37)
            _text(surface, ui, names, 16, (x + width//2, y), WHITE, width)


# 作用：根据事件类型在牌桌附近绘制播报。
# 输入：surface 绘制目标、rects 矩形集合、event 待处理事件。
# 输出：无（返回 None）。
def draw_broadcast(surface, rects, event):
    """Draw a fate-battle event over the cards it concerns.

    Event kinds: round_start/end (``round``), turn (``name``), upright and
    judgment with the factual fields emitted by the game presentation layer.
    """
    if not isinstance(event, dict):
        return
    bounds = _rect_union(rects)
    anchor = bounds.center if bounds else surface.get_rect().center
    ui = metrics.Ui(*surface.get_size())
    kind = event.get("kind")
    if kind in ("round_start", "round_end"):
        rect = _panel_rect(surface, anchor, 720, 204, ui)
        _panel(surface, rect, ui, ornate=True)
        _round_badge(surface, rect, kind == "round_end", ui)
        _text(surface, ui, "轮次交替", 17, (rect.centerx, rect.top + ui.px(49)), DIM,
              rect.width - ui.px(80))
        title = f"第 {event.get('round', 1)} 轮" + ("结束" if kind == "round_end" else "开始")
        _text(surface, ui, title, 42, (rect.centerx, rect.centery + ui.px(3)),
              WHITE if kind == "round_end" else GOLD, rect.width-ui.px(64))
        _text(surface, ui, "本轮行动已结算" if kind == "round_end" else "行动顺序已更新",
              18, (rect.centerx, rect.bottom - ui.px(38)), DIM, rect.width-ui.px(64))
    elif kind in ("turn", "turn_end"):
        rect = _panel_rect(surface, anchor, 720, 96, ui)
        _panel(surface, rect, ui)
        for y, sy in ((rect.top, 1), (rect.bottom-1, -1)):
            pygame.draw.line(surface, MUTED, (rect.left+ui.px(25), y),
                             (rect.right-ui.px(25), y), max(1, ui.px(1)))
            for x, sx in ((rect.left, 1), (rect.right-1, -1)):
                pygame.draw.lines(surface, GOLD, False,
                    [(x,y+sy*ui.px(22)),(x,y+sy*ui.px(6)),
                     (x+sx*ui.px(10),y+sy*ui.px(6)),(x+sx*ui.px(10),y),
                     (x+sx*ui.px(54),y)], max(1, ui.px(2)))
        label = "回合结束" if kind == "turn_end" else "开始行动"
        _text(surface, ui, f"{event.get('name', '')} {label}", 40,
              rect.center, WHITE, rect.width-ui.px(80))
    elif kind in ("upright", "judgment"):
        rect = _panel_rect(surface, anchor, 1080, 400, ui)
        _draw_c_event(surface, rect, event, ui)
