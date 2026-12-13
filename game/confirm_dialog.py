"""通用确认弹窗（退出对局等）。

只做一件事：遮住画面、显示标题 / 说明、两个按钮，返回
``"confirm"`` / ``"cancel"`` / ``None``。ESC 取消，回车确认。
"""
import pygame
from game.presentation import display_surface
from game import metrics, style

L = metrics.LAYOUT


# 作用：管理带确认和取消操作的模态弹窗。
# 输入：无。
# 输出：ConfirmDialog 对象。
class ConfirmDialog:
    """一张半透明面板 + 继续 / 确认两个按钮。"""

    # 作用：设置标题、说明和按钮文案并初始化为关闭状态。
    # 输入：title、body，弹窗文本；confirm_text、cancel_text，按钮文案。
    # 输出：无。
    def __init__(self, title, body, confirm_text="确定",
                 cancel_text="取消"):
        self.title = title
        self.body = body
        self.confirm_text = confirm_text
        self.cancel_text = cancel_text
        self.active = False

    # 作用：显示弹窗。
    # 输入：无。
    # 输出：无。
    def open(self):
        self.active = True

    # 作用：关闭弹窗。
    # 输入：无。
    # 输出：无。
    def close(self):
        self.active = False

    # 作用：根据画面尺寸计算弹窗面板矩形。
    # 输入：screen，目标画面。
    # 输出：面板 pygame.Rect。
    def _panel(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(metrics.LAYOUT['confirm.panel_w']), ui.px(metrics.LAYOUT['confirm.panel_h']))
        rect.center = (ui.W // 2, ui.H // 2)
        return rect

    # 作用：计算取消和确认按钮的位置。
    # 输入：screen，目标画面。
    # 输出：以操作名为键、按钮矩形为值的字典。
    def _buttons(self, screen):
        ui = metrics.for_screen(screen)
        panel = self._panel(screen)
        width, height = ui.px(metrics.LAYOUT['confirm.button_w']), ui.px(metrics.LAYOUT['confirm.button_h'])
        dx = width // 2 + ui.px(metrics.LAYOUT['confirm.button_gap'])
        y = panel.bottom - ui.px(metrics.LAYOUT['confirm.button_bottom'])
        cancel = pygame.Rect(0, 0, width, height)
        cancel.center = (panel.centerx - dx, y)
        confirm = pygame.Rect(0, 0, width, height)
        confirm.center = (panel.centerx + dx, y)
        return {"cancel": cancel, "confirm": confirm}

    # 作用：处理弹窗键盘和鼠标操作。
    # 输入：event，pygame 事件。
    # 输出：确认、取消时返回对应字符串；否则返回 None。
    def handle_event(self, event):
        if not self.active:
            return None
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.close()
                return "cancel"
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.close()
                return "confirm"
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        screen = display_surface()
        for action, rect in self._buttons(screen).items():
            if rect.collidepoint(event.pos):
                self.close()
                return action
        return None

    # 作用：绘制激活状态下的遮罩、文本和按钮。
    # 输入：screen，目标画面。
    # 输出：无。
    def draw(self, screen):
        if not self.active:
            return
        ui = metrics.for_screen(screen)
        veil = pygame.Surface((ui.W, ui.H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 190))
        screen.blit(veil, (0, 0))
        panel = self._panel(screen)
        metrics.region(screen, panel, 'game.confirm_dialog.ConfirmDialog.draw.80', ('confirm.panel_h', 'confirm.panel_w'))
        style.draw_panel(screen, panel, radius=ui.px(16))
        title = ui.font(metrics.LAYOUT['confirm.draw.font_30'], bold=True).render(
            self.title, True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(panel.centerx, panel.top + ui.px(metrics.LAYOUT['confirm.title_y']))))
        metrics.region(screen, _layout_rect, 'game.confirm_dialog.ConfirmDialog.draw.83', ('confirm.draw.font_30', 'confirm.panel_h', 'confirm.panel_w', 'confirm.title_y'))
        body_font = ui.font(metrics.LAYOUT['confirm.draw.font_18'])
        y = panel.top + ui.px(metrics.LAYOUT['confirm.body_y'])
        for line in self.body:
            text = body_font.render(line, True, style.C_TEXT)
            _layout_rect = screen.blit(text, text.get_rect(center=(panel.centerx, y)))
            metrics.region(screen, _layout_rect, 'game.confirm_dialog.ConfirmDialog.draw.89', ('confirm.body_y', 'confirm.draw.font_18', 'confirm.line_step', 'confirm.panel_h', 'confirm.panel_w'))
            y += ui.px(metrics.LAYOUT['confirm.line_step'])
        buttons = self._buttons(screen)
        metrics.region(screen, buttons['cancel'], 'game.confirm_dialog.ConfirmDialog.draw.92', ('confirm.button_bottom', 'confirm.button_gap', 'confirm.button_h', 'confirm.button_w', 'confirm.draw.button_font', 'confirm.panel_h', 'confirm.panel_w'))
        style.draw_button(screen, buttons["cancel"], self.cancel_text,
                          primary=True, text_size=ui.px(metrics.LAYOUT['confirm.draw.button_font']))
        metrics.region(screen, buttons['confirm'], 'game.confirm_dialog.ConfirmDialog.draw.94', ('confirm.button_bottom', 'confirm.button_gap', 'confirm.button_h', 'confirm.button_w', 'confirm.draw.button_font', 'confirm.panel_h', 'confirm.panel_w'))
        style.draw_button(screen, buttons["confirm"], self.confirm_text,
                          text_size=ui.px(metrics.LAYOUT['confirm.draw.button_font']))
