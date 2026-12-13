"""调试密码输入框：回车确认、ESC 取消，密码错误清空重输。"""
import pygame

from game import metrics, style

L = metrics.LAYOUT


# 作用：管理调试模式的密码输入、校验和弹窗绘制。
# 输入：无。
# 输出：PasswordDialog 对象。
class PasswordDialog:
    """在开始页点「调试模式」时弹出的密码框。"""

    # 作用：创建密码框并保存密码校验回调。
    # 输入：verify，接收明文并返回布尔值的校验函数。
    # 输出：无。
    def __init__(self, verify):
        self.verify = verify
        self.active = False
        self.text = ""
        self.error = ""
        self.error_timer = 0.0

    # 作用：打开密码框并清空输入及错误状态。
    # 输入：无。
    # 输出：无。
    def open(self):
        self.active = True
        self.text = ""
        self.error = ""
        self.error_timer = 0.0

    # 作用：关闭密码框并清空输入与错误信息。
    # 输入：无。
    # 输出：无。
    def close(self):
        self.active = False
        self.text = ""
        self.error = ""

    # 作用：计算密码输入框矩形。
    # 输入：screen，目标画面。
    # 输出：输入框 pygame.Rect。
    def _box_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["pwd.box_w"]),
                           ui.px(L["pwd.box_h"]))
        rect.center = (ui.W // 2, ui.H // 2 + ui.px(L["pwd.box_dy"]))
        return rect

    # 作用：计算确认和取消按钮矩形。
    # 输入：screen，目标画面。
    # 输出：以操作名为键、按钮矩形为值的字典。
    def _buttons(self, screen):
        ui = metrics.for_screen(screen)
        cx, cy = ui.W // 2, ui.H // 2
        bw, bh = ui.px(L["pwd.btn_w"]), ui.px(L["pwd.btn_h"])
        ok = pygame.Rect(0, 0, bw, bh)
        ok.center = (cx - ui.px(L["pwd.btn_dx"]),
                     cy + ui.px(L["pwd.btn_dy"]))
        cancel = pygame.Rect(0, 0, bw, bh)
        cancel.center = (cx + ui.px(L["pwd.btn_dx"]),
                         cy + ui.px(L["pwd.btn_dy"]))
        return {"ok": ok, "cancel": cancel}

    # 作用：处理密码输入、键盘确认和鼠标按钮操作。
    # 输入：event，pygame 事件；screen，目标画面。
    # 输出：密码验证通过时为 True，否则为 False。
    def handle_event(self, event, screen):
        if not self.active:
            return False
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.close()
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return self._try()
            elif event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            else:
                char = event.unicode
                if char and char.isprintable() and len(self.text) < 32:
                    self.text += char
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            buttons = self._buttons(screen)
            if buttons["ok"].collidepoint(event.pos):
                return self._try()
            if buttons["cancel"].collidepoint(event.pos):
                self.close()
        return False

    # 作用：调用校验函数验证当前输入并更新弹窗状态。
    # 输入：无。
    # 输出：验证通过时为 True，否则为 False。
    def _try(self):
        if not self.text:
            self.error = "密码不能为空"
            self.error_timer = 1.5
            return False
        if self.verify(self.text):
            self.close()
            return True
        self.error = "密码错误"
        self.error_timer = 1.5
        self.text = ""
        return False

    # 作用：递减错误提示计时并在到期时清除提示。
    # 输入：dt，帧间隔（秒）。
    # 输出：无。
    def update(self, dt):
        if self.error_timer > 0:
            self.error_timer -= dt
            if self.error_timer <= 0:
                self.error = ""

    # 作用：绘制密码输入面板、状态提示和按钮。
    # 输入：screen，目标画面。
    # 输出：无。
    def draw(self, screen):
        if not self.active:
            return
        ui = metrics.for_screen(screen)
        width, height = ui.W, ui.H
        cx, cy = width // 2, height // 2
        veil = pygame.Surface((width, height), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 205))
        screen.blit(veil, (0, 0))

        panel = pygame.Rect(0, 0, ui.px(L["pwd.panel_w"]),
                            ui.px(L["pwd.panel_h"]))
        panel.center = (cx, cy)
        metrics.region(screen, panel, 'game.password_dialog.PasswordDialog.draw.116', ('pwd.panel_h', 'pwd.panel_w'))
        style.draw_panel(screen, panel, radius=ui.px(16))

        title = ui.font(metrics.LAYOUT['password.draw.font_28'], bold=True).render(
            "请输入调试密码", True, style.C_TEXT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(cx, cy + ui.px(L["pwd.title_dy"]))))
        metrics.region(screen, _layout_rect, 'game.password_dialog.PasswordDialog.draw.120', ('password.draw.font_28', 'pwd.title_dy'))

        box = self._box_rect(screen)
        metrics.region(screen, box, 'game.password_dialog.PasswordDialog.draw.124', ('pwd.box_dy', 'pwd.box_h', 'pwd.box_w'))
        pygame.draw.rect(screen, (22, 12, 26), box, border_radius=ui.px(8))
        metrics.region(screen, box, 'game.password_dialog.PasswordDialog.draw.125', ('pwd.box_dy', 'pwd.box_h', 'pwd.box_w'))
        pygame.draw.rect(screen, (170, 108, 52), box, ui.px(2),
                         border_radius=ui.px(8))
        if self.text:
            shown, colour = "*" * len(self.text), style.C_TEXT
        else:
            shown, colour = "输入密码…", style.C_TEXT_DIM
        text = ui.font(metrics.LAYOUT['password.draw.font_24'], bold=True).render(shown, True, colour)
        _layout_rect = screen.blit(text, text.get_rect(
            midleft=(box.x + ui.px(14), box.centery)))
        metrics.region(screen, _layout_rect, 'game.password_dialog.PasswordDialog.draw.132', ('password.draw.font_24', 'pwd.box_dy', 'pwd.box_h', 'pwd.box_w'))

        if self.error:
            error = ui.font(metrics.LAYOUT['password.draw.font_20'], bold=True).render(
                self.error, True, style.C_DANGER)
            _layout_rect = screen.blit(error, error.get_rect(
                center=(cx, cy + ui.px(L["pwd.err_dy"]))))
            metrics.region(screen, _layout_rect, 'game.password_dialog.PasswordDialog.draw.138', ('password.draw.font_20', 'pwd.err_dy'))

        buttons = self._buttons(screen)
        metrics.region(screen, buttons['ok'], 'game.password_dialog.PasswordDialog.draw.142', ('password.draw.button_font', 'pwd.btn_dx', 'pwd.btn_dy', 'pwd.btn_h', 'pwd.btn_w'))
        style.draw_button(screen, buttons["ok"], "确认", primary=True,
                          text_size=ui.px(metrics.LAYOUT['password.draw.button_font']))
        metrics.region(screen, buttons['cancel'], 'game.password_dialog.PasswordDialog.draw.144', ('password.draw.button_font', 'pwd.btn_dx', 'pwd.btn_dy', 'pwd.btn_h', 'pwd.btn_w'))
        style.draw_button(screen, buttons["cancel"], "取消",
                          text_size=ui.px(metrics.LAYOUT['password.draw.button_font']))

        hint = ui.font(metrics.LAYOUT['password.draw.font_15']).render(
            "回车确认 · ESC 取消", True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(hint, hint.get_rect(
            center=(cx, cy + ui.px(L["pwd.hint_dy"]))))
        metrics.region(screen, _layout_rect, 'game.password_dialog.PasswordDialog.draw.149', ('password.draw.font_15', 'pwd.hint_dy'))
