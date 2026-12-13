"""Live layout inspector: pick a component, edit its parameters, save defaults."""
import pygame
from game.presentation import display_surface, display_mouse_pos
from game import metrics, style
from game.fonts import get_font

PANEL_W = 640
ROW_H = 30
PAD = 14
HOLD_DELAY = 0.32
HOLD_MIN = 0.03
SCENES = (("开始", "intro"), ("设置", "setup"), ("经典", "standard"),
          ("魔女", "witch"), ("统计", "stats"), ("联机", "lobby"))


# 功能：管理可点选、拖动及保存参数的布局编辑器。
# 参数：无。
# 返回：LayoutEditor 实例。
class LayoutEditor:
    # 功能：初始化面板、选择、拖动和数值编辑状态。
    # 参数：无。
    # 返回：无。
    def __init__(self):
        self.active = False
        self.page = 0
        self.scroll = 0
        self.msg = ""
        self.msg_timer = 0.0
        self.pos = None
        self.dragging = False
        self.drag_offset = (0, 0)
        self._hold = None
        self.selected = None
        self.picking = False
        self.edit_key = None
        self.edit_text = ""
        self._replace_text = False

    # 功能：切换编辑器显隐并取消临时操作。
    # 参数：无。
    # 返回：无。
    def toggle(self):
        self.active = not self.active
        self._hold = None
        self.dragging = False
        self.picking = False
        self.edit_key = None
        self.msg = ""
        self.msg_timer = 0.0

    # 功能：更新提示计时和加速长按调参。
    # 参数：dt 帧间隔秒数。
    # 返回：无。
    def update(self, dt):
        if not self.active:
            return
        if self.msg_timer > 0:
            self.msg_timer = max(0.0, self.msg_timer - dt)
            if not self.msg_timer:
                self.msg = ""
        if self._hold is not None:
            self._hold[2] += dt
            if self._hold[2] >= self._hold[3]:
                metrics.adjust(self._hold[0], self._hold[1])
                self._hold[2] = 0.0
                self._hold[3] = max(HOLD_MIN, self._hold[3] * 0.82)

    # 功能：按区域标识同步当前选择到最新布局。
    # 参数：无。
    # 返回：无。
    def sync_selection(self):
        if self.selected is not None:
            self.selected = next((region for region in metrics.layout_regions()
                                  if region["id"] == self.selected["id"]), None)

    # 功能：选中坐标处面积最小的布局区域并打开编辑器。
    # 参数：pos 画面坐标。
    # 返回：是否成功选中区域。
    def select_at(self, pos):
        hits = [region for region in reversed(metrics.layout_regions())
                if region["rect"].collidepoint(pos)]
        if not hits:
            return False
        # Prefer the specific control over a surrounding panel.
        self.selected = min(hits, key=lambda item: item["rect"].w * item["rect"].h)
        self.active = True
        self.picking = False
        self.scroll = 0
        self.edit_key = None
        self._hold = None
        return True

    # 功能：获取选中区域或当前参数页的配置键。
    # 参数：无。
    # 返回：参数键序列。
    def _keys(self):
        if self.selected is not None:
            return self.selected["keys"]
        pages = metrics.editor_pages()
        self.page %= len(pages)
        return pages[self.page][1]

    # 功能：按屏幕大小和参数数量计算并限制面板边界。
    # 参数：W/H 画面宽高。
    # 返回：面板矩形。
    def _panel(self, W, H):
        width = min(W, PANEL_W, max(280, W - 20))
        height = min(H, max(220, H - 80), 250 + len(self._keys()) * ROW_H + 60)
        pos = self.pos if self.pos is not None else (W - width - 20, 60)
        # Bounds and drag positions are both in the drawing surface's coordinates.
        x = max(0, min(W - width, int(pos[0])))
        y = max(0, min(H - height, int(pos[1])))
        return pygame.Rect(x, y, width, height)

    # 功能：计算场景切换按钮布局。
    # 参数：panel 面板矩形。
    # 返回：按钮矩形、标签、场景标识元组列表。
    def _scene_rects(self, panel):
        width = (panel.w - PAD * 2 - (len(SCENES) - 1) * 6) // len(SCENES)
        return [(pygame.Rect(panel.x + PAD + index * (width + 6),
                             panel.y + 40, width, 26), label, scene)
                for index, (label, scene) in enumerate(SCENES)]

    # 功能：计算上一页和下一页按钮区域。
    # 参数：panel 面板矩形。
    # 返回：左右翻页按钮矩形元组。
    def _page_rects(self, panel):
        return (pygame.Rect(panel.x + PAD, panel.y + 74, 28, 22),
                pygame.Rect(panel.right - PAD - 28, panel.y + 74, 28, 22))

    # 功能：计算点选模式按钮区域。
    # 参数：panel 面板矩形。
    # 返回：按钮矩形。
    def _pick_rect(self, panel):
        return pygame.Rect(panel.right - PAD - 72, panel.y + 6, 72, 26)

    # 功能：计算考虑滚动偏移的参数行纵坐标。
    # 参数：panel 面板矩形；index 行索引。
    # 返回：行顶部纵坐标。
    def _row_y(self, panel, index):
        return panel.y + 104 + index * ROW_H - self.scroll

    # 功能：计算参数行减值与增值按钮区域。
    # 参数：panel 面板矩形；index 行索引。
    # 返回：行纵坐标、减值矩形、增值矩形。
    def _row_buttons(self, panel, index):
        y = self._row_y(panel, index)
        return (y, pygame.Rect(panel.right - 96, y, 26, 22),
                pygame.Rect(panel.right - 34, y, 26, 22))

    # 功能：计算参数值编辑区域。
    # 参数：panel 面板矩形；index 行索引。
    # 返回：数值框矩形。
    def _value_rect(self, panel, index):
        return pygame.Rect(panel.right - 218, self._row_y(panel, index), 112, 22)

    # 功能：计算恢复默认与保存按钮区域。
    # 参数：panel 面板矩形。
    # 返回：恢复按钮和保存按钮矩形元组。
    def _bottom_rects(self, panel):
        width = (panel.w - PAD * 3) // 2
        return (pygame.Rect(panel.x + PAD, panel.bottom - 46, width, 32),
                pygame.Rect(panel.x + PAD * 2 + width, panel.bottom - 46, width, 32))

    # 功能：计算参数列表的裁剪区域。
    # 参数：panel 面板矩形。
    # 返回：列表矩形。
    def _list_rect(self, panel):
        return pygame.Rect(panel.x, panel.y + 100, panel.w, max(0, panel.h - 152))

    # 功能：循环切换参数页并清理选择和编辑状态。
    # 参数：delta 页码增量。
    # 返回：无。
    def _change_page(self, delta):
        self.selected = None
        self.edit_key = None
        self._hold = None
        self.page = (self.page + delta) % len(metrics.editor_pages())
        self.scroll = 0

    # 功能：将当前区域或页面参数恢复为默认值。
    # 参数：无。
    # 返回：无。
    def _reset(self):
        for key in self._keys():
            metrics.LAYOUT[key] = metrics.DEFAULTS[key]
        self.edit_key = None
        self.msg, self.msg_timer = "已恢复默认值", 2.0

    # 功能：保存布局默认值并显示结果。
    # 参数：无。
    # 返回：无。
    def _save(self):
        _ok, self.msg = metrics.save_layout()
        self.msg_timer = 3.0

    # 功能：校验并提交正在编辑的参数值。
    # 参数：无。
    # 返回：成功或无需提交时为 True，数值无效时为 False。
    def _commit(self):
        if self.edit_key is None:
            return True
        try:
            metrics.set_value(self.edit_key, self.edit_text)
        except (ValueError, OverflowError):
            self.msg, self.msg_timer = "请输入有效数值", 2.0
            return False
        self.edit_key = None
        return True

    # 功能：处理数值编辑、全选替换、提交与取消。
    # 参数：event 键盘事件。
    # 返回：无。
    def _edit_event(self, event):
        if event.key == pygame.K_ESCAPE:
            self.edit_key = None
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self._commit()
        elif event.key == pygame.K_a and getattr(event, "mod", 0) & pygame.KMOD_CTRL:
            self._replace_text = True
        elif event.key in (pygame.K_BACKSPACE, pygame.K_DELETE):
            self.edit_text = "" if self._replace_text else self.edit_text[:-1]
            self._replace_text = False
        else:
            text = getattr(event, "unicode", "")
            if text and all(char in "0123456789.-+" for char in text):
                self.edit_text = ("" if self._replace_text else self.edit_text) + text
                self.edit_text = self.edit_text[:24]
                self._replace_text = False

    # 功能：处理面板拖动、点选、调参、翻页和场景切换。
    # 参数：event Pygame 事件；screen 参考屏幕。
    # 返回：场景切换指令 goto:场景标识，其他情况为 None。
    def handle_event(self, event, screen):
        if not self.active:
            return None
        if event.type == pygame.KEYDOWN:
            if self.edit_key is not None:
                self._edit_event(event)
            elif event.key in (pygame.K_F2, pygame.K_ESCAPE):
                if self.picking:
                    self.picking = False
                else:
                    self.toggle()
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._save()
            elif event.key == pygame.K_PAGEUP:
                self._change_page(-1)
            elif event.key == pygame.K_PAGEDOWN:
                self._change_page(1)
            elif event.key == pygame.K_r:
                self._reset()
            elif event.key == pygame.K_DOWN:
                self._scroll(ROW_H, screen)
            elif event.key == pygame.K_UP:
                self._scroll(-ROW_H, screen)
            return None
        if event.type == pygame.MOUSEWHEEL:
            self._scroll(-event.y * ROW_H, screen)
            return None
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = False
            self._hold = None
            return None
        if event.type == pygame.MOUSEMOTION and self.dragging:
            self.pos = (event.pos[0] - self.drag_offset[0], event.pos[1] - self.drag_offset[1])
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        if not self._commit():
            return None
        panel = self._panel(*screen.get_size())
        pos = event.pos
        if self.picking:
            self.select_at(pos)
            return None
        if not panel.collidepoint(pos):
            return None
        if self._pick_rect(panel).collidepoint(pos):
            self.picking = True
            self._hold = None
            return None
        if pygame.Rect(panel.x, panel.y, panel.w, 32).collidepoint(pos):
            self.dragging = True
            self.drag_offset = (pos[0] - panel.x, pos[1] - panel.y)
            return None
        for rect, _label, scene in self._scene_rects(panel):
            if rect.collidepoint(pos):
                self.selected = None
                self.scroll = 0
                return f"goto:{scene}"
        for delta, rect in zip((-1, 1), self._page_rects(panel)):
            if rect.collidepoint(pos):
                self._change_page(delta)
                return None
        if self._list_rect(panel).collidepoint(pos):
            for index, key in enumerate(self._keys()):
                _y, minus, plus = self._row_buttons(panel, index)
                if self._value_rect(panel, index).collidepoint(pos):
                    self.edit_key = key
                    self.edit_text = str(metrics.LAYOUT[key])
                    self._replace_text = True
                    return None
                for sign, rect in ((-1, minus), (1, plus)):
                    if rect.collidepoint(pos):
                        delta = sign * metrics.param_step(key)
                        metrics.adjust(key, delta)
                        self._hold = [key, delta, 0.0, HOLD_DELAY]
                        return None
            return None
        reset, save = self._bottom_rects(panel)
        if reset.collidepoint(pos):
            self._reset()
        elif save.collidepoint(pos):
            self._save()
        return None

    # 功能：将列表滚动位置限制在有效范围。
    # 参数：delta 滚动像素增量；screen 可选参考屏幕，默认当前画面。
    # 返回：无。
    def _scroll(self, delta, screen=None):
        screen = screen if screen is not None else display_surface()
        panel = self._panel(*screen.get_size())
        visible = max(1, self._list_rect(panel).h // ROW_H)
        maximum = max(0, len(self._keys()) - visible) * ROW_H
        self.scroll = max(0, min(maximum, self.scroll + delta))

    # 功能：绘制选区高亮、参数面板或点选提示边框。
    # 参数：screen 目标画面。
    # 返回：无。
    def draw(self, screen):
        if not self.active:
            return
        self.sync_selection()
        if self.selected is not None:
            pygame.draw.rect(screen, (80, 230, 190), self.selected["rect"], 2)
        mouse = display_mouse_pos()
        if self.picking:
            for region in metrics.layout_regions():
                if region["rect"].collidepoint(mouse):
                    pygame.draw.rect(screen, (255, 210, 80), region["rect"], 1)
            return
        panel = self._panel(*screen.get_size())
        background = pygame.Surface(panel.size, pygame.SRCALPHA)
        background.fill((14, 8, 18, 242))
        screen.blit(background, panel.topleft)
        pygame.draw.rect(screen, (200, 112, 44), panel, 2, border_radius=8)
        screen.blit(get_font(20, bold=True).render("界面调试", True, style.C_ACCENT),
                    (panel.x + PAD, panel.y + 8))
        self._small_button(screen, self._pick_rect(panel), "点选", mouse)
        for rect, label, _scene in self._scene_rects(panel):
            self._small_button(screen, rect, label, mouse)
        title = self.selected["label"] if self.selected else metrics.editor_pages()[self.page][0]
        left, right = self._page_rects(panel)
        self._small_button(screen, left, "<", mouse)
        self._small_button(screen, right, ">", mouse)
        self._text(screen, title, pygame.Rect(left.right + 10, left.y, panel.w - 120, 24), 15)
        old_clip = screen.get_clip()
        clip = self._list_rect(panel)
        screen.set_clip(clip)
        for index, key in enumerate(self._keys()):
            y, minus, plus = self._row_buttons(panel, index)
            if y + ROW_H < clip.y or y > clip.bottom:
                continue
            if index % 2 == 0:
                pygame.draw.rect(screen, (24, 14, 28),
                                 (panel.x + 8, y, panel.w - 16, ROW_H))
            label_rect = pygame.Rect(panel.x + PAD, y, panel.w - 244, 24)
            self._text(screen, metrics.PARAM_LABELS.get(key, key), label_rect, 15)
            value_rect = self._value_rect(panel, index)
            editing = self.edit_key == key
            pygame.draw.rect(screen, (60, 50, 65) if editing else (32, 23, 38), value_rect)
            if editing:
                pygame.draw.rect(screen, (80, 230, 190), value_rect, 1)
            value = self.edit_text if editing else str(metrics.LAYOUT[key])
            self._text(screen, value, value_rect.inflate(-6, 0), 15, right=True)
            self._small_button(screen, minus, "-", mouse)
            self._small_button(screen, plus, "+", mouse)
        screen.set_clip(old_clip)
        reset, save = self._bottom_rects(panel)
        self._small_button(screen, reset, "恢复选中" if self.selected else "恢复本页", mouse)
        self._small_button(screen, save, "保存为默认", mouse)
        if self.msg:
            self._text(screen, self.msg, pygame.Rect(panel.x + PAD, panel.bottom - 14,
                                                     panel.w - PAD * 2, 14), 12)

    # 功能：在指定区域裁剪并对齐绘制文字。
    # 参数：screen 目标画面；text 文本；rect 区域；size 字号；right 是否右对齐。
    # 返回：无。
    def _text(self, screen, text, rect, size, right=False):
        rendered = get_font(size).render(str(text), True, style.C_TEXT)
        old_clip = screen.get_clip()
        screen.set_clip(old_clip.clip(rect))
        pos = rendered.get_rect(midright=rect.midright) if right else rendered.get_rect(midleft=rect.midleft)
        screen.blit(rendered, pos)
        screen.set_clip(old_clip)

    # 功能：绘制随鼠标悬停变色的小按钮。
    # 参数：screen 目标画面；rect 按钮区域；text 标签；mouse 鼠标坐标。
    # 返回：无。
    def _small_button(self, screen, rect, text, mouse):
        colour = (62, 34, 58) if rect.collidepoint(mouse) else (46, 26, 50)
        pygame.draw.rect(screen, colour, rect, border_radius=5)
        pygame.draw.rect(screen, (168, 106, 50), rect, 1, border_radius=5)
        rendered = get_font(15, bold=True).render(text, True, style.C_TEXT)
        screen.blit(rendered, rendered.get_rect(center=rect.center))
