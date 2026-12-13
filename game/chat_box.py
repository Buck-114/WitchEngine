"""联机聊天框。

两种形态：

* 大厅（``pinned=True``）：左侧常驻一个聊天面板，消息和输入框一直显示，
  输入框宽度和聊天面板一致；
* 对局 / 其它页面：MC 风格左下角消息流，按 ``T`` 唤出输入框，消息几秒后淡出。

快捷文字已经删掉，只保留一个「表情」按钮；点它或按 ``E`` 打开表情包占位面板。
消息和输入框都按面板宽度自动换行，输入框会随行数向上长高。
"""
import time

import pygame
from game.presentation import display_surface
from game import metrics, style

L = metrics.LAYOUT

# 表情包占位（后面换成图片 / 表情素材时只动这个列表）。
EMOJIS = ("（笑）", "（赞）", "（惊）", "（叹）",
          "（哭）", "（怒）", "（汗）", "（晕）")

CHAT_TEXT_LIMIT = 60
CHAT_TOGGLE_KEY = pygame.K_t
EMOJI_KEY = pygame.K_e

FADE_AFTER = 6.0         # 不输入时，消息完整显示多久（秒）
FADE_TIME = 3.0          # 之后用多久淡出
MAX_INPUT_LINES = 4      # 输入框最多显示几行，再多就显示最后几行


# 功能：管理大厅常驻或对局浮动聊天框。
# 参数：session 联机会话；pinned 是否常驻。
# 返回：ChatBox 实例。
class ChatBox:
    """聊天框：消息流 + 输入行 + 一个表情按钮。"""

    # 功能：初始化聊天输入和表情选择状态。
    # 参数：session 联机会话；pinned 是否常驻。
    # 返回：无。
    def __init__(self, session, pinned=False):
        self.session = session
        self.pinned = pinned
        self.active = False
        self.emoji_picker = False
        self.text = ""
        self.composing = ""
        self._skip_toggle_text = False
        self._opened_at = 0.0

    # ---------- 输入状态 ----------
    # 功能：开始文字输入并定位输入法候选区域。
    # 参数：无。
    # 返回：无。
    def begin(self):
        self.active = True
        self.emoji_picker = False
        self.text = ""
        self.composing = ""
        self._skip_toggle_text = True
        self._opened_at = time.monotonic()
        try:
            pygame.key.start_text_input()
            pygame.key.set_text_input_rect(
                self._input_rect(display_surface()))
        except (AttributeError, pygame.error):
            pass

    # 功能：结束输入并清空文字和组字状态。
    # 参数：无。
    # 返回：无。
    def end(self):
        self.active = False
        self.emoji_picker = False
        self.text = ""
        self.composing = ""
        try:
            pygame.key.stop_text_input()
        except (AttributeError, pygame.error):
            pass

    # ---------- 自动换行 ----------
    @staticmethod
    # 功能：按像素宽度换行，英文优先在空格处分行。
    # 参数：text 文本；font 字体；width 最大宽度。
    # 返回：文本行列表，空文本返回一个空行。
    def _wrap_text(text, font, width):
        text = str(text or "")
        if not text:
            return [""]
        width = max(1, width)
        lines = []
        current = ""
        for char in text:
            if char == "\n":
                lines.append(current)
                current = ""
                continue
            trial = current + char
            if not current or font.size(trial)[0] <= width:
                current = trial
                continue
            # 英文尽量在空格处断行，中文按字断。
            cut = current.rfind(" ")
            if 0 < cut < len(current) - 1:
                lines.append(current[:cut])
                current = current[cut + 1:] + char
            else:
                lines.append(current)
                current = char
        lines.append(current)
        return lines or [""]

    @staticmethod
    # 功能：拆分昵称和消息，首行保留昵称前缀。
    # 参数：nickname 昵称；text 正文；font 字体；width 最大宽度。
    # 返回：前缀与正文元组列表，续行前缀为空。
    def _message_lines(nickname, text, font, width):
        prefix = f"{nickname}: "
        prefix_width = font.size(prefix)[0]
        first_width = max(1, width - prefix_width)
        body = str(text or "")
        cut = 0
        acc = ""
        for index, char in enumerate(body):
            trial = acc + char
            if font.size(trial)[0] <= first_width:
                acc = trial
                cut = index + 1
            else:
                break
        lines = [(prefix, body[:cut])]
        rest = body[cut:]
        for line in ChatBox._wrap_text(rest, font, width):
            lines.append(("", line))
        return lines

    # ---------- 几何 ----------
    # 功能：计算输入框内部的可用文字宽度。
    # 参数：screen 参考屏幕。
    # 返回：像素宽度。
    def _input_text_width(self, screen):
        ui = metrics.for_screen(screen)
        if self.pinned:
            panel = self._panel_rect(screen)
            return panel.width - 2 * ui.px(L["chat.panel_pad"]) - ui.px(20)
        return ui.px(L["chat.width"]) - ui.px(20)

    # 功能：生成含组字或占位提示的输入显示行。
    # 参数：screen 参考屏幕。
    # 返回：最多 MAX_INPUT_LINES 行的末尾文本列表。
    def _input_lines(self, screen):
        ui = metrics.for_screen(screen)
        font = ui.font(metrics.LAYOUT['chat._input_lines.font_21'])
        text = self.text
        if self.composing:
            text += self.composing
        if not text:
            text = "按 T 或点击输入…"
        lines = self._wrap_text(text, font, self._input_text_width(screen))
        if len(lines) > MAX_INPUT_LINES:
            lines = lines[-MAX_INPUT_LINES:]
        return lines

    # 功能：根据显示行数计算输入框高度和底部。
    # 参数：screen 参考屏幕。
    # 返回：底部坐标、高度、行高元组。
    def _input_metrics(self, screen):
        ui = metrics.for_screen(screen)
        font = ui.font(metrics.LAYOUT['chat._input_metrics.font_21'])
        line_height = font.get_height() + ui.px(3)
        lines = self._input_lines(screen)
        height = max(ui.px(L["chat.input_h"]),
                     len(lines) * line_height + ui.px(16))
        if self.pinned:
            panel = self._panel_rect(screen)
            bottom = panel.bottom - ui.px(L["chat.panel_pad"])
        else:
            bottom = ui.px(L["chat.input_y"]) + ui.px(L["chat.input_h"]) // 2
        return bottom, height, line_height

    # 功能：计算大厅常驻聊天面板区域。
    # 参数：screen 参考屏幕。
    # 返回：面板矩形。
    def _panel_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(ui.px(L["chat.x"]),
                           ui.px(L["chat.panel_y"]),
                           ui.px(L["chat.width"]),
                           ui.px(L["chat.panel_h"]))
        return rect

    # 功能：计算大厅面板内或对局左下方的输入区域。
    # 参数：screen 参考屏幕。
    # 返回：随文本行数增高的输入框矩形。
    def _input_rect(self, screen):
        ui = metrics.for_screen(screen)
        bottom, height, _line_height = self._input_metrics(screen)
        if self.pinned:
            panel = self._panel_rect(screen)
            pad = ui.px(L["chat.panel_pad"])
            rect = pygame.Rect(panel.x + pad, bottom - height,
                               panel.width - 2 * pad, height)
            return rect
        rect = pygame.Rect(0, 0, ui.px(L["chat.width"]), height)
        rect.bottom = bottom
        rect.left = ui.px(L["chat.x"])
        return rect

    # 功能：计算表情按钮位置与尺寸。
    # 参数：screen 参考屏幕。
    # 返回：按钮矩形。
    def _emoji_button_rect(self, screen):
        ui = metrics.for_screen(screen)
        width = ui.px(L["chat.emoji_w"])
        height = ui.px(L["chat.emoji_h"])
        if self.pinned:
            panel = self._panel_rect(screen)
            pad = ui.px(L["chat.panel_pad"])
            rect = pygame.Rect(0, 0, width, height)
            rect.right = panel.right - pad
            rect.bottom = self._input_rect(screen).top - ui.px(8)
            return rect
        return pygame.Rect(ui.px(L["chat.x"]), ui.px(L["chat.row_y"]),
                           width, height)

    # 功能：按四列计算表情面板区域。
    # 参数：screen 参考屏幕。
    # 返回：表情面板矩形。
    def _emoji_panel_rect(self, screen):
        ui = metrics.for_screen(screen)
        cell_w = ui.px(L["chat.emoji_cell_w"])
        cell_h = ui.px(L["chat.emoji_cell_h"])
        gap = ui.px(6)
        columns = 4
        rows = (len(EMOJIS) + columns - 1) // columns
        width = columns * cell_w + (columns - 1) * gap
        height = rows * cell_h + (rows - 1) * gap
        button = self._emoji_button_rect(screen)
        rect = pygame.Rect(0, 0, width, height)
        if self.pinned:
            rect.right = button.right
        else:
            rect.left = ui.px(L["chat.x"])
        rect.bottom = button.top - ui.px(6)
        return rect

    # 功能：计算各表情选项的点击区域。
    # 参数：screen 参考屏幕。
    # 返回：矩形与表情文本元组列表。
    def _emoji_rects(self, screen):
        ui = metrics.for_screen(screen)
        panel = self._emoji_panel_rect(screen)
        cell_w = ui.px(L["chat.emoji_cell_w"])
        cell_h = ui.px(L["chat.emoji_cell_h"])
        gap = ui.px(6)
        out = []
        for index, text in enumerate(EMOJIS):
            row, column = divmod(index, 4)
            rect = pygame.Rect(panel.x + column * (cell_w + gap),
                               panel.y + row * (cell_h + gap),
                               cell_w, cell_h)
            out.append((rect, text))
        return out

    # ---------- 事件 ----------
    # 功能：根据聊天状态分派输入和表情事件。
    # 参数：event Pygame 事件。
    # 返回：事件是否被聊天框消费。
    def handle_event(self, event):
        screen = display_surface()
        if self.emoji_picker:
            return self._handle_picker(event, screen)
        if self.active:
            return self._handle_active(event, screen)
        if event.type == pygame.KEYDOWN and event.key == CHAT_TOGGLE_KEY:
            self.begin()
            return True
        if event.type == pygame.KEYDOWN and event.key == EMOJI_KEY:
            self.emoji_picker = True
            return True
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return False
        if self._emoji_button_rect(screen).collidepoint(event.pos):
            self.emoji_picker = True
            return True
        if self._input_rect(screen).collidepoint(event.pos):
            self.begin()
            return True
        return False

    # 功能：处理组字、编辑、发送及失焦。
    # 参数：event Pygame 事件；screen 参考屏幕。
    # 返回：事件是否被消费，点击外部结束输入时为 False。
    def _handle_active(self, event, screen):
        if event.type == pygame.TEXTEDITING:
            self.composing = event.text or ""
            return True
        if event.type == pygame.TEXTINPUT:
            typed = "".join(char for char in (event.text or "")
                            if char.isprintable())
            # 按 T 唤出输入框时，SDL 可能把同一次按键的 TEXTINPUT 也送进来。
            if (self._skip_toggle_text and not self.text
                    and typed.lower() == "t"
                    and time.monotonic() - self._opened_at < 0.25):
                self._skip_toggle_text = False
                return True
            self._skip_toggle_text = False
            room = max(0, CHAT_TEXT_LIMIT - len(self.text))
            self.text += typed[:room]
            self.composing = ""
            return True
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if self.text.strip():
                    self.session.send_chat(self.text)
                self.end()
                return True
            if event.key == pygame.K_ESCAPE:
                self.end()
                return True
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
                return True
            return True
        if event.type == pygame.MOUSEBUTTONDOWN:
            if self._emoji_button_rect(screen).collidepoint(event.pos):
                self.emoji_picker = True
                return True
            if self._input_rect(screen).collidepoint(event.pos):
                return True
            self.end()
            return False
        return True

    # 功能：处理表情选择发送及面板关闭。
    # 参数：event Pygame 事件；screen 参考屏幕。
    # 返回：True，面板开启时消费所有事件。
    def _handle_picker(self, event, screen):
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_ESCAPE, EMOJI_KEY):
                self.emoji_picker = False
            return True
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return True
        for rect, text in self._emoji_rects(screen):
            if rect.collidepoint(event.pos):
                self.session.send_chat(text)
                self.end()
                return True
        if self._emoji_button_rect(screen).collidepoint(event.pos):
            self.emoji_picker = False
            return True
        self.emoji_picker = False
        return True

    # ---------- 绘制 ----------
    # 功能：按常驻、输入或淡出状态绘制聊天区。
    # 参数：screen 目标画面。
    # 返回：无。
    def draw(self, screen):
        if self.session is None:
            return
        ui = metrics.for_screen(screen)
        lines = list(zip(self.session.chat, self.session.chat_times))
        if self.pinned:
            self._draw_pinned(screen, ui, lines)
            return
        if self.active:
            self._draw_active(screen, ui, lines)
            return
        self._draw_fading(screen, ui, lines)

    # 功能：绘制大厅标题、最近消息、表情按钮和输入框。
    # 参数：screen 目标画面；ui 缩放配置；lines 消息及时间戳列表。
    # 返回：无。
    def _draw_pinned(self, screen, ui, lines):
        panel = self._panel_rect(screen)
        metrics.region(screen, panel, 'game.chat_box.ChatBox._draw_pinned.343', ('chat.panel_h', 'chat.panel_y', 'chat.width', 'chat.x'))
        style.draw_panel(screen, panel, radius=ui.px(14))
        pad = ui.px(L["chat.panel_pad"])
        title = ui.font(metrics.LAYOUT['chat.pinned.font_18'], bold=True).render("聊天室", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, (panel.x + pad, panel.y + ui.px(8)))
        metrics.region(screen, _layout_rect, 'game.chat_box.ChatBox._draw_pinned.346', ('chat.panel_h', 'chat.panel_pad', 'chat.panel_y', 'chat.pinned.font_18', 'chat.width', 'chat.x'))
        count = max(1, int(L["chat.log_lines"]))
        shown = [line for line, _stamp in lines[-count:]]
        bottom = self._emoji_button_rect(screen).top - ui.px(10)
        if shown:
            self._draw_lines(screen, ui, shown, bottom, alpha=255,
                             left=panel.x + pad,
                             limit=panel.width - 2 * pad,
                             top=panel.y + ui.px(34))
        else:
            empty = ui.font(metrics.LAYOUT['chat.pinned.font_16']).render(
                "暂无最近消息", True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(empty, (panel.x + pad, panel.y + ui.px(42)))
            metrics.region(screen, _layout_rect, 'game.chat_box.ChatBox._draw_pinned.358', ('chat.panel_h', 'chat.panel_pad', 'chat.panel_y', 'chat.pinned.font_16', 'chat.width', 'chat.x'))
        self._draw_emoji_button(screen, ui)
        self._draw_input(screen, ui)
        if self.emoji_picker:
            self._draw_emoji_picker(screen, ui)

    # 功能：绘制对局输入态的浮动消息和输入控件。
    # 参数：screen 目标画面；ui 缩放配置；lines 消息及时间戳列表。
    # 返回：无。
    def _draw_active(self, screen, ui, lines):
        count = max(1, int(L["chat.log_lines"]))
        shown = [line for line, _stamp in lines[-count:]]
        button = self._emoji_button_rect(screen)
        self._draw_lines(screen, ui, shown, button.top - ui.px(10),
                         alpha=255, left=ui.px(L["chat.x"]),
                         limit=ui.px(L["chat.width"]))
        self._draw_emoji_button(screen, ui)
        self._draw_input(screen, ui)
        if self.emoji_picker:
            self._draw_emoji_picker(screen, ui)

    # 功能：按消息年龄绘制逐渐淡出的消息流。
    # 参数：screen 目标画面；ui 缩放配置；lines 消息及时间戳列表。
    # 返回：无。
    def _draw_fading(self, screen, ui, lines):
        now = time.monotonic()
        fade_after = float(L.get("chat.fade_after", FADE_AFTER))
        fade_time = max(0.1, float(L.get("chat.fade_time", FADE_TIME)))
        visible = []
        for line, stamp in lines[-max(1, int(L["chat.log_lines"])):]:
            age = now - stamp
            if age <= fade_after:
                visible.append((line, 255))
            elif age <= fade_after + fade_time:
                ratio = 1.0 - (age - fade_after) / fade_time
                visible.append((line, int(255 * max(0.0, ratio))))
        if not visible:
            return
        self._draw_lines(screen, ui, visible, ui.px(L["chat.log_y"]),
                         alpha=None, left=ui.px(L["chat.x"]),
                         limit=ui.px(L["chat.width"]))

    # 功能：绘制自动换行的输入框并更新输入法位置。
    # 参数：screen 目标画面；ui 缩放配置。
    # 返回：无。
    def _draw_input(self, screen, ui):
        rect = self._input_rect(screen)
        metrics.region(screen, rect, 'game.chat_box.ChatBox._draw_input.399', ('chat._input_lines.font_21', 'chat._input_metrics.font_21', 'chat.input.font_18', 'chat.input_h', 'chat.input_y', 'chat.panel_h', 'chat.panel_pad', 'chat.panel_y', 'chat.width', 'chat.x'))
        pygame.draw.rect(screen, (16, 10, 22), rect,
                         border_radius=ui.px(7))
        edge = style.C_ACCENT if self.active else style.C_BTN_SEC_EDG
        metrics.region(screen, rect, 'game.chat_box.ChatBox._draw_input.402', ('chat._input_lines.font_21', 'chat._input_metrics.font_21', 'chat.input.font_18', 'chat.input_h', 'chat.input_y', 'chat.panel_h', 'chat.panel_pad', 'chat.panel_y', 'chat.width', 'chat.x'))
        pygame.draw.rect(screen, edge, rect, ui.px(2),
                         border_radius=ui.px(7))
        font_in = ui.font(metrics.LAYOUT['chat.input.font_18'])
        lines = self._input_lines(screen)
        _bottom, _height, line_height = self._input_metrics(screen)
        pad_v = ui.px(8)
        left = rect.x + ui.px(10)
        y = rect.top + pad_v + font_in.get_height() // 2
        for index, line in enumerate(lines):
            is_placeholder = (not self.text and not self.composing)
            colour = style.C_TEXT_DIM if is_placeholder else style.C_TEXT
            text = font_in.render(line, True, colour)
            _layout_rect = screen.blit(text, text.get_rect(midleft=(left, y)))
            metrics.region(screen, _layout_rect, 'game.chat_box.ChatBox._draw_input.414' + ':' + str(index), ('chat._input_lines.font_21', 'chat._input_metrics.font_21', 'chat.input.font_18', 'chat.input_h', 'chat.input_y', 'chat.panel_h', 'chat.panel_pad', 'chat.panel_y', 'chat.width', 'chat.x'))
            y += line_height
        if self.active:
            try:
                pygame.key.set_text_input_rect(rect)
            except (AttributeError, pygame.error):
                pass

    # 功能：绘制表情入口按钮。
    # 参数：screen 目标画面；ui 缩放配置。
    # 返回：无。
    def _draw_emoji_button(self, screen, ui):
        rect = self._emoji_button_rect(screen)
        plate = pygame.Surface(rect.size, pygame.SRCALPHA)
        plate.fill((14, 9, 20, 220))
        _layout_rect = screen.blit(plate, rect.topleft)
        metrics.region(screen, _layout_rect, 'game.chat_box.ChatBox._draw_emoji_button.427', ('chat._input_lines.font_21', 'chat._input_metrics.font_21', 'chat.emoji_h', 'chat.emoji_w', 'chat.input_h', 'chat.input_y', 'chat.panel_h', 'chat.panel_pad', 'chat.panel_y', 'chat.row_y', 'chat.width', 'chat.x'))
        metrics.region(screen, rect, 'game.chat_box.ChatBox._draw_emoji_button.428', ('chat._input_lines.font_21', 'chat._input_metrics.font_21', 'chat.emoji_h', 'chat.emoji_w', 'chat.input_h', 'chat.input_y', 'chat.panel_h', 'chat.panel_pad', 'chat.panel_y', 'chat.row_y', 'chat.width', 'chat.x'))
        pygame.draw.rect(screen, (150, 106, 58), rect, 1,
                         border_radius=ui.px(6))
        label = ui.font(metrics.LAYOUT['chat.emoji_button.font_15'], bold=True).render(
            "表情 E", True, style.C_ACCENT)
        _layout_rect = screen.blit(label, label.get_rect(center=rect.center))
        metrics.region(screen, _layout_rect, 'game.chat_box.ChatBox._draw_emoji_button.432', ('chat._input_lines.font_21', 'chat._input_metrics.font_21', 'chat.emoji_button.font_15', 'chat.emoji_h', 'chat.emoji_w', 'chat.input_h', 'chat.input_y', 'chat.panel_h', 'chat.panel_pad', 'chat.panel_y', 'chat.row_y', 'chat.width', 'chat.x'))

    # 功能：绘制表情占位面板及选项。
    # 参数：screen 目标画面；ui 缩放配置。
    # 返回：无。
    def _draw_emoji_picker(self, screen, ui):
        panel = self._emoji_panel_rect(screen)
        metrics.region(screen, panel, 'game.chat_box.ChatBox._draw_emoji_picker.437', ('chat._input_lines.font_21', 'chat._input_metrics.font_21', 'chat.emoji_cell_h', 'chat.emoji_cell_w', 'chat.emoji_h', 'chat.emoji_w', 'chat.input_h', 'chat.input_y', 'chat.panel_h', 'chat.panel_pad', 'chat.panel_y', 'chat.row_y', 'chat.width', 'chat.x'))
        style.draw_panel(screen, panel, radius=ui.px(10))
        for rect, text in self._emoji_rects(screen):
            metrics.region(screen, rect, 'game.chat_box.ChatBox._draw_emoji_picker.439', ('chat._input_lines.font_21', 'chat._input_metrics.font_21', 'chat.emoji_cell_h', 'chat.emoji_cell_w', 'chat.emoji_h', 'chat.emoji_picker.button_font', 'chat.emoji_w', 'chat.input_h', 'chat.input_y', 'chat.panel_h', 'chat.panel_pad', 'chat.panel_y', 'chat.row_y', 'chat.width', 'chat.x'))
            style.draw_button(screen, rect, text, text_size=ui.px(metrics.LAYOUT['chat.emoji_picker.button_font']))

    # 功能：从下往上绘制自动换行的消息及背景。
    # 参数：screen 目标画面；ui 缩放配置；lines 消息；bottom 底部；alpha 透明度，None 表示逐条提供；left/limit 起点及宽度；top 可选顶部裁剪线。
    # 返回：无。
    def _draw_lines(self, screen, ui, lines, bottom, alpha=255,
                    left=None, limit=None, top=None):
        if left is None:
            left = ui.px(L["chat.x"])
        if limit is None:
            limit = ui.px(L["chat.width"])
        font = ui.font(metrics.LAYOUT['chat.lines.font_20'])
        step = max(ui.px(L["chat.log_step"]), font.get_height() + ui.px(4))
        y = bottom
        for item in reversed(lines):
            if alpha is None:
                (nickname, text), line_alpha = item
            else:
                nickname, text = item
                line_alpha = alpha
            if line_alpha <= 0:
                continue
            layout = self._message_lines(nickname, text, font, limit)
            block_height = len(layout) * step
            block_top = y - block_height
            for index, (prefix, body) in enumerate(layout):
                line_top = block_top + index * step
                if top is not None and line_top + step < top:
                    continue
                head = font.render(prefix, True, style.C_ACCENT) if prefix \
                    else None
                rendered = font.render(body, True, style.C_TEXT)
                head_width = head.get_width() if head else 0
                width = head_width + rendered.get_width()
                if head is not None:
                    head.set_alpha(line_alpha)
                rendered.set_alpha(line_alpha)
                plate = pygame.Surface(
                    (max(1, width + ui.px(14)), step + ui.px(2)),
                    pygame.SRCALPHA)
                plate.fill((0, 0, 0, int(125 * line_alpha / 255)))
                text_y = line_top + (step - font.get_height()) // 2
                _layout_rect = screen.blit(plate, (left - ui.px(7), line_top + ui.px(1)))
                metrics.region(screen, _layout_rect, 'game.chat_box.ChatBox._draw_lines.481' + ':' + str(index), ('chat.lines.font_20', 'chat.log_step', 'chat.width', 'chat.x'))
                if head is not None:
                    _layout_rect = screen.blit(head, (left, text_y))
                    metrics.region(screen, _layout_rect, 'game.chat_box.ChatBox._draw_lines.483' + ':' + str(index), ('chat.lines.font_20', 'chat.log_step', 'chat.width', 'chat.x'))
                _layout_rect = screen.blit(rendered, (left + head_width, text_y))
                metrics.region(screen, _layout_rect, 'game.chat_box.ChatBox._draw_lines.484' + ':' + str(index), ('chat.lines.font_20', 'chat.log_step', 'chat.width', 'chat.x'))
            y = block_top
            if top is not None and y <= top:
                break
