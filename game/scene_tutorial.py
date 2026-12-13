"""新手教程：占位页（内容待补）。"""
import pygame
from game.presentation import display_surface
from game import metrics, style

L = metrics.LAYOUT


# 作用：显示指定主题的新手教程占位页。
# 输入：无。
# 输出：TutorialScene 对象。
class TutorialScene:
    """一块占位框 + 返回按钮。"""

    # 作用：初始化教程主题。
    # 输入：topic，教程主题；缺省时使用通用标题。
    # 输出：无。
    def __init__(self, topic=None):
        self.topic = topic or "新手教程"

    # 作用：计算返回按钮矩形。
    # 输入：screen，目标画面。
    # 输出：按钮 pygame.Rect。
    def _back_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["settings.back_w"]),
                           ui.px(L["settings.back_h"]))
        rect.center = (ui.W // 2, ui.px(L["settings.btn_y"]))
        return rect

    # 作用：处理教程页的返回操作。
    # 输入：event，pygame 事件。
    # 输出：点击返回时为 "back"，否则为 None。
    def handle_event(self, event):
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        screen = display_surface()
        if self._back_rect(screen).collidepoint(event.pos):
            return "back"
        return None

    # 作用：绘制教程标题、占位内容和返回按钮。
    # 输入：screen，目标画面。
    # 输出：无。
    def draw(self, screen):
        ui = metrics.for_screen(screen)
        style.draw_intro_bg(screen, ui.W, ui.H)
        cx = ui.W // 2

        title = ui.font(metrics.LAYOUT['tutorial.draw.font_52'], bold=True).render(
            f"{self.topic} · 新手教程", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(cx, ui.px(L["settings.title_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_tutorial.TutorialScene.draw.42', ('settings.title_y', 'tutorial.draw.font_52'))

        panel = pygame.Rect(0, 0, ui.px(L["settings.panel_w"]),
                            ui.px(L["settings.panel_h"]))
        panel.center = (cx, ui.px(L["settings.panel_y"]))
        metrics.region(screen, panel, 'game.scene_tutorial.TutorialScene.draw.48', ('settings.panel_h', 'settings.panel_w', 'settings.panel_y'))
        style.draw_panel(screen, panel, radius=ui.px(18))

        frame = panel.inflate(-ui.px(160), -ui.px(180))
        plate = pygame.Surface(frame.size, pygame.SRCALPHA)
        pygame.draw.rect(plate, (*style.C_TEXT_DIM, 26), plate.get_rect(),
                         border_radius=ui.px(12))
        pygame.draw.rect(plate, (*style.C_TEXT_DIM, 90), plate.get_rect(),
                         width=2, border_radius=ui.px(12))
        centre = (frame.width // 2, frame.height // 2)
        size = max(6, ui.px(26))
        pygame.draw.polygon(
            plate, (*style.C_TEXT_DIM, 150),
            [(centre[0], centre[1] - size),
             (centre[0] + size, centre[1]),
             (centre[0], centre[1] + size),
             (centre[0] - size, centre[1])], 2)
        _layout_rect = screen.blit(plate, frame.topleft)
        metrics.region(screen, _layout_rect, 'game.scene_tutorial.TutorialScene.draw.64', ('settings.panel_h', 'settings.panel_w', 'settings.panel_y'))

        hint = ui.font(metrics.LAYOUT['tutorial.draw.font_22']).render("教程内容占位 · 待补", True,
                                  style.C_TEXT_DIM)
        _layout_rect = screen.blit(hint, hint.get_rect(
            center=(frame.centerx, frame.centery + size * 2 + ui.px(28))))
        metrics.region(screen, _layout_rect, 'game.scene_tutorial.TutorialScene.draw.68', ('settings.panel_h', 'settings.panel_w', 'settings.panel_y', 'tutorial.draw.font_22'))

        metrics.region(screen, self._back_rect(screen), 'game.scene_tutorial.TutorialScene.draw.71', ('settings.back_h', 'settings.back_w', 'settings.btn_y', 'tutorial.draw.button_font'))
        style.draw_button(screen, self._back_rect(screen), "返回",
                          big=True, text_size=ui.px(metrics.LAYOUT['tutorial.draw.button_font']))
        esc = ui.font(metrics.LAYOUT['tutorial.draw.font_16']).render("ESC 返回", True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(esc, esc.get_rect(
            bottomleft=(ui.px(L["hint.x"]), ui.H - ui.px(L["hint.y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_tutorial.TutorialScene.draw.74', ('hint.x', 'hint.y', 'tutorial.draw.font_16'))
