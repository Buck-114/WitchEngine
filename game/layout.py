"""牌阵布局：按窗口大小和牌数挑一个“面积最大、空位最少”的网格。"""
import pygame
from game import metrics

# 塔罗牌长宽比 (436 / 256)。
CARD_ASPECT_RATIO = 1.703


# 作用：选择面积最大且空位较少的网格并计算每张牌的位置。
# 输入：total，牌数；sw、sh，画面宽高；top、bottom，上下预留；
#       gap，牌间距；aspect_ratio，牌高宽比；margin_ratio，留白比例。
# 输出：牌阵矩形列表；可用空间不足时为空列表。
def compute_layout(total, sw, sh, top=100, bottom=30, gap=10,
                   aspect_ratio=1.0, margin_ratio=0.1):
    margin_x = int(sw * margin_ratio)
    margin_y = int(sh * margin_ratio)
    top_margin = max(top, margin_y)
    bottom_margin = max(bottom, margin_y)

    usable_w = sw - 2 * margin_x
    usable_h = sh - top_margin - bottom_margin
    if usable_w <= 0 or usable_h <= 0:
        return []

    best = None
    best_score = -1e9
    for cols in range(1, max(1, total) + 1):
        rows = (total + cols - 1) // cols
        cw_max = (usable_w - (cols - 1) * gap) / cols
        ch_max = (usable_h - (rows - 1) * gap) / rows
        if cw_max < 10 or ch_max < 10:
            continue
        if cw_max / ch_max > 1.0 / aspect_ratio:
            h = ch_max
            w = h / aspect_ratio
        else:
            w = cw_max
            h = w * aspect_ratio
        if w < 15 or h < 15:
            continue
        waste = cols * rows - total
        score = (w * h) * 100 - waste * 300
        if score > best_score:
            best_score = score
            best = (cols, rows, w, h)

    if best is None:
        return []

    cols, rows, w, h = best
    gw = cols * w + (cols - 1) * gap
    gh = rows * h + (rows - 1) * gap
    x0 = (sw - gw) / 2
    y0 = top_margin + (usable_h - gh) / 2

    rects = []
    for index in range(total):
        row, col = divmod(index, cols)
        x = x0 + col * (w + gap)
        y = y0 + row * (h + gap)
        rects.append(pygame.Rect(int(x), int(y), int(w), int(h)))
    return rects


# 作用：计算牌阵矩形，并在牌数较少时限制最大牌尺寸。
# 输入：total，牌数；width、height，画面尺寸；top，牌阵顶部位置。
# 输出：牌阵 pygame.Rect 列表。
def card_rects(total, width, height, top):
    options = dict(top=top, bottom=metrics.LAYOUT["game.card_bottom"],
                   gap=metrics.LAYOUT["game.card_gap"],
                   aspect_ratio=CARD_ASPECT_RATIO,
                   margin_ratio=metrics.LAYOUT["game.card_margin"])
    rects = compute_layout(total, width, height, **options)
    cap = compute_layout(16, width, height, **options)
    k = metrics.LAYOUT["game.card_scale"]
    if rects and cap and rects[0].w > cap[0].w:
        k *= cap[0].w / rects[0].w
    if rects and k != 1.0:
        cx = sum(rect.centerx for rect in rects) / len(rects)
        cy = sum(rect.centery for rect in rects) / len(rects)
        out = []
        for rect in rects:
            w = max(1, int(rect.w * k))
            h = max(1, int(rect.h * k))
            x = int(cx + (rect.centerx - cx) * k - w / 2)
            y = int(cy + (rect.centery - cy) * k - h / 2)
            out.append(pygame.Rect(x, y, w, h))
        return out
    return rects
