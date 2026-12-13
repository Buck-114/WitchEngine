"""设置页：窗口大小 / 全屏。

设置项只有两个：

- 窗口大小：在几个 16:10 档位之间切；
- 全屏：开 / 关（和 Alt+Enter 等价）。

窗口大小在窗口模式下立即生效；全屏时先记住，退出全屏后使用。
"""
import pygame

from game import metrics, style
from game.presentation import display_surface, display_mouse_pos

L = metrics.LAYOUT

WINDOW_SIZES = ((1024, 640), (1280, 800), (1440, 900),
                (1600, 1000), (1920, 1200))


# 功能：管理窗口尺寸、全屏切换及失败提示。
# 参数：window_size 当前尺寸；fullscreen 全屏状态；on_size、on_fullscreen 调整回调。
# 返回：窗口设置场景实例。
class SettingsScene:
    """设置页：两行选项 + 返回。"""

    # 功能：初始化窗口设置及提示状态，未知尺寸回退到默认档位。
    # 参数：window_size 当前尺寸；fullscreen 全屏状态；on_size、on_fullscreen 回调，返回 False 表示失败。
    # 返回：无。
    def __init__(self, window_size=(1440, 900), fullscreen=False,
                 on_size=None, on_fullscreen=None):
        size = tuple(window_size)
        if size not in WINDOW_SIZES:
            size = WINDOW_SIZES[2]
        self.window_size = size
        self.fullscreen = bool(fullscreen)
        self.on_size = on_size
        self.on_fullscreen = on_fullscreen
        self.notice = ""
        self.notice_timer = 0.0
        self.row = 0

    # ---------- 布局 ----------
    # 功能：生成窗口尺寸和全屏状态两行显示数据。
    # 参数：ui 当前尺寸换算工具。
    # 返回：含选项键、标签、显示值和纵坐标的字典列表。
    def _rows(self, ui):
        y0 = ui.px(L["settings.row_start"])
        step = ui.px(L["settings.row_step"])
        return [
            {"key": "size", "label": "窗口大小",
             "value": f"{self.window_size[0]} × {self.window_size[1]}",
             "y": y0},
            {"key": "fullscreen", "label": "全屏",
             "value": "开" if self.fullscreen else "关",
             "y": y0 + step},
        ]

    # 功能：计算选项行增减箭头的中心坐标。
    # 参数：cx 画面水平中心；row 含 y 的行字典；side minus 或 plus；ui 尺寸工具。
    # 返回：(横坐标, 纵坐标) 像素元组。
    def _arrow_center(self, cx, row, side, ui):
        offset = (L["settings.minus_dx"] if side == "minus"
                  else L["settings.plus_dx"])
        return (cx + ui.px(offset), row["y"])

    # 功能：计算不小于箭头显示尺寸的点击区域。
    # 参数：cx 画面水平中心；row 选项行；side minus 或 plus；ui 尺寸工具。
    # 返回：箭头命中区域的 pygame.Rect。
    def _arrow_hit(self, cx, row, side, ui):
        size = ui.px(max(L["settings.tri_hit"], L["settings.arrow_size"]))
        rect = pygame.Rect(0, 0, size, size)
        rect.center = self._arrow_center(cx, row, side, ui)
        return rect

    # 功能：计算设置页底部返回按钮区域。
    # 参数：screen 目标画面。
    # 返回：返回按钮的 pygame.Rect。
    def _back_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["settings.back_w"]),
                           ui.px(L["settings.back_h"]))
        rect.center = (ui.W // 2, ui.px(L["settings.btn_y"]))
        return rect

    # ---------- 调整 ----------
    # 功能：设置提示文字并重置两秒显示计时。
    # 参数：text 提示文字。
    # 返回：无。
    def _say(self, text):
        self.notice = text
        self.notice_timer = 2.0

    # 功能：调整窗口尺寸或切换全屏，调用回调并提示失败。
    # 参数：key size 或 fullscreen；delta 尺寸档位增量，全屏切换时忽略。
    # 返回：无。
    def _adjust(self, key, delta):
        if key == "size":
            index = WINDOW_SIZES.index(self.window_size) + delta
            index = max(0, min(len(WINDOW_SIZES) - 1, index))
            if WINDOW_SIZES[index] == self.window_size:
                return
            self.window_size = WINDOW_SIZES[index]
            if self.on_size is not None:
                if self.on_size(*self.window_size) is False:
                    self._say("窗口切换失败")
        elif key == "fullscreen":
            value = not self.fullscreen
            if self.on_fullscreen is not None:
                if self.on_fullscreen(value) is False:
                    self._say("全屏切换失败")
                    return
            self.fullscreen = value

    # ---------- 事件 ----------
    # 功能：处理选项导航、设置调整和返回操作。
    # 参数：event pygame 键盘或鼠标事件。
    # 返回：返回操作为 back；其他情况为 None。
    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "back"
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_w):
                self.row = max(0, self.row - 1)
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.row = min(1, self.row + 1)
            elif event.key in (pygame.K_LEFT, pygame.K_a):
                self._adjust(self._rows(metrics.for_screen(
                    display_surface()))[self.row]["key"], -1)
            elif event.key in (pygame.K_RIGHT, pygame.K_d):
                self._adjust(self._rows(metrics.for_screen(
                    display_surface()))[self.row]["key"], 1)
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        screen = display_surface()
        if screen is None:
            return None
        ui = metrics.for_screen(screen)
        cx = ui.W // 2
        for row in self._rows(ui):
            for side, delta in (("minus", -1), ("plus", 1)):
                if self._arrow_hit(cx, row, side, ui).collidepoint(event.pos):
                    self._adjust(row["key"], delta)
                    return None
        if self._back_rect(screen).collidepoint(event.pos):
            return "back"
        return None

    # 功能：推进提示倒计时并清除过期提示。
    # 参数：dt 本帧经过的秒数。
    # 返回：无。
    def update(self, dt):
        if self.notice_timer > 0:
            self.notice_timer = max(0.0, self.notice_timer - dt)
            if self.notice_timer <= 0:
                self.notice = ""

    # ---------- 绘制 ----------
    # 功能：绘制窗口设置、调整箭头、提示和返回按钮。
    # 参数：screen 目标画面。
    # 返回：无。
    def draw(self, screen):
        ui = metrics.for_screen(screen)
        style.draw_intro_bg(screen, ui.W, ui.H)
        cx = ui.W // 2
        panel = pygame.Rect(0, 0, ui.px(L["settings.panel_w"]),
                            ui.px(L["settings.panel_h"]))
        panel.center = (cx, ui.px(L["settings.panel_y"]))
        metrics.region(screen, panel, 'game.scene_settings.SettingsScene.draw.140', ('settings.panel_h', 'settings.panel_w', 'settings.panel_y'))
        style.draw_panel(screen, panel, radius=ui.px(18))
        title = ui.font(metrics.LAYOUT['system_settings.draw.font_52'], bold=True).render("设置", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(cx, ui.px(L["settings.title_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_settings.SettingsScene.draw.142', ('settings.title_y', 'system_settings.draw.font_52'))

        label_font = ui.font(metrics.LAYOUT['system_settings.draw.font_26'], bold=True)
        label_left = cx + ui.px(L["settings.label_dx"])
        value_x = cx + ui.px(L["settings.value_dx"])
        mouse = display_mouse_pos()
        for index, row in enumerate(self._rows(ui)):
            label = label_font.render(row["label"], True, style.C_TEXT)
            _layout_rect = screen.blit(label, label.get_rect(
                midleft=(label_left, row["y"])))
            metrics.region(screen, _layout_rect, 'game.scene_settings.SettingsScene.draw.151' + ':' + str(index), ('settings.label_dx', 'settings.row_start', 'settings.row_step', 'system_settings.draw.font_26'))
            colour = style.C_ACCENT if index == self.row else style.C_TEXT
            value = label_font.render(row["value"], True, colour)
            _layout_rect = screen.blit(value, value.get_rect(center=(value_x, row["y"])))
            metrics.region(screen, _layout_rect, 'game.scene_settings.SettingsScene.draw.155' + ':' + str(index), ('settings.row_start', 'settings.row_step', 'settings.value_dx', 'system_settings.draw.font_26'))
            for side in ("minus", "plus"):
                hit = self._arrow_hit(cx, row, side, ui)
                metrics.region(screen, hit, 'game.scene_settings.SettingsScene.draw.158' + ':' + str(index) + ':' + str(side), ('settings.minus_dx', 'settings.plus_dx', 'settings.row_start', 'settings.row_step', 'settings.tri_hit', 'settings.arrow_size'))
                style.draw_arrow_button(
                    screen, self._arrow_center(cx, row, side, ui), side,
                    hit.collidepoint(mouse), size=ui.px(L['settings.arrow_size']))

        if self.notice:
            notice = ui.font(metrics.LAYOUT['system_settings.draw.font_17'], bold=True).render(
                self.notice, True, style.C_ACCENT)
            _layout_rect = screen.blit(notice, notice.get_rect(
                center=(cx, ui.px(L["settings.panel_y"] + 156))))
            metrics.region(screen, _layout_rect, 'game.scene_settings.SettingsScene.draw.170', ('settings.panel_y', 'system_settings.draw.font_17'))
        metrics.region(screen, self._back_rect(screen), 'game.scene_settings.SettingsScene.draw.172', ('settings.back_h', 'settings.back_w', 'settings.btn_y', 'system_settings.draw.button_font'))
        style.draw_button(screen, self._back_rect(screen), "返回",
                          big=True, text_size=ui.px(metrics.LAYOUT['system_settings.draw.button_font']))
