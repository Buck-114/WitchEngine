"""卡牌标注：右键一张牌，选几个数字，按 Enter 浮在牌上。

记忆类玩法里经常要记“这张牌是 3 / 7”，但牌背朝上时没地方写。这里给所有
模式共用一个“幽灵数字”标注：

* 在牌桌的任意一张牌上**右键** → 弹出数字面板（简化牌面 1..n，塔罗牌面
  0..n-1，和牌面上印的数字一致）；
* 点数字可以多选（再点一次取消），按 `Enter` 确定、`Esc` / 右键取消；
* 确定的数字以半透明的小字浮在牌上（“幽灵数字”）；
* 牌被收走 / 消除时，标注自动清掉；重开一局也会清空。

绘制和事件都只依赖外部传进来的 ``rects`` / ``removed``，所以经典、魔女、
三牌阵、竞速、命运都能直接用。
"""
import pygame
from game.presentation import display_surface
from game import assets, metrics, style
from game.fonts import get_font

MARK_COLOUR = (228, 218, 255)
MARK_ALPHA = 165
COLS = 6              # 数字面板每行多少个


from modes.cards import from_display, number_range, to_display


# 功能：管理牌位对应的候选数字标注
# 参数：colour 标注颜色
# 返回：CardMarks 实例。
class CardMarks:
    """位置 -> 一组候选数字。"""

    # 功能：初始化空标注表及绘制颜色
    # 参数：colour 标注颜色
    # 返回：无。
    def __init__(self, colour=MARK_COLOUR):
        self.marks = {}
        self.colour = colour

    # 功能：设置单张牌的标注，空集合清除标注
    # 参数：position 牌位；values 候选数字
    # 返回：无。
    def set(self, position, values):
        values = tuple(sorted({int(value) for value in values}))
        if values:
            self.marks[position] = values
        else:
            self.marks.pop(position, None)

    # 功能：查询单张牌的候选数字
    # 参数：position 牌位
    # 返回：排序后的数字元组，未标注时为空元组。
    def get(self, position):
        return self.marks.get(position, ())

    # 功能：清除已收走牌位的标注
    # 参数：removed 已移除牌位集合
    # 返回：无。
    def prune(self, removed):
        for position in list(self.marks):
            if position in removed:
                del self.marks[position]

    # 功能：清空全部标注以便重开
    # 参数：无
    # 返回：无。
    def clear(self):
        self.marks.clear()

    # 功能：绘制仍有牌位矩形的幽灵数字
    # 参数：surface 目标画面；rects 牌位矩形映射；ui 缩放配置
    # 返回：无。
    def draw(self, surface, rects, ui):
        for position, values in self.marks.items():
            rect = rects.get(position)
            if rect is None:
                continue
            self._draw_one(surface, rect, values, ui)

    # 功能：在单张牌下部绘制适配宽度的半透明数字
    # 参数：surface 目标画面；rect 牌矩形；values 数字；ui 缩放配置
    # 返回：无。
    def _draw_one(self, surface, rect, values, ui):
        text = " ".join(str(value) for value in values)
        size = max(12, min(int(rect.width * 0.30), ui.px(30)))
        font = get_font(size, bold=True)
        rendered = font.render(text, True, self.colour)
        limit = max(20, rect.width - 12)
        if rendered.get_width() > limit:
            size = max(9, int(size * limit / rendered.get_width()))
            font = get_font(size, bold=True)
            rendered = font.render(text, True, self.colour)
        rendered.set_alpha(MARK_ALPHA)
        pad = max(3, ui.px(4))
        plate = pygame.Surface((rendered.get_width() + pad * 2,
                                rendered.get_height() + pad * 2),
                               pygame.SRCALPHA)
        pygame.draw.rect(plate, (10, 8, 18, 170), plate.get_rect(),
                         border_radius=max(3, ui.px(5)))
        center = (rect.centerx, rect.bottom - int(rect.height * 0.22))
        surface.blit(plate, plate.get_rect(center=center).topleft)
        surface.blit(rendered, rendered.get_rect(center=center))


# 功能：管理牌面数字的多选标注面板
# 参数：无
# 返回：AnnotationPicker 实例。
class AnnotationPicker:
    """牌面数字（1..n 或 0..n-1）的选择面板。"""

    # 功能：初始化关闭状态和空选择集
    # 参数：无
    # 返回：无。
    def __init__(self):
        self.position = None
        self.low = 1
        self.high = 0
        self.selected = set()

    @property
    # 功能：判断标注面板是否打开
    # 参数：无
    # 返回：是否绑定了牌位的布尔值。
    def active(self):
        return self.position is not None

    @property
    # 功能：计算可选数字数量
    # 参数：无
    # 返回：非负整数。
    def count(self):
        return max(0, self.high - self.low + 1)

    # 功能：打开指定牌位的面板并清空选择
    # 参数：position 牌位；low/high 含端点范围，省略 high 时范围为 1..low
    # 返回：无。
    def open(self, position, low=1, high=None):
        self.position = int(position)
        if high is None:
            high = int(low)
            low = 1
        self.low = int(low)
        self.high = int(high)
        self.selected = set()

    # 功能：关闭面板并清空选择
    # 参数：无
    # 返回：无。
    def close(self):
        self.position = None
        self.selected = set()

    # 功能：切换一个数字的选中状态
    # 参数：value 候选数字
    # 返回：无。
    def toggle(self, value):
        if value in self.selected:
            self.selected.discard(value)
        else:
            self.selected.add(value)

    # ---------- 几何 ----------
    # 功能：计算居中面板、数字格和操作按钮布局
    # 参数：screen 参考屏幕
    # 返回：ui、面板矩形、数字格映射、确定和取消按钮矩形。
    def _metrics(self, screen):
        ui = metrics.for_screen(screen)
        rows = (self.count + COLS - 1) // COLS
        cell_w, cell_h = ui.px(62), ui.px(46)
        gap = ui.px(8)
        grid_w = COLS * cell_w + (COLS - 1) * gap
        grid_h = rows * cell_h + max(0, rows - 1) * gap
        width = grid_w + ui.px(80)
        height = ui.px(108) + grid_h + ui.px(116)
        panel = pygame.Rect(0, 0, width, height)
        panel.center = (ui.W // 2, ui.H // 2)
        cells = {}
        for index in range(self.count):
            value = self.low + index
            row, col = divmod(index, COLS)
            in_row = min(COLS, self.count - row * COLS)
            row_w = in_row * cell_w + max(0, in_row - 1) * gap
            x0 = panel.centerx - row_w // 2
            cells[value] = pygame.Rect(
                x0 + col * (cell_w + gap),
                panel.y + ui.px(108) + row * (cell_h + gap),
                cell_w, cell_h)
        ok = pygame.Rect(0, 0, ui.px(150), ui.px(44))
        ok.center = (panel.centerx - ui.px(90), panel.bottom - ui.px(70))
        cancel = pygame.Rect(0, 0, ui.px(150), ui.px(44))
        cancel.center = (panel.centerx + ui.px(90),
                         panel.bottom - ui.px(70))
        return ui, panel, cells, ok, cancel

    # ---------- 事件 ----------
    # 功能：处理选择、清空、确认或取消事件
    # 参数：event Pygame 事件；screen 参考屏幕
    # 返回：confirm、cancel 或 None。
    def handle_event(self, event, screen):
        if not self.active:
            return None
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return "confirm"
            if event.key == pygame.K_ESCAPE:
                return "cancel"
            if event.key == pygame.K_BACKSPACE:
                self.selected.clear()
                return None
            return None
        if event.type != pygame.MOUSEBUTTONDOWN:
            return None
        if event.button == 3:
            return "cancel"
        if event.button != 1:
            return None
        _ui, _panel, cells, ok, cancel = self._metrics(screen)
        if ok.collidepoint(event.pos):
            return "confirm"
        if cancel.collidepoint(event.pos):
            return "cancel"
        for value, rect in cells.items():
            if rect.collidepoint(event.pos):
                self.toggle(value)
                return None
        return None

    # ---------- 绘制 ----------
    # 功能：绘制遮罩、数字选项和操作按钮
    # 参数：surface 目标画面；screen 参考屏幕
    # 返回：无。
    def draw(self, surface, screen):
        if not self.active:
            return
        ui, panel, cells, ok, cancel = self._metrics(screen)
        veil = pygame.Surface((ui.W, ui.H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 170))
        surface.blit(veil, (0, 0))
        style.draw_panel(surface, panel, radius=ui.px(16))
        title = ui.font(24, bold=True).render(
            f"标注 {self.position} 号牌", True, style.C_ACCENT)
        surface.blit(title, title.get_rect(
            center=(panel.centerx, panel.y + ui.px(30))))
        chosen = " ".join(str(value) for value in sorted(self.selected))
        sub = ui.font(15).render(
            f"点选 {self.low}-{self.high}，Enter 确定，Esc 取消 · "
            f"已选：{chosen or '—'}",
            True, style.C_TEXT_DIM)
        surface.blit(sub, sub.get_rect(
            center=(panel.centerx, panel.y + ui.px(62))))
        for value, rect in cells.items():
            style.draw_button(surface, rect, str(value),
                              primary=value in self.selected,
                              text_size=ui.px(20))
        style.draw_button(surface, ok, "确定", primary=True,
                          text_size=ui.px(20))
        style.draw_button(surface, cancel, "取消", text_size=ui.px(20))
        hint = ui.font(13).render(
            "标注只是给自己看的，不影响牌局", True, style.C_TEXT_DIM)
        surface.blit(hint, hint.get_rect(
            midbottom=(panel.centerx, panel.bottom - ui.px(10))))


# 功能：查找鼠标命中的未移除卡牌
# 参数：rects 牌位矩形映射；pos 鼠标坐标；removed 已移除牌位
# 返回：命中牌位或 None。
def card_at(rects, pos, removed):
    for position, rect in rects.items():
        if position in removed:
            continue
        if rect.collidepoint(pos):
            return position
    return None


# 功能：统一处理右键开面板及标注确认取消
# 参数：marks 标注表；picker 面板；event 事件；rects 牌位矩形；removed 已移除牌位；n 牌值上限；deck 牌组；allow_open 是否允许打开
# 返回：事件是否已被标注流程消费。
def handle_annotation_event(marks, picker, event, rects, removed, n,
                            deck=assets.DECK_SIMPLE, allow_open=True):
    screen = display_surface()
    if screen is None:
        return False
    if picker.active:
        action = picker.handle_event(event, screen)
        if action == "confirm":
            marks.set(picker.position, picker.selected)
            picker.close()
        elif action == "cancel":
            picker.close()
        return True
    if (allow_open and event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 3):
        position = card_at(rects, event.pos, removed)
        if position is not None:
            low, high = number_range(n, deck)
            picker.open(position, low, high)
            return True
    return False
