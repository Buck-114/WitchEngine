"""联机：大厅、房间码输入、多人房间、划拳、比赛结果、对局列表、观战。"""
import pygame
from game.presentation import display_surface
from game import layout, metrics, style
from game import player_list_layout  # Register room player-list parameters.
from game.card import Card
from game.scene_mode_setup import BOT_TIERS
from modes.tarot_race.agent.tier_catalog import RACE_AGENT_TIERS
from net.match import RPS_CHOICES, RPS_NAMES
from net.relay import normalize_code
from net.session import NICK_LIMIT, PARTY_LIMIT, PARTY_NAMES

L = metrics.LAYOUT

LOBBY_ITEMS = (
    ("create", "创建房间"),
    ("join", "加入房间"),
    ("back", "返回"),
)

RPS_LABELS = {"rock": "石头", "scissors": "剪刀", "paper": "布"}


# 功能：功能：画一个按钮，不可点时压一层暗色（“灰掉”）。
# 参数：screen、rect、text、enabled、primary。
# 返回：无。
def draw_net_button(screen, rect, text, enabled=True, primary=False):
    ui = metrics.for_screen(screen)
    metrics.region(screen, rect, 'game.scene_net..draw_net_button.25', ('network.draw_net_button.button_font',))
    style.draw_button(screen, rect, text, primary=primary and enabled,
                      text_size=ui.px(metrics.LAYOUT['network.draw_net_button.button_font']))
    if not enabled:
        veil = pygame.Surface(rect.size, pygame.SRCALPHA)
        veil.fill((8, 6, 12, 155))
        screen.blit(veil, rect.topleft)



# 功能：LobbyScene场景及其界面状态。
# 参数：mode。
# 返回：类实例。
class LobbyScene:
    """双人对战入口：创建房间或输入房间码加入。"""

# 功能：初始化对象状态。
# 参数：mode。
# 返回：无。
    def __init__(self, mode="create"):
        self.mode = mode
        self.message = ""
        self.dialog = False
        self.code = ""
        self.error = ""
        self.nick = ""
        self.composing = ""
        self.editing_nick = False

# 功能：处理buttons相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _buttons(self, screen):
        ui = metrics.for_screen(screen)
        bw, bh = ui.px(L["net.btn_w"]), ui.px(L["net.btn_h"])
        gap = ui.px(L["net.btn_gap"])
        y0 = ui.px(L["net.btn_y"])
        buttons = {}
        for index, (key, _text) in enumerate(LOBBY_ITEMS):
            rect = pygame.Rect(0, 0, bw, bh)
            rect.center = (ui.W // 2, y0 + index * (bh + gap))
            buttons[key] = rect
        return buttons

# 功能：功能：昵称输入框。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _nick_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["net.nick_w"]),
                           ui.px(L["net.nick_h"]))
        rect.center = (ui.W // 2 + ui.px(L["net.nick_dx"]),
                       ui.px(L["net.nick_y"]))
        return rect

# 功能：计算面板panel相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _panel(self, screen):
        ui = metrics.for_screen(screen)
        panel = pygame.Rect(0, 0, ui.px(L["net.dialog_w"]),
                            ui.px(L["net.dialog_h"]))
        panel.center = (ui.W // 2, ui.H // 2)
        return panel

# 功能：处理field相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _field(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["net.field_w"]),
                           ui.px(L["net.field_h"]))
        rect.center = (ui.W // 2, ui.H // 2 + ui.px(L["net.field_dy"]))
        return rect

# 功能：处理buttons相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _dialog_buttons(self, screen):
        ui = metrics.for_screen(screen)
        panel = self._panel(screen)
        bw, bh = ui.px(L["net.dialog_btn_w"]), ui.px(L["net.dialog_btn_h"])
        dx = bw // 2 + ui.px(L["net.dialog_btn_dx"])
        y = panel.bottom - ui.px(L["net.dialog_btn_dy"])
        ok = pygame.Rect(0, 0, bw, bh)
        ok.center = (ui.W // 2 - dx, y)
        cancel = pygame.Rect(0, 0, bw, bh)
        cancel.center = (ui.W // 2 + dx, y)
        return {"ok": ok, "cancel": cancel}

# 功能：处理event相关数据或界面。
# 参数：event。
# 返回：界面动作标识；无动作时为 None。
    def handle_event(self, event):
        screen = display_surface()
        if self.dialog:
            return self._handle_dialog(event, screen)
        if self.editing_nick:
            if self._handle_nick(event):
                return None
            self.editing_nick = False
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "back"
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        if self._nick_rect(screen).collidepoint(event.pos):
            self._begin_nick()
            return None
        for key, rect in self._buttons(screen).items():
            if not rect.collidepoint(event.pos):
                continue
            if key == "back":
                return "back"
            if not self.nick.strip():
                self.message = "先输入昵称"
                return None
            if key == "join":
                self.dialog = True
                self.code = ""
                self.error = ""
                try:
                    pygame.key.start_text_input()
                except (AttributeError, pygame.error):
                    pass
                return None
            return key
        return None

# 功能：功能：开始编辑昵称（打开文本输入，中文输入法才收得到字）。
# 参数：无。
# 返回：无。
    def _begin_nick(self):
        self.editing_nick = True
        self.composing = ""
        self.message = ""
        try:
            pygame.key.start_text_input()
            pygame.key.set_text_input_rect(
                self._nick_rect(display_surface()))
        except (AttributeError, pygame.error):
            pass

# 功能：功能：结束编辑昵称。
# 参数：无。
# 返回：无。
    def _end_nick(self):
        self.editing_nick = False
        self.composing = ""
        try:
            pygame.key.stop_text_input()
        except (AttributeError, pygame.error):
            pass

    # 字符由 TEXTINPUT 接收以兼容中文输入法；鼠标移动、抬起不结束编辑。
    # 功能：处理昵称组字、文本提交、控制键和框外点击。
    # 参数：event pygame 输入事件。
    # 返回：是否消费事件；False 让框外点击继续交给按钮处理。
    def _handle_nick(self, event):
        if event.type == pygame.TEXTEDITING:
            # 输入法组字中：把正在打的字显示在框里（候选框由系统画）
            self.composing = event.text or ""
            return True
        if event.type == pygame.TEXTINPUT:
            typed = "".join(char for char in (event.text or "")
                            if char.isprintable())
            if typed:
                room = max(0, NICK_LIMIT - len(self.nick))
                self.nick += typed[:room]
            self.composing = ""
            return True
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER,
                             pygame.K_ESCAPE):
                self._end_nick()
                return True
            if event.key == pygame.K_BACKSPACE:
                self.nick = self.nick[:-1]
                return True
            return True
        if event.type == pygame.MOUSEBUTTONDOWN:
            if self._nick_rect(
                    display_surface()).collidepoint(event.pos):
                return True
            self._end_nick()
            return False
        return True

# 功能：处理dialog相关数据或界面。
# 参数：event、screen。
# 返回：计算结果；无显式结果的分支返回 None。
    def _handle_dialog(self, event, screen):
        if event.type == pygame.TEXTINPUT:
            for char in (event.text or "").upper():
                if (char in "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
                        and len(self.code) < L["net.code_length"]):
                    self.code += char
            return None
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.dialog = False
                self._stop_dialog_input()
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return self._confirm()
            elif event.key == pygame.K_BACKSPACE:
                self.code = self.code[:-1]
            return None
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            buttons = self._dialog_buttons(screen)
            if buttons["ok"].collidepoint(event.pos):
                return self._confirm()
            if buttons["cancel"].collidepoint(event.pos):
                self.dialog = False
        return None

# 功能：功能：关掉房间码输入法。
# 参数：无。
# 返回：无。
    def _stop_dialog_input(self):
        try:
            pygame.key.stop_text_input()
        except (AttributeError, pygame.error):
            pass

# 功能：确认confirm相关数据或界面。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _confirm(self):
        code = normalize_code(self.code)
        if len(code) != L["net.code_length"]:
            self.error = "房间码是 6 位"
            return None
        self.dialog = False
        self._stop_dialog_input()
        return ("join", code)

# 功能：绘制draw相关数据或界面。
# 参数：screen。
# 返回：无。
    def draw(self, screen):
        ui = metrics.for_screen(screen)
        style.draw_intro_bg(screen, ui.W, ui.H)
        title = ui.font(metrics.LAYOUT['network.draw.font_64'], bold=True).render(
            "多人联机", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(ui.W // 2, ui.px(L["net.title_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_net.LobbyScene.draw.233', ('net.title_y', 'network.draw.font_64'))
        for key, text in LOBBY_ITEMS:
            primary = (key == self.mode) or (
                self.mode == "duel" and key == "create")
            metrics.region(screen, self._buttons(screen)[key], 'game.scene_net.LobbyScene.draw.238' + ':' + str(key), ('net.btn_gap', 'net.btn_h', 'net.btn_w', 'net.btn_y', 'network.draw.button_font'))
            style.draw_button(screen, self._buttons(screen)[key], text,
                              big=True, primary=primary,
                              text_size=ui.px(metrics.LAYOUT['network.draw.button_font']))
        self._draw_nick(screen, ui)
        hints = {
            "create": "输入昵称后创建房间；房间里可以聊天、开经典 / 魔女、约双人",
            "join": "输入昵称后点「加入房间」，再输入房主给你的房间码",
            "duel": "创建房间后邀请一位玩家，在房间里发起双人对战",
        }
        hint = ui.font(metrics.LAYOUT['network.draw.font_16']).render(
            hints.get(self.mode, hints["create"]), True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(hint, hint.get_rect(
            center=(ui.W // 2, ui.H - ui.px(L["net.hint_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_net.LobbyScene.draw.249', ('net.hint_y', 'network.draw.font_16'))
        if self.message:
            text = ui.font(metrics.LAYOUT['network.draw.font_18'], bold=True).render(
                self.message, True, style.C_DANGER)
            _layout_rect = screen.blit(text, text.get_rect(
                center=(ui.W // 2, ui.px(L["net.status_y"]))))
            metrics.region(screen, _layout_rect, 'game.scene_net.LobbyScene.draw.254', ('net.status_y', 'network.draw.font_18'))
        if self.dialog:
            self._draw_dialog(screen, ui)

# 功能：功能：画昵称输入框。
# 参数：screen、ui。
# 返回：无。
    def _draw_nick(self, screen, ui):
        rect = self._nick_rect(screen)
        label = ui.font(metrics.LAYOUT['network.nick.font_20']).render("昵称", True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(label, label.get_rect(
            midright=(rect.left - ui.px(12), rect.centery)))
        metrics.region(screen, _layout_rect, 'game.scene_net.LobbyScene._draw_nick.263', ('net.nick_dx', 'net.nick_h', 'net.nick_w', 'net.nick_y', 'network.nick.font_20'))
        metrics.region(screen, rect, 'game.scene_net.LobbyScene._draw_nick.265', ('net.nick_dx', 'net.nick_h', 'net.nick_w', 'net.nick_y'))
        pygame.draw.rect(screen, (22, 12, 26), rect,
                         border_radius=ui.px(8))
        edge = style.C_ACCENT if self.editing_nick else (170, 108, 52)
        metrics.region(screen, rect, 'game.scene_net.LobbyScene._draw_nick.268', ('net.nick_dx', 'net.nick_h', 'net.nick_w', 'net.nick_y'))
        pygame.draw.rect(screen, edge, rect, ui.px(2),
                         border_radius=ui.px(8))
        shown = self.nick or ("" if self.composing else "输入昵称…")
        colour = style.C_TEXT if self.nick else style.C_TEXT_DIM
        font = ui.font(metrics.LAYOUT['network.nick.font_22'], bold=True)
        text = font.render(shown, True, colour)
        left = rect.x + ui.px(12)
        _layout_rect = screen.blit(text, text.get_rect(midleft=(left, rect.centery)))
        metrics.region(screen, _layout_rect, 'game.scene_net.LobbyScene._draw_nick.275', ('net.nick_dx', 'net.nick_h', 'net.nick_w', 'net.nick_y', 'network.nick.font_22'))
        if self.composing:
            composition = font.render(self.composing, True, style.C_ACCENT)
            _layout_rect = screen.blit(composition, composition.get_rect(
                midleft=(left + text.get_width(), rect.centery)))
            metrics.region(screen, _layout_rect, 'game.scene_net.LobbyScene._draw_nick.278', ('net.nick_dx', 'net.nick_h', 'net.nick_w', 'net.nick_y', 'network.nick.font_22'))
            # 组字下面画一条线，和普通字符区分
            pygame.draw.line(
                screen, style.C_ACCENT,
                (left + text.get_width(), rect.bottom - ui.px(10)),
                (left + text.get_width() + composition.get_width(),
                 rect.bottom - ui.px(10)), ui.px(2))
        if self.editing_nick:
            try:
                pygame.key.set_text_input_rect(rect)
            except (AttributeError, pygame.error):
                pass
        if self.editing_nick:
            tip = ui.font(metrics.LAYOUT['network.nick.font_14']).render("回车确认 · ESC 退出输入",
                                     True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(tip, tip.get_rect(
                midleft=(rect.right + ui.px(10), rect.centery)))
            metrics.region(screen, _layout_rect, 'game.scene_net.LobbyScene._draw_nick.294', ('net.nick_dx', 'net.nick_h', 'net.nick_w', 'net.nick_y', 'network.nick.font_14'))

# 功能：绘制dialog相关数据或界面。
# 参数：screen、ui。
# 返回：无。
    def _draw_dialog(self, screen, ui):
        veil = pygame.Surface((ui.W, ui.H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 200))
        screen.blit(veil, (0, 0))
        panel = self._panel(screen)
        metrics.region(screen, panel, 'game.scene_net.LobbyScene._draw_dialog.302', ('net.dialog_h', 'net.dialog_w'))
        style.draw_panel(screen, panel, radius=ui.px(16))
        title = ui.font(metrics.LAYOUT['network.dialog.font_26'], bold=True).render(
            "输入房间码", True, style.C_TEXT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(panel.centerx, panel.top + ui.px(40))))
        metrics.region(screen, _layout_rect, 'game.scene_net.LobbyScene._draw_dialog.305', ('net.dialog_h', 'net.dialog_w', 'network.dialog.font_26'))
        field = self._field(screen)
        metrics.region(screen, field, 'game.scene_net.LobbyScene._draw_dialog.308', ('net.field_dy', 'net.field_h', 'net.field_w'))
        pygame.draw.rect(screen, (22, 12, 26), field,
                         border_radius=ui.px(8))
        metrics.region(screen, field, 'game.scene_net.LobbyScene._draw_dialog.310', ('net.field_dy', 'net.field_h', 'net.field_w'))
        pygame.draw.rect(screen, (170, 108, 52), field, ui.px(2),
                         border_radius=ui.px(8))
        shown = self.code or "ABC123"
        colour = style.C_TEXT if self.code else style.C_TEXT_DIM
        text = ui.font(metrics.LAYOUT['network.dialog.font_34'], bold=True).render(shown, True, colour)
        _layout_rect = screen.blit(text, text.get_rect(center=field.center))
        metrics.region(screen, _layout_rect, 'game.scene_net.LobbyScene._draw_dialog.315', ('net.field_dy', 'net.field_h', 'net.field_w', 'network.dialog.font_34'))
        if self.error:
            error = ui.font(metrics.LAYOUT['network.dialog.font_18'], bold=True).render(
                self.error, True, style.C_DANGER)
            _layout_rect = screen.blit(error, error.get_rect(
                center=(ui.W // 2, field.bottom + ui.px(26))))
            metrics.region(screen, _layout_rect, 'game.scene_net.LobbyScene._draw_dialog.319', ('net.field_dy', 'net.field_h', 'net.field_w', 'network.dialog.font_18'))
        buttons = self._dialog_buttons(screen)
        metrics.region(screen, buttons['ok'], 'game.scene_net.LobbyScene._draw_dialog.322', ('net.dialog_btn_dx', 'net.dialog_btn_dy', 'net.dialog_btn_h', 'net.dialog_btn_w', 'net.dialog_h', 'net.dialog_w', 'network.dialog.button_font'))
        style.draw_button(screen, buttons["ok"], "加入", primary=True,
                          text_size=ui.px(metrics.LAYOUT['network.dialog.button_font']))
        metrics.region(screen, buttons['cancel'], 'game.scene_net.LobbyScene._draw_dialog.324', ('net.dialog_btn_dx', 'net.dialog_btn_dy', 'net.dialog_btn_h', 'net.dialog_btn_w', 'net.dialog_h', 'net.dialog_w', 'network.dialog.button_font'))
        style.draw_button(screen, buttons["cancel"], "取消",
                          text_size=ui.px(metrics.LAYOUT['network.dialog.button_font']))


ROOM_BUTTONS = (
    ("duel", "双人对战"),
    ("race", "塔罗竞速"),
    ("fate", "命运对战"),
    ("games", "对局列表"),
    ("cancel", "退出房间"),
)


# 功能：RoomScene场景及其界面状态。
# 参数：session、mode_settings。
# 返回：类实例。
class RoomScene:
    """多人房间：房间码、成员、双人 / 塔罗竞速 / 命运组队、对局列表、聊天。"""

    PICKER_ROWS = 5          # 邀请弹窗每页显示几个人
    BOT_ROW = {"mid": None, "nick": "＋ 加入人机"}

# 功能：初始化对象状态。
# 参数：session、mode_settings。
# 返回：无。
    def __init__(self, session, mode_settings=None):
        self.session = session
        self.mode_settings = mode_settings or {}
        self.picker = False
        self.picker_offset = 0
        self.picker_mode = "duel"     # duel / race / fate
        self.party_open = False
        self.message = ""
        self.pending_start = None     # 收到房主「开始」后交给 App 开局

# 功能：功能：右上角的房间码面板。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _code_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(300), ui.px(92))
        rect.topright = (ui.W - ui.px(24), ui.px(24))
        return rect

# 功能：功能：和开始页一致的居中竖排按钮。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _button_rects(self, screen):
        ui = metrics.for_screen(screen)
        width = ui.px(L["room.btn_w"])
        height = ui.px(L["room.btn_h"])
        gap = ui.px(L["room.btn_gap"])
        x = ui.W // 2 + ui.px(L["room.btn_x"])
        y = ui.px(L["room.btn_y"])
        return {key: pygame.Rect(x - width // 2, y + index * (height + gap),
                                 width, height)
                for index, (key, _text) in enumerate(ROOM_BUTTONS)}

# 功能：功能：别人发的邀请横幅。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _invite_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["room.invite_w"]), ui.px(96))
        rect.center = (ui.W // 2, ui.px(190))
        return rect

# 功能：处理buttons相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _invite_buttons(self, screen):
        ui = metrics.for_screen(screen)
        rect = self._invite_rect(screen)
        width, height = ui.px(130), ui.px(38)
        accept = pygame.Rect(0, 0, width, height)
        accept.center = (rect.centerx - ui.px(76), rect.bottom - ui.px(28))
        decline = pygame.Rect(0, 0, width, height)
        decline.center = (rect.centerx + ui.px(76), rect.bottom - ui.px(28))
        return {"accept": accept, "decline": decline}

# 功能：功能：邀请选人的弹窗。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _picker_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["room.invite_w"]),
                           ui.px(L["room.invite_h"]))
        rect.center = (ui.W // 2, ui.H // 2)
        return rect

# 功能：处理rows相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _picker_rows(self, screen):
        ui = metrics.for_screen(screen)
        rect = self._picker_rect(screen)
        rows = []
        y = rect.top + ui.px(90)
        members = self._picker_members()
        visible = members[self.picker_offset:
                          self.picker_offset + self.PICKER_ROWS]
        for member in visible:
            row = pygame.Rect(0, 0, ui.px(L["room.invite_w"]) - ui.px(80),
                              ui.px(44))
            row.center = (rect.centerx, y)
            rows.append((member, row))
            y += ui.px(48)
        return rows

# 功能：功能：选人弹窗里的条目：组队时第一条是“加入人机”。
# 参数：无。
# 返回：对应的矩形区域或区域映射。
    def _picker_members(self):
        members = list(self._others())
        if self.picker_mode != "duel":
            return [dict(self.BOT_ROW)] + members
        return members

# 功能：处理cancel相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _picker_cancel(self, screen):
        ui = metrics.for_screen(screen)
        rect = self._picker_rect(screen)
        button = pygame.Rect(0, 0, ui.px(160), ui.px(42))
        button.center = (rect.centerx, rect.bottom - ui.px(34))
        return button

# 功能：功能：房间里的其他人。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _others(self):
        return [member for member in self.session.member_list()
                if member["mid"] != self.session.my_mid]

# 功能：功能：当前要处理的那条邀请。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _invite(self):
        invites = self.session.incoming_invites
        return invites[0] if invites else None

# 功能：功能：状态栏文字。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _status_text(self):
        if self.message:
            return self.message
        if self.session.party is not None:
            mode = PARTY_NAMES.get(self.session.party_mode(), "塔罗")
            return (f"正在 {mode} 组队里"
                    f"（{self.session.party_total()} 个座位）")
        if self.session.notice:
            return self.session.notice
        invite = self.session.outgoing_invite
        if invite is not None:
            return f"已邀请 {invite['nick']}，等待回应…"
        if not self._others():
            return "把房间码发给朋友，等他们加入"
        return "可以发起双人 / 塔罗竞速 / 命运对战"

# 功能：功能：主按钮文字（邀请已经发出去时变成“取消邀请”）。
# 参数：key。
# 返回：对应的矩形区域或区域映射。
    def _button_label(self, key):
        if key == "duel" and self.session.outgoing_invite is not None:
            return "取消邀请"
        return dict(ROOM_BUTTONS)[key]

# 功能：更新update相关数据或界面。
# 参数：dt。
# 返回：无。
    def update(self, dt):
        self.session.poll()
        info = self.session.party_start_info
        if info is not None:
            self.session.party_start_info = None
            self.pending_start = info

# 功能：处理event相关数据或界面。
# 参数：event。
# 返回：界面动作标识；无动作时为 None。
    def handle_event(self, event):
        screen = display_surface()
        if self.picker:
            return self._handle_picker(event, screen)
        if self.party_open:
            return self._handle_party(event, screen)
        invite = self._invite()
        party_invite = self._party_invite()
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if invite is not None:
                buttons = self._invite_buttons(screen)
                if buttons["accept"].collidepoint(event.pos):
                    self.session.accept_invite(invite["id"])
                    self.message = ""
                    return None
                if buttons["decline"].collidepoint(event.pos):
                    self.session.decline_invite(invite["id"])
                    self.message = f"已拒绝 {invite['nick']} 的邀请"
                    return None
            if party_invite is not None:
                buttons = self._party_invite_buttons(screen)
                if buttons["accept"].collidepoint(event.pos):
                    if self.session.party_accept(party_invite["id"]):
                        self.party_open = True
                        self.message = ""
                    else:
                        self.message = "无法加入这个组队"
                    return None
                if buttons["decline"].collidepoint(event.pos):
                    self.session.party_decline(party_invite["id"])
                    self.message = f"已拒绝 {party_invite['nick']} 的组队邀请"
                    return None
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "cancel"
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        for key, rect in self._button_rects(screen).items():
            if not rect.collidepoint(event.pos):
                continue
            if key == "duel":
                if self.session.outgoing_invite is not None:
                    self.session.cancel_invite()
                    self.message = "已取消邀请"
                elif not self._others():
                    self.message = "房间里还没有别人"
                else:
                    others = self._others()
                    self.message = ""
                    if len(others) == 1:
                        self._invite_duel(others[0])
                    else:
                        self.picker = True
                        self.picker_mode = "duel"
                        self.picker_offset = 0
                return None
            if key in ("race", "fate"):
                self.message = ""
                self._open_party(key)
                return None
            if key in ("games", "cancel"):
                self.message = ""
                return key
        return None

# 功能：处理duel相关数据或界面。
# 参数：member。
# 返回：无。
    def _invite_duel(self, member):
        if self.session.invite(member["mid"]):
            self.message = ""
            self.session.notice = ""
        else:
            self.message = "无法发出邀请，请确认对手仍在房间且当前没有进行中的对局"

# 功能：功能：邀请弹窗里的事件。
# 参数：event、screen。
# 返回：对应的矩形区域或区域映射。
    def _handle_picker(self, event, screen):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.picker = False
            return None
        if event.type == pygame.MOUSEWHEEL:
            count = len(self._picker_members())
            self.picker_offset = max(
                0, min(self.picker_offset - event.y,
                       max(0, count - self.PICKER_ROWS)))
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        if self._picker_cancel(screen).collidepoint(event.pos):
            self.picker = False
            return None
        for member, row in self._picker_rows(screen):
            if row.collidepoint(event.pos):
                if member.get("mid") is None:
                    if self.session.party_add_bot(1):
                        self.message = "已加入 1 个人机"
                    else:
                        self.message = "座位已经满了"
                elif self.picker_mode == "duel":
                    self._invite_duel(member)
                else:
                    if self.session.party_invite(member["mid"]):
                        self.message = (f"已邀请 {member['nick']} 加入"
                                        f"{PARTY_NAMES[self.picker_mode]}组队…")
                    else:
                        self.message = "组队座位已经满了"
                self.picker = False
                return None
        return None

# 功能：功能：房间里的“塔罗竞速 / 命运对战”按钮：没组队就先建一个，再开面板。
# 参数：mode。
# 返回：无。
    def _open_party(self, mode):
        session = self.session
        if session.party is not None:
            self.party_open = True
            return
        key = "fate_battle" if mode == "fate" else "tarot_race"
        options = self.mode_settings.get(key, {})
        if session.party_open(mode, options):
            self.party_open = True
            self.message = ""
        else:
            self.message = "现在不能发起组队"

# 功能：功能：收到的组队邀请。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _party_invite(self):
        invites = self.session.party_invites
        return invites[0] if invites else None

# 功能：处理rect相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _party_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(720), ui.px(540))
        rect.center = (ui.W // 2, ui.H // 2)
        return rect

# 功能：处理row相关数据或界面。
# 参数：screen、index。
# 返回：计算结果；无显式结果的分支返回 None。
    def _party_row(self, screen, index):
        ui = metrics.for_screen(screen)
        rect = self._party_rect(screen)
        return pygame.Rect(rect.x + ui.px(40),
                           rect.y + ui.px(108) + index * ui.px(40),
                           rect.width - ui.px(80), ui.px(34))

# 功能：处理buttons相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _party_buttons(self, screen):
        ui = metrics.for_screen(screen)
        rect = self._party_rect(screen)
        height = ui.px(46)
        gap = ui.px(14)
        out = {}
        keys = (("invite", ui.px(230)), ("bot_minus", ui.px(110)),
                ("bot", ui.px(110)))
        total = sum(width for _key, width in keys) + gap * 2
        x = rect.centerx - total // 2
        for key, width in keys:
            out[key] = pygame.Rect(x, rect.bottom - ui.px(150), width, height)
            x += width + gap
        width = ui.px(230)
        out["action"] = pygame.Rect(rect.centerx - width - gap // 2,
                                    rect.bottom - ui.px(86), width, height)
        out["close"] = pygame.Rect(rect.centerx + gap // 2,
                                   rect.bottom - ui.px(86), width, height)
        out["assist"] = pygame.Rect(rect.x + ui.px(40),
                                    rect.bottom - ui.px(206),
                                    ui.px(240), ui.px(36))
        return out

# 功能：功能：第 index 个人机那一行的难度箭头（队长可点）。
# 参数：screen、index。
# 返回：对应的矩形区域或区域映射。
    def _party_bot_arrows(self, screen, index):
        ui = metrics.for_screen(screen)
        row = self._party_row(screen, len(self.session.party["members"])
                              + index)
        return {
            "bot_tier_%d_minus" % index: pygame.Rect(
                row.right - ui.px(180), row.y + ui.px(2),
                ui.px(34), ui.px(30)),
            "bot_tier_%d_plus" % index: pygame.Rect(
                row.right - ui.px(138), row.y + ui.px(2),
                ui.px(34), ui.px(30)),
        }

# 功能：功能：组队邀请横幅。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _party_invite_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["room.invite_w"]), ui.px(96))
        rect.center = (ui.W // 2, ui.px(190))
        return rect

# 功能：处理invitebuttons相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _party_invite_buttons(self, screen):
        ui = metrics.for_screen(screen)
        rect = self._party_invite_rect(screen)
        width, height = ui.px(130), ui.px(38)
        accept = pygame.Rect(0, 0, width, height)
        accept.center = (rect.centerx - ui.px(76), rect.bottom - ui.px(28))
        decline = pygame.Rect(0, 0, width, height)
        decline.center = (rect.centerx + ui.px(76), rect.bottom - ui.px(28))
        return {"accept": accept, "decline": decline}

# 功能：功能：组队面板里的事件。
# 参数：event、screen。
# 返回：计算结果；无显式结果的分支返回 None。
    def _handle_party(self, event, screen):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.party_open = False
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        session = self.session
        if session.party is None:
            self.party_open = False
            return None
        buttons = self._party_buttons(screen)
        host = session.party_is_host()
        if host:
            if buttons["invite"].collidepoint(event.pos):
                if not self._others():
                    self.message = "房间里还没有别人"
                else:
                    self.picker = True
                    self.picker_mode = session.party_mode()
                    self.picker_offset = 0
                return None
            if buttons["bot"].collidepoint(event.pos):
                limit = PARTY_LIMIT[session.party_mode()]
                if not session.party_add_bot(1):
                    self.message = f"最多 {limit} 个座位"
                return None
            if buttons["bot_minus"].collidepoint(event.pos):
                session.party_add_bot(-1)
                return None
            for index in range(len(session.party["bots"])):
                arrows = self._party_bot_arrows(screen, index)
                if arrows[f"bot_tier_{index}_minus"].collidepoint(event.pos):
                    session.party_bot_delta(index, -1)
                    return None
                if arrows[f"bot_tier_{index}_plus"].collidepoint(event.pos):
                    session.party_bot_delta(index, 1)
                    return None
            if buttons["assist"].collidepoint(event.pos):
                session.party_toggle_assist()
                return None
        if buttons["action"].collidepoint(event.pos):
            if host:
                options = self.mode_settings.get(
                    "fate_battle" if session.party_mode() == "fate"
                    else "tarot_race", {})
                info = session.party_start(options=options)
                if info is None:
                    self.message = "还有玩家没准备"
                    return None
                self.party_open = False
                return ("tarot_start", info["mode"], info["roster"],
                        info["seed"], info)
            ready = session.party.get("ready", {}).get(session.my_mid, False)
            session.party_ready(not ready)
            self.message = "已取消准备" if ready else "已准备"
            return None
        if buttons["close"].collidepoint(event.pos):
            session.party_close()
            self.party_open = False
            return None
        return None

# 功能：功能：独立可调的右侧玩家栏，默认与聊天框对齐。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _players_rect(self, screen):
        ui = metrics.for_screen(screen)
        width = max(1, ui.px(L["room.players.width"]))
        return pygame.Rect(ui.W - ui.px(L["room.players.right"]) - width,
                           ui.px(L["room.players.y"]), width,
                           max(1, ui.px(L["room.players.height"])))

# 功能：功能：成员排序：自己第一，其余房主优先，再按昵称字典序。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _ordered_members(self):
        members = self.session.member_list()
        mine = [member for member in members
                if member["mid"] == self.session.my_mid]
        others = [member for member in members
                  if member["mid"] != self.session.my_mid]
        others.sort(key=lambda member: (not member.get("host"),
                                        member.get("nick", "")))
        return mine + others

# 功能：换行处理playertext相关数据或界面。
# 参数：text、font、width。
# 返回：计算结果；无显式结果的分支返回 None。
    @staticmethod
    def _wrap_player_text(text, font, width):
        """Measure characters, including CJK and words without spaces."""
        if width <= 0:
            return []
        lines, line = [], ""
        for char in text:
            if char == "\n":
                lines.append(line)
                line = ""
                continue
            if line and font.size(line + char)[0] > width:
                lines.append(line)
                line = ""
            line += char
        if line or not lines:
            lines.append(line)
        return lines

# 功能：功能：标题、表头、信息独立调整，昵称按实际列宽换行。
# 参数：screen、ui。
# 返回：无。
    def _draw_players(self, screen, ui):
        prefix = "room.players."
        panel = self._players_rect(screen)
        panel_keys = tuple(prefix + key for key in
                           ("right", "y", "width", "height"))
        metrics.region(screen, panel, prefix + "panel", panel_keys)
        style.draw_panel(screen, panel, radius=ui.px(12))
        old_clip = screen.get_clip()
        panel_clip = old_clip.clip(panel)
        screen.set_clip(panel_clip)

# 功能：绘制text相关数据或界面。
# 参数：text、font、colour、x、y、width、identity、keys。
# 返回：无。
        def draw_text(text, font, colour, x, y, width, identity, keys):
            cell = pygame.Rect(x, y, max(0, width), font.get_height())
            screen.set_clip(panel_clip.clip(cell))
            try:
                rect = screen.blit(font.render(text, True, colour), (x, y))
                metrics.region(screen, rect, identity, keys)
            finally:
                screen.set_clip(panel_clip)

        try:
            members = self._ordered_members()
            title_font = ui.font(L[prefix + "title_font"], bold=True)
            title_x = panel.x + ui.px(L[prefix + "title_x"])
            draw_text(f"玩家（{len(members)}）", title_font, style.C_ACCENT,
                      title_x, panel.y + ui.px(L[prefix + "title_y"]),
                      panel.right - title_x, prefix + "title",
                      tuple(prefix + key for key in
                            ("title_font", "title_x", "title_y")))
            column_names = ("role", "nick", "status")
            gap = max(0, ui.px(L[prefix + "column_gap"]))

# 功能：处理columns相关数据或界面。
# 参数：group。
# 返回：计算结果；无显式结果的分支返回 None。
            def columns(group):
                offset = ui.px(L[prefix + group + "_x"])
                xs = [panel.x + offset + ui.px(L[prefix + name + "_x"])
                      for name in column_names]
                ends = xs[1:] + [panel.right - ui.px(14)]
                return [(x, max(0, end - x - (gap if i < 2 else 0)))
                        for i, (x, end) in enumerate(zip(xs, ends))]

            header_font = ui.font(L[prefix + "header_font"])
            for name, label, (x, width) in zip(
                    column_names, ("身份", "昵称", "状态"), columns("header")):
                keys = ("header_font", "header_x", "header_y", name + "_x",
                        "column_gap")
                if name == "nick":
                    keys += ("status_x",)
                elif name == "role":
                    keys += ("nick_x",)
                draw_text(label, header_font, style.C_TEXT_DIM, x,
                          panel.y + ui.px(L[prefix + "header_y"]), width,
                          prefix + "header." + name,
                          tuple(prefix + key for key in keys))
            status_names = {"idle": "空闲中", "playing": "游玩中",
                            "watching": "观战中"}
            font = ui.font(L[prefix + "info_font"])
            line_step = max(font.get_height(), font.get_linesize())
            row_step = max(0, ui.px(L[prefix + "row_step"]))
            info_columns = columns("info")
            y = panel.y + ui.px(L[prefix + "info_y"])
            for index, member in enumerate(members):
                if y >= panel_clip.bottom:
                    break
                values = (
                    ("房主" if member.get("host") else "访客",
                     style.C_ACCENT if member.get("host") else style.C_TEXT_DIM),
                    (member.get("nick", ""), style.C_TEXT),
                    (status_names.get(member.get("status", "idle"), "空闲中"),
                     style.C_TEXT_DIM),
                )
                row_height = font.get_height()
                for name, (text, colour), (x, width) in zip(
                        column_names, values, info_columns):
                    lines = self._wrap_player_text(text, font, width)
                    row_height = max(row_height, max(0, len(lines) - 1)
                                     * line_step + font.get_height())
                    keys = tuple(prefix + key for key in
                                 ("info_font", "info_x", "info_y", "row_step",
                                  name + "_x", "column_gap"))
                    if name == "nick":
                        keys += (prefix + "status_x",)
                    elif name == "role":
                        keys += (prefix + "nick_x",)
                    for line_index, line in enumerate(lines):
                        draw_text(line, font, colour, x,
                                  y + line_index * line_step, width,
                                  f"{prefix}info.{index}.{name}.{line_index}", keys)
                y += max(row_step, row_height + max(1, ui.px(4)))
        finally:
            screen.set_clip(old_clip)

# 功能：绘制draw相关数据或界面。
# 参数：screen。
# 返回：无。
    def draw(self, screen):
        ui = metrics.for_screen(screen)
        style.draw_intro_bg(screen, ui.W, ui.H)
        title = ui.font(metrics.LAYOUT['network.draw.font_52'], bold=True).render(
            "多人联机 · 房间", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(ui.W // 2, ui.px(L["net.title_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene.draw.784', ('net.title_y', 'network.draw.font_52'))
        self._draw_code(screen, ui)
        self._draw_players(screen, ui)
        for key, rect in self._button_rects(screen).items():
            primary = key == "duel"
            metrics.region(screen, rect, 'game.scene_net.RoomScene.draw.790' + ':' + str(key), ('network.draw.button_font', 'room.btn_gap', 'room.btn_h', 'room.btn_w', 'room.btn_x', 'room.btn_y'))
            style.draw_button(screen, rect, self._button_label(key),
                              primary=primary, text_size=ui.px(metrics.LAYOUT['network.draw.button_font']))
        invite = self._invite()
        if invite is not None:
            self._draw_invite(screen, ui, invite)
        else:
            party_invite = self._party_invite()
            if party_invite is not None:
                self._draw_party_invite(screen, ui, party_invite)
        if self.party_open:
            self._draw_party(screen, ui)
        if self.picker:
            self._draw_picker(screen, ui)

# 功能：功能：右上角房间码。
# 参数：screen、ui。
# 返回：无。
    def _draw_code(self, screen, ui):
        panel = self._code_rect(screen)
        style.draw_panel(screen, panel, radius=ui.px(14))
        label = ui.font(metrics.LAYOUT['network.code.font_16']).render("房间码", True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(label, label.get_rect(
            midleft=(panel.left + ui.px(18), panel.top + ui.px(26))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_code.809', ('network.code.font_16',))
        code = ui.font(metrics.LAYOUT['network.code.font_36'], bold=True).render(
            self.session.room_code(), True, style.C_ACCENT)
        _layout_rect = screen.blit(code, code.get_rect(
            midleft=(panel.left + ui.px(18), panel.top + ui.px(60))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_code.813', ('network.code.font_36',))
        count = ui.font(metrics.LAYOUT['network.code.font_14']).render(
            f"成员 {len(self.session.member_list())}", True,
            style.C_TEXT_DIM)
        _layout_rect = screen.blit(count, count.get_rect(
            midright=(panel.right - ui.px(18), panel.top + ui.px(26))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_code.818', ('network.code.font_14',))

# 功能：功能：别人发来的双人邀请横幅。
# 参数：screen、ui、invite。
# 返回：无。
    def _draw_invite(self, screen, ui, invite):
        rect = self._invite_rect(screen)
        metrics.region(screen, rect, 'game.scene_net.RoomScene._draw_invite.824', ('room.invite_w',))
        style.draw_panel(screen, rect, radius=ui.px(14))
        text = ui.font(metrics.LAYOUT['network.invite.font_22'], bold=True).render(
            f"{invite['nick']} 邀请你双人对战", True, style.C_TEXT)
        _layout_rect = screen.blit(text, text.get_rect(
            center=(rect.centerx, rect.top + ui.px(32))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_invite.827', ('network.invite.font_22', 'room.invite_w'))
        buttons = self._invite_buttons(screen)
        metrics.region(screen, buttons['accept'], 'game.scene_net.RoomScene._draw_invite.830', ('network.invite.button_font', 'room.invite_w'))
        style.draw_button(screen, buttons["accept"], "接受", primary=True,
                          text_size=ui.px(metrics.LAYOUT['network.invite.button_font']))
        metrics.region(screen, buttons['decline'], 'game.scene_net.RoomScene._draw_invite.832', ('network.invite.button_font', 'room.invite_w'))
        style.draw_button(screen, buttons["decline"], "拒绝",
                          text_size=ui.px(metrics.LAYOUT['network.invite.button_font']))

# 功能：功能：邀请选人弹窗。
# 参数：screen、ui。
# 返回：无。
    def _draw_picker(self, screen, ui):
        veil = pygame.Surface((ui.W, ui.H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 185))
        screen.blit(veil, (0, 0))
        panel = self._picker_rect(screen)
        metrics.region(screen, panel, 'game.scene_net.RoomScene._draw_picker.841', ('room.invite_h', 'room.invite_w'))
        style.draw_panel(screen, panel, radius=ui.px(16))
        if self.picker_mode == "duel":
            heading = "邀请谁双人对战？"
        else:
            heading = f"邀请谁加入{PARTY_NAMES[self.picker_mode]}组队？"
        title = ui.font(metrics.LAYOUT['network.picker.font_26'], bold=True).render(
            heading, True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(panel.centerx, panel.top + ui.px(42))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_picker.848', ('network.picker.font_26', 'room.invite_h', 'room.invite_w'))
        for member, row in self._picker_rows(screen):
            metrics.region(screen, row, 'game.scene_net.RoomScene._draw_picker.851', ('network.picker.button_font', 'room.invite_h', 'room.invite_w'))
            style.draw_button(screen, row, member["nick"],
                              primary=member.get("mid") is None,
                              text_size=ui.px(metrics.LAYOUT['network.picker.button_font']))
        total = len(self._picker_members())
        if total > self.PICKER_ROWS:
            hint = ui.font(metrics.LAYOUT['network.picker.font_14']).render(
                f"滚轮翻页 · {self.picker_offset + 1}-"
                f"{min(total, self.picker_offset + self.PICKER_ROWS)}"
                f"/{total}",
                True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(hint, hint.get_rect(
                center=(panel.centerx, panel.bottom - ui.px(74))))
            metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_picker.861', ('network.picker.font_14', 'room.invite_h', 'room.invite_w'))
        metrics.region(screen, self._picker_cancel(screen), 'game.scene_net.RoomScene._draw_picker.863', ('network.picker.button_font', 'room.invite_h', 'room.invite_w'))
        style.draw_button(screen, self._picker_cancel(screen), "取消",
                          text_size=ui.px(metrics.LAYOUT['network.picker.button_font']))

# 功能：功能：别人发来的塔罗组队邀请横幅。
# 参数：screen、ui、invite。
# 返回：无。
    def _draw_party_invite(self, screen, ui, invite):
        rect = self._party_invite_rect(screen)
        metrics.region(screen, rect, 'game.scene_net.RoomScene._draw_party_invite.869', ('room.invite_w',))
        style.draw_panel(screen, rect, radius=ui.px(14))
        text = ui.font(metrics.LAYOUT['network.party_invite.font_22'], bold=True).render(
            f"{invite['nick']} 邀请你组队：{PARTY_NAMES[invite['mode']]}",
            True, style.C_TEXT)
        _layout_rect = screen.blit(text, text.get_rect(
            center=(rect.centerx, rect.top + ui.px(32))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_party_invite.873', ('network.party_invite.font_22', 'room.invite_w'))
        buttons = self._party_invite_buttons(screen)
        metrics.region(screen, buttons['accept'], 'game.scene_net.RoomScene._draw_party_invite.876', ('network.party_invite.button_font', 'room.invite_w'))
        style.draw_button(screen, buttons["accept"], "接受", primary=True,
                          text_size=ui.px(metrics.LAYOUT['network.party_invite.button_font']))
        metrics.region(screen, buttons['decline'], 'game.scene_net.RoomScene._draw_party_invite.878', ('network.party_invite.button_font', 'room.invite_w'))
        style.draw_button(screen, buttons["decline"], "拒绝",
                          text_size=ui.px(metrics.LAYOUT['network.party_invite.button_font']))

# 功能：功能：塔罗组队面板：名单 / 准备 / 人机 / 开始。
# 参数：screen、ui。
# 返回：无。
    def _draw_party(self, screen, ui):
        veil = pygame.Surface((ui.W, ui.H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 190))
        screen.blit(veil, (0, 0))
        panel = self._party_rect(screen)
        style.draw_panel(screen, panel, radius=ui.px(16))
        session = self.session
        party = session.party
        if party is None:
            self.party_open = False
            return
        mode = party["mode"]
        host = session.party_is_host()
        title = ui.font(metrics.LAYOUT['network.party.font_28'], bold=True).render(
            f"{PARTY_NAMES[mode]} · 组队", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(panel.centerx, panel.y + ui.px(34))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_party.897', ('network.party.font_28',))
        limit = PARTY_LIMIT[mode]
        role = "你是队长" if host else f"队长：{session.nick_of(party['host'])}"
        sub = ui.font(metrics.LAYOUT['network.party.font_15']).render(
            f"{role} · 座位 {session.party_total()}/{limit}"
            f" · 人机 {len(party['bots'])}", True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(sub, sub.get_rect(
            center=(panel.centerx, panel.y + ui.px(66))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_party.904', ('network.party.font_15',))
        head = ui.font(metrics.LAYOUT['network.party.font_13']).render(
            "座位", True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(head, (panel.x + ui.px(44), panel.y + ui.px(90)))
        metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_party.908', ('network.party.font_13',))

        rows = []
        for mid, member in party["members"].items():
            ready = party.get("ready", {}).get(mid, False)
            name = member["nick"]
            if mid == session.my_mid:
                name += "（你）"
            if mid == party["host"]:
                name += " · 队长"
            rows.append((name, "已准备" if ready else "未准备", ready, False))
        for index, _tier in enumerate(party["bots"]):
            rows.append((f"人机{index + 1}", "已准备", True, False))
        while len(rows) < limit:
            rows.append(("— 空位 —", "邀请玩家 / 加入人机", False, True))
        tier_names = RACE_AGENT_TIERS if mode == "race" else BOT_TIERS
        for index, (name, state, ready, empty) in enumerate(rows[:8]):
            row = self._party_row(screen, index)
            if index % 2 == 0:
                pygame.draw.rect(screen, (26, 16, 32), row,
                                 border_radius=ui.px(6))
            colour = (style.C_TEXT_DIM if empty
                      else (style.C_TEXT if ready else style.C_TEXT))
            text = ui.font(metrics.LAYOUT['network.party.font_17'], bold=ready).render(name, True, colour)
            _layout_rect = screen.blit(text, text.get_rect(
                midleft=(row.x + ui.px(14), row.centery)))
            metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_party.932' + ':' + str(index), ('network.party.font_14', 'network.party.font_17'))
            tag = ui.font(metrics.LAYOUT['network.party.font_15'], bold=ready).render(
                state, True,
                (style.C_SUCCESS if ready else style.C_TEXT_DIM))
            _layout_rect = screen.blit(tag, tag.get_rect(
                midright=(row.right - ui.px(14), row.centery)))
            metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_party.937' + ':' + str(index), ('network.party.font_15',))
            bot_index = index - len(party["members"])
            if 0 <= bot_index < len(party["bots"]):
                tier = party["bots"][bot_index]
                tier_text = ui.font(metrics.LAYOUT['network.party.font_14']).render(
                    tier_names[tier], True, style.C_ACCENT)
                _layout_rect = screen.blit(tier_text, tier_text.get_rect(
                    center=(row.right - ui.px(215), row.centery)))
                metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_party.944' + ':' + str(index), ('network.party.font_14',))
                if host:
                    arrows = self._party_bot_arrows(screen, bot_index)
                    for key, label in (
                            (f"bot_tier_{bot_index}_minus", "<"),
                            (f"bot_tier_{bot_index}_plus", ">")):
                        metrics.region(screen, arrows[key], 'game.scene_net.RoomScene._draw_party.951' + ':' + str(index) + ':' + str(key), ('network.party.button_font',))
                        style.draw_button(screen, arrows[key], label,
                                          text_size=ui.px(metrics.LAYOUT['network.party.button_font']))

        buttons = self._party_buttons(screen)
        invite_count = len(party.get("invites", {}))
        ready_now = party.get("ready", {}).get(session.my_mid, False)
        labels = {
            "invite": (f"邀请玩家（{invite_count} 待回应）" if invite_count
                       else "邀请玩家"),
            "bot_minus": "－ 人机",
            "bot": "＋ 人机",
            "close": "解散组队" if host else "退出组队",
        }
        if host:
            action_label = "开始游戏"
            enabled = session.party_all_ready()
        else:
            action_label = "取消准备" if ready_now else "准备"
            enabled = True
        for key, rect in buttons.items():
            if key not in labels:
                continue
            can = host if key in ("invite", "bot_minus", "bot") else True
            draw_net_button(screen, rect, labels[key], enabled=can)
        draw_net_button(screen, buttons["assist"],
                        f"辅助记忆：{'开' if party.get('assist') else '关'}",
                        enabled=host)
        draw_net_button(screen, buttons["action"], action_label,
                        enabled=enabled, primary=True)
        draw_net_button(screen, buttons["close"], labels["close"])

        if mode == "race":
            note = "竞速联机：双方进同一局，翻牌同步；一人掉线时由人机接管"
        elif host:
            note = ("邀请房间里的玩家或加入人机，"
                    "所有人准备后点“开始游戏”")
        else:
            note = "等队长开始游戏（开始后由队长本地开局）"
        text = ui.font(metrics.LAYOUT['network.party.font_14']).render(note, True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(text, text.get_rect(
            center=(panel.centerx, panel.bottom - ui.px(22))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RoomScene._draw_party.990', ('network.party.font_14', 'network.party.font_17'))


# 功能：RpsScene场景及其界面状态。
# 参数：session。
# 返回：类实例。
class RpsScene:
    """划拳 → 公示结果 3 秒 → 公示对局参数 5 秒 → 进游戏。"""

    RESULT_TIME = 3.0
    PARAMS_TIME = 5.0

# 功能：初始化对象状态。
# 参数：session。
# 返回：无。
    def __init__(self, session):
        self.session = session
        self.stage = "choose"          # choose / result / params
        self.timer = 0.0
        self.finished = False
        self.message = "出拳：赢的人第一回合当玩家"

# 功能：功能：三个出拳按钮。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _buttons(self, screen):
        ui = metrics.for_screen(screen)
        bw, bh = ui.px(L["net.rps_btn_w"]), ui.px(L["net.rps_btn_h"])
        gap = ui.px(L["net.rps_btn_gap"])
        total = 3 * bw + 2 * gap
        x0 = ui.W // 2 - total // 2
        y = ui.px(L["net.rps_btn_y"])
        return {choice: pygame.Rect(x0 + index * (bw + gap), y, bw, bh)
                for index, choice in enumerate(RPS_CHOICES)}

# 功能：功能：事件。
# 参数：event。
# 返回：界面动作标识；无动作时为 None。
    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "cancel"
        if self.stage != "choose":
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        for choice, rect in self._buttons(
                display_surface()).items():
            if rect.collidepoint(event.pos):
                self.session.choose_rps(choice)
                return None
        return None

# 功能：功能：推进：选拳 → 平局展示 3 秒 → 回选择；胜者结果 3 秒 → 参数 5 秒。
# 参数：dt。
# 返回：无。
    def update(self, dt):
        self.session.poll()
        if self.stage == "choose":
            if self.session.rps_draw:
                self.stage = "draw"
                self.timer = self.RESULT_TIME
            elif self.session.rps_winner is not None:
                self.stage = "result"
                self.timer = self.RESULT_TIME
            elif self.session.rps_commit and not self.session.peer_commit:
                self.message = f"已锁定，等 {self.session.peer_name()} 出拳…"
            elif self.session.peer_commit and not self.session.rps_commit:
                self.message = (f"{self.session.peer_name()} 已锁定，"
                                "轮到你出拳…")
            elif not self.session.rps_commit and not self.session.peer_commit:
                self.message = "出拳：赢的人第一回合当玩家"
            else:
                self.message = "等待对手揭示…"
            return
        self.timer -= dt
        if self.timer > 0:
            return
        if self.stage == "draw":
            self.session.rps_draw = False
            self.stage = "choose"
            self.message = "平局，重新出拳"
        elif self.stage == "result":
            self.stage = "params"
            self.timer = self.PARAMS_TIME
        else:
            self.finished = True

# 功能：功能：绘制。
# 参数：screen。
# 返回：无。
    def draw(self, screen):
        ui = metrics.for_screen(screen)
        style.draw_intro_bg(screen, ui.W, ui.H)
        if self.stage == "choose":
            self._draw_choose(screen, ui)
        elif self.stage == "draw":
            self._draw_draw(screen, ui)
        elif self.stage == "result":
            self._draw_result(screen, ui)
        else:
            self._draw_params(screen, ui)

# 功能：绘制choose相关数据或界面。
# 参数：screen、ui。
# 返回：无。
    def _draw_choose(self, screen, ui):
        title = ui.font(metrics.LAYOUT['network.choose.font_52'], bold=True).render(
            "划拳定先手", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(ui.W // 2, ui.px(L["net.title_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_choose.1082', ('net.title_y', 'network.choose.font_52'))
        locked = self.session.rps_commit
        for choice, rect in self._buttons(screen).items():
            metrics.region(screen, rect, 'game.scene_net.RpsScene._draw_choose.1086', ('net.rps_btn_gap', 'net.rps_btn_h', 'net.rps_btn_w', 'net.rps_btn_y'))
            draw_net_button(screen, rect, RPS_LABELS[choice],
                            enabled=not locked, primary=not locked)
        mine = RPS_NAMES.get(self.session.rps_choice, "…")
        theirs = ("已锁定" if self.session.peer_commit
                  else RPS_NAMES.get(self.session.peer_rps, "…"))
        text = ui.font(metrics.LAYOUT['network.choose.font_22'], bold=True).render(
            f"{self.session.my_name()}：{mine}    "
            f"{self.session.peer_name()}：{theirs}", True, style.C_TEXT)
        _layout_rect = screen.blit(text, text.get_rect(
            center=(ui.W // 2, ui.px(L["net.rps_info_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_choose.1094', ('net.rps_info_y', 'network.choose.font_22'))
        message = ui.font(metrics.LAYOUT['network.choose.font_20']).render(self.message, True, style.C_ACCENT)
        _layout_rect = screen.blit(message, message.get_rect(
            center=(ui.W // 2, ui.px(L["net.status_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_choose.1097', ('net.status_y', 'network.choose.font_20'))
        hint = ui.font(metrics.LAYOUT['network.choose.font_16']).render(
            "双方均锁定出拳后判定输赢。",
            True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(hint, hint.get_rect(
            center=(ui.W // 2, ui.H - ui.px(L["net.hint_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_choose.1102', ('net.hint_y', 'network.choose.font_16'))

# 功能：功能：平局结算页：展示双方出的拳，3 秒后回到选择。
# 参数：screen、ui。
# 返回：无。
    def _draw_draw(self, screen, ui):
        title = ui.font(metrics.LAYOUT['network.draw.font_56'], bold=True).render(
            "平局！", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(ui.W // 2, ui.px(L["net.title_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_draw.1109', ('net.title_y', 'network.draw.font_56'))
        mine_choice, peer_choice = self.session.last_draw or (None, None)
        mine = RPS_NAMES.get(mine_choice, "…")
        theirs = RPS_NAMES.get(peer_choice, "…")
        text = ui.font(metrics.LAYOUT['network.draw.font_34'], bold=True).render(
            f"{self.session.my_name()}：{mine}    "
            f"{self.session.peer_name()}：{theirs}", True, style.C_TEXT)
        _layout_rect = screen.blit(text, text.get_rect(
            center=(ui.W // 2, ui.H // 2)))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_draw.1117', ('network.draw.font_34',))
        note = ui.font(metrics.LAYOUT['network.draw.font_22']).render(
            "双方出拳相同，重新出拳", True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(note, note.get_rect(
            center=(ui.W // 2, ui.H // 2 + ui.px(60))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_draw.1121', ('network.draw.font_22',))
        count = ui.font(metrics.LAYOUT['network.draw.font_18']).render(
            f"{max(1, int(self.timer) + 1)} 秒后回到选择界面",
            True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(count, count.get_rect(
            center=(ui.W // 2, ui.H - ui.px(80))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_draw.1126', ('network.draw.font_18',))

# 功能：绘制result相关数据或界面。
# 参数：screen、ui。
# 返回：无。
    def _draw_result(self, screen, ui):
        winner = self.session.rps_winner
        title = ui.font(metrics.LAYOUT['network.result.font_56'], bold=True).render(
            "你赢了划拳！" if winner == "me"
            else f"{self.session.peer_name()} 赢了划拳", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(ui.W // 2, ui.px(L["net.title_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_result.1134', ('net.title_y', 'network.result.font_56'))
        mine = RPS_NAMES.get(self.session.rps_choice, "…")
        theirs = RPS_NAMES.get(self.session.peer_rps, "…")
        text = ui.font(metrics.LAYOUT['network.result.font_34'], bold=True).render(
            f"{self.session.my_name()}：{mine}    "
            f"{self.session.peer_name()}：{theirs}", True, style.C_TEXT)
        _layout_rect = screen.blit(text, text.get_rect(
            center=(ui.W // 2, ui.H // 2)))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_result.1141', ('network.result.font_34',))
        player = (self.session.my_name() if winner == "me"
                  else self.session.peer_name())
        note = ui.font(metrics.LAYOUT['network.result.font_22']).render(
            f"{player} 第一回合当玩家", True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(note, note.get_rect(
            center=(ui.W // 2, ui.H // 2 + ui.px(60))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_result.1147', ('network.result.font_22',))
        count = ui.font(metrics.LAYOUT['network.result.font_18']).render(
            f"{max(1, int(self.timer) + 1)} 秒后公示对局参数",
            True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(count, count.get_rect(
            center=(ui.W // 2, ui.H - ui.px(80))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_result.1152', ('network.result.font_18',))

# 功能：绘制params相关数据或界面。
# 参数：screen、ui。
# 返回：无。
    def _draw_params(self, screen, ui):
        settings = self.session.settings or {}
        winner = self.session.rps_winner
        title = ui.font(metrics.LAYOUT['network.params.font_48'], bold=True).render(
            "对局参数", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(ui.W // 2, ui.px(L["net.title_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_params.1160', ('net.title_y', 'network.params.font_48'))
        panel = pygame.Rect(0, 0, ui.px(L["net.dialog_w"]),
                            ui.px(L["net.params_h"]))
        panel.center = (ui.W // 2, ui.px(L["net.room_panel_y"]))
        metrics.region(screen, panel, 'game.scene_net.RpsScene._draw_params.1165', ('net.dialog_w', 'net.params_h', 'net.room_panel_y'))
        style.draw_panel(screen, panel, radius=ui.px(18))
        mode = ("完全配对" if settings.get("mode") == "full"
                else "单次配对")
        rows = (
            ("配对方式", mode),
            ("卡牌对数", f"{settings.get('n', '?')} 对"),
            ("观察时间", f"{settings.get('obs_time', 0):g} 秒"),
            ("观察模式", "严格" if settings.get("strict") else "标准"),
            ("反应时间", f"{settings.get('reaction', 0):g} 秒"),
            ("先手", (self.session.my_name() if winner == "me"
                      else self.session.peer_name()) + " 当玩家"),
        )
        y = panel.top + ui.px(44)
        for label, value in rows:
            text = ui.font(metrics.LAYOUT['network.params.font_21']).render(label, True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(text, text.get_rect(
                midleft=(panel.left + ui.px(56), y)))
            metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_params.1180' + ':' + str(label), ('net.dialog_w', 'net.params_h', 'net.result_row_step', 'net.room_panel_y', 'network.params.font_21'))
            number = ui.font(metrics.LAYOUT['network.params.font_23'], bold=True).render(
                value, True, style.C_ACCENT)
            _layout_rect = screen.blit(number, number.get_rect(
                midright=(panel.right - ui.px(56), y)))
            metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_params.1184' + ':' + str(label), ('net.dialog_w', 'net.params_h', 'net.result_row_step', 'net.room_panel_y', 'network.params.font_23'))
            y += ui.px(L["net.result_row_step"])
        count = ui.font(metrics.LAYOUT['network.params.font_18']).render(
            f"{max(1, int(self.timer) + 1)} 秒后开始",
            True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(count, count.get_rect(
            center=(ui.W // 2, panel.bottom + ui.px(36))))
        metrics.region(screen, _layout_rect, 'game.scene_net.RpsScene._draw_params.1190', ('net.dialog_w', 'net.params_h', 'net.room_panel_y', 'network.params.font_18'))


# 功能：ResultScene场景及其界面状态。
# 参数：session。
# 返回：类实例。
class ResultScene:
    """两回合打完：比回合、再比用时；自动回房间。"""

    AUTO_BACK = 6.0

# 功能：初始化对象状态。
# 参数：session。
# 返回：无。
    def __init__(self, session):
        self.session = session
        self.verdict = session.verdict() or {}
        self.timer = self.AUTO_BACK

# 功能：功能：返回按钮。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _back_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["net.cancel_w"]),
                           ui.px(L["net.cancel_h"]))
        rect.center = (ui.W // 2, ui.H - ui.px(L["net.cancel_y"]))
        return rect

# 功能：处理event相关数据或界面。
# 参数：event。
# 返回：界面动作标识；无动作时为 None。
    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "back"
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        if self._back_rect(
                display_surface()).collidepoint(event.pos):
            return "back"
        return None

# 功能：功能：倒计时自动回房间。
# 参数：dt。
# 返回：无。
    def update(self, dt):
        self.timer -= dt
        if self.timer <= 0:
            self.timer = 0.0
            return "back"
        return None

# 功能：绘制draw相关数据或界面。
# 参数：screen。
# 返回：无。
    def draw(self, screen):
        ui = metrics.for_screen(screen)
        style.draw_intro_bg(screen, ui.W, ui.H)
        winner = self.verdict.get("winner")
        headline = {"me": "你赢了！", "peer": "你输了",
                    "draw": "平局"}.get(winner, "比赛结束")
        title = ui.font(metrics.LAYOUT['network.draw.font_56'], bold=True).render(
            headline, True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(ui.W // 2, ui.px(L["net.title_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_net.ResultScene.draw.1238', ('net.title_y', 'network.draw.font_56'))
        panel = pygame.Rect(0, 0, ui.px(L["net.dialog_w"]),
                            ui.px(L["net.dialog_h"]))
        panel.center = (ui.W // 2, ui.px(L["net.room_panel_y"]))
        metrics.region(screen, panel, 'game.scene_net.ResultScene.draw.1243', ('net.dialog_h', 'net.dialog_w', 'net.room_panel_y'))
        style.draw_panel(screen, panel, radius=ui.px(18))
        mine = self.verdict.get("mine") or {}
        theirs = self.verdict.get("theirs") or {}
        forfeit = getattr(self.session, "forfeit_by", None)
        if forfeit:
            rows = (
                (f"{self.session.my_name()}（当玩家）", "—"),
                (f"{self.session.peer_name()}（当玩家）", "认负"),
            )
        else:
            rows = (
                (f"{self.session.my_name()}（当玩家）",
                 f"{mine.get('turns', '?')} 回合 · "
                 f"{mine.get('time') or 0:.1f} 秒"),
                (f"{self.session.peer_name()}（当玩家）",
                 f"{theirs.get('turns', '?')} 回合 · "
                 f"{theirs.get('time') or 0:.1f} 秒"),
            )
        y = panel.top + ui.px(70)
        for label, value in rows:
            text = ui.font(metrics.LAYOUT['network.draw.font_22']).render(label, True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(text, text.get_rect(
                midleft=(panel.left + ui.px(60), y)))
            metrics.region(screen, _layout_rect, 'game.scene_net.ResultScene.draw.1264' + ':' + str(label), ('net.dialog_h', 'net.dialog_w', 'net.result_row_step', 'net.room_panel_y', 'network.draw.font_22'))
            number = ui.font(metrics.LAYOUT['network.draw.font_24'], bold=True).render(
                value, True, style.C_ACCENT)
            _layout_rect = screen.blit(number, number.get_rect(
                midright=(panel.right - ui.px(60), y)))
            metrics.region(screen, _layout_rect, 'game.scene_net.ResultScene.draw.1268' + ':' + str(label), ('net.dialog_h', 'net.dialog_w', 'net.result_row_step', 'net.room_panel_y', 'network.draw.font_24'))
            y += ui.px(L["net.result_row_step"])
        note = ui.font(metrics.LAYOUT['network.draw.font_16']).render(
            (f"对手 {forfeit} 认负，本场判你获胜。"
             if forfeit else
             "判定顺序：当玩家所用回合少者胜，回合一样再比用时。"),
            True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(note, note.get_rect(
            center=(ui.W // 2, panel.bottom - ui.px(36))))
        metrics.region(screen, _layout_rect, 'game.scene_net.ResultScene.draw.1276', ('net.dialog_h', 'net.dialog_w', 'net.room_panel_y', 'network.draw.font_16'))
        count = ui.font(metrics.LAYOUT['network.draw.font_17']).render(
            f"{max(1, int(self.timer) + 1)} 秒后回房间",
            True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(count, count.get_rect(
            center=(ui.W // 2, panel.bottom + ui.px(34))))
        metrics.region(screen, _layout_rect, 'game.scene_net.ResultScene.draw.1281', ('net.dialog_h', 'net.dialog_w', 'net.room_panel_y', 'network.draw.font_17'))
        metrics.region(screen, self._back_rect(screen), 'game.scene_net.ResultScene.draw.1283', ('net.cancel_h', 'net.cancel_w', 'net.cancel_y', 'network.draw.button_font'))
        style.draw_button(screen, self._back_rect(screen), "回房间",
                          text_size=ui.px(metrics.LAYOUT['network.draw.button_font']))
