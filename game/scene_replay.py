"""对局回放：最近 10 场的列表 + 按事件步进的回放页。

回放数据由 ``game.replay.ReplayRecorder`` 在控制器里写入：只记双方动作和
评测机的输入输出，不存动画 / 画面。回放页从事件里取最后一次 ``submit`` 的
整份数组来画牌桌，左右两栏分别列“双方步骤”和“评测机 I/O”。
"""
import pygame
from game.presentation import display_surface
from game.annotate import CardMarks, to_display
from game.card_memory import CardMemory
from modes.fate_battle.pygame.tab import draw_status_tab
from game import layout, metrics, style
from game.card import Card
from game.replay import build_steps, load_replays
from game.timeline import anim_scale, phase_duration

L = metrics.LAYOUT

KIND_LABELS = {"classic": "经典单人", "witch": "魔女模式",
               "duel": "双人对战", "three_spread": "塔罗三牌阵",
               "race": "塔罗竞速", "fate": "命运对决"}
MODE_LABELS = {"single": "单次配对", "full": "完全配对"}
WINNER_LABELS = {"player": "玩家胜", "witch": "魔女胜",
                 "opponent": "对手胜", "draw": "平局"}


# 功能：功能：一场回放的标题。
# 参数：replay。
# 返回：计算结果；无显式结果的分支返回 None。
def replay_title(replay):
    kind = KIND_LABELS.get(replay.get("kind"), "对局")
    players = " vs ".join(replay.get("players") or [])
    return f"{kind} · {players}" if players else kind


# 功能：功能：一场回放的副标题。
# 参数：replay。
# 返回：计算结果；无显式结果的分支返回 None。
def replay_subtitle(replay):
    mode = MODE_LABELS.get(replay.get("mode"), "单次配对")
    result = replay.get("result") or {}
    if result.get("aborted"):
        verdict = "已中止"
    else:
        verdict = WINNER_LABELS.get(result.get("winner"), "结束")
    return (f"{replay.get('n', '?')} 对 · {mode} · "
            f"{replay.get('steps', 0)} 步 · {verdict} · "
            f"{replay.get('created', '')}")


# 功能：ReplayListScene场景及其界面状态。
# 参数：无。
# 返回：类实例。
class ReplayListScene:
    """最近 10 场回放。"""

    ROWS = 7

# 功能：初始化对象状态。
# 参数：无。
# 返回：无。
    def __init__(self):
        self.replays = load_replays()
        self.offset = 0

# 功能：计算面板rect相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _panel_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["games.panel_w"]),
                           ui.px(L["games.panel_h"]))
        rect.center = (ui.W // 2, ui.px(L["games.panel_y"]))
        return rect

# 功能：计算行rects相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _row_rects(self, screen):
        ui = metrics.for_screen(screen)
        panel = self._panel_rect(screen)
        width = ui.px(L["games.row_w"])
        height = ui.px(L["games.row_step"]) - ui.px(8)
        y = panel.top + ui.px(L["games.row_start"])
        rows = []
        for replay in self.replays[self.offset:self.offset + self.ROWS]:
            rect = pygame.Rect(panel.centerx - width // 2, y, width, height)
            rows.append((replay, rect))
            y += ui.px(L["games.row_step"])
        return rows

# 功能：处理rect相关数据或界面。
# 参数：screen、row。
# 返回：对应的矩形区域或区域映射。
    def _watch_rect(self, screen, row):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(metrics.LAYOUT['replay.watch_w']), ui.px(metrics.LAYOUT['replay.watch_h']))
        rect.center = (row.right - ui.px(metrics.LAYOUT['replay.watch_right']), row.centery)
        return rect

# 功能：返回rect相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _back_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["net.cancel_w"]),
                           ui.px(L["net.cancel_h"]))
        rect.center = (ui.W // 2, ui.H - ui.px(metrics.LAYOUT['replay.back_bottom']))
        return rect

# 功能：更新update相关数据或界面。
# 参数：dt。
# 返回：无。
    def update(self, dt):
        count = len(self.replays)
        self.offset = max(0, min(self.offset, max(0, count - self.ROWS)))

# 功能：处理event相关数据或界面。
# 参数：event。
# 返回：界面动作标识；无动作时为 None。
    def handle_event(self, event):
        screen = display_surface()
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "back"
        if event.type == pygame.MOUSEWHEEL:
            count = len(self.replays)
            self.offset = max(0, min(self.offset - event.y,
                                     max(0, count - self.ROWS)))
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        if self._back_rect(screen).collidepoint(event.pos):
            return "back"
        for replay, row in self._row_rects(screen):
            if self._watch_rect(screen, row).collidepoint(event.pos):
                return ("watch", replay["id"])
        return None

# 功能：绘制draw相关数据或界面。
# 参数：screen。
# 返回：无。
    def draw(self, screen):
        ui = metrics.for_screen(screen)
        style.draw_intro_bg(screen, ui.W, ui.H)
        title = ui.font(metrics.LAYOUT['replay.draw.font_48'], bold=True).render(
            "对局回放 · 最近 10 场", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(ui.W // 2, ui.px(L["net.title_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_replay.ReplayListScene.draw.119', ('net.title_y', 'replay.draw.font_48'))
        panel = self._panel_rect(screen)
        metrics.region(screen, panel, 'game.scene_replay.ReplayListScene.draw.122', ('games.panel_h', 'games.panel_w', 'games.panel_y'))
        style.draw_panel(screen, panel, radius=ui.px(18))
        rows = self._row_rects(screen)
        if not rows:
            empty = ui.font(metrics.LAYOUT['replay.draw.font_24']).render(
                "还没有回放", True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(empty, empty.get_rect(center=panel.center))
            metrics.region(screen, _layout_rect, 'game.scene_replay.ReplayListScene.draw.127', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'replay.draw.font_24'))
            hint = ui.font(metrics.LAYOUT['replay.draw.font_16']).render(
                "打完一局经典 / 魔女 / 双人，就会自动记在这里",
                True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(hint, hint.get_rect(
                center=(panel.centerx, panel.centery + ui.px(44))))
            metrics.region(screen, _layout_rect, 'game.scene_replay.ReplayListScene.draw.131', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'replay.draw.font_16'))
        for replay, row in rows:
            plate = pygame.Surface(row.size, pygame.SRCALPHA)
            plate.fill((20, 12, 26, 190))
            _layout_rect = screen.blit(plate, row.topleft)
            metrics.region(screen, _layout_rect, 'game.scene_replay.ReplayListScene.draw.136', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'games.row_start', 'games.row_step', 'games.row_w'))
            metrics.region(screen, row, 'game.scene_replay.ReplayListScene.draw.137', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'games.row_start', 'games.row_step', 'games.row_w'))
            pygame.draw.rect(screen, (86, 54, 34), row, 1,
                             border_radius=ui.px(8))
            name = ui.font(metrics.LAYOUT['replay.draw.font_21'], bold=True).render(
                replay_title(replay), True, style.C_TEXT)
            _layout_rect = screen.blit(name, name.get_rect(
                midleft=(row.left + ui.px(18), row.centery - ui.px(9))))
            metrics.region(screen, _layout_rect, 'game.scene_replay.ReplayListScene.draw.141', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'games.row_start', 'games.row_step', 'games.row_w', 'replay.draw.font_21'))
            sub = ui.font(metrics.LAYOUT['replay.draw.font_14']).render(
                replay_subtitle(replay), True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(sub, sub.get_rect(
                midleft=(row.left + ui.px(18), row.centery + ui.px(12))))
            metrics.region(screen, _layout_rect, 'game.scene_replay.ReplayListScene.draw.145', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'games.row_start', 'games.row_step', 'games.row_w', 'replay.draw.font_14'))
            metrics.region(screen, self._watch_rect(screen, row), 'game.scene_replay.ReplayListScene.draw.147', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'games.row_start', 'games.row_step', 'games.row_w', 'replay.draw.button_font', 'replay.watch_h', 'replay.watch_right', 'replay.watch_w'))
            style.draw_button(screen, self._watch_rect(screen, row), "观看",
                              primary=True, text_size=ui.px(metrics.LAYOUT['replay.draw.button_font']))
        count = len(self.replays)
        if count > self.ROWS:
            more = ui.font(metrics.LAYOUT['replay.draw.font_15']).render(
                f"共 {count} 场 · 滚轮翻页", True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(more, more.get_rect(
                center=(panel.centerx, panel.bottom - ui.px(24))))
            metrics.region(screen, _layout_rect, 'game.scene_replay.ReplayListScene.draw.153', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'replay.draw.font_15'))
        metrics.region(screen, self._back_rect(screen), 'game.scene_replay.ReplayListScene.draw.155', ('net.cancel_h', 'net.cancel_w', 'replay.back_bottom', 'replay.draw.button_font'))
        style.draw_button(screen, self._back_rect(screen), "返回房间",
                          text_size=ui.px(metrics.LAYOUT['replay.draw.button_font']))


# 功能：ReplayScene场景及其界面状态。
# 参数：replay。
# 返回：类实例。
class ReplayScene:
    """步进查看一局：左右两栏是双方步骤 / 评测机 I/O。"""

    PLAY_INTERVAL = 0.9

# 功能：初始化对象状态。
# 参数：replay。
# 返回：无。
    def __init__(self, replay):
        self.data = replay
        self.events = list(replay.get("events") or [])
        self.n = int(replay.get("n", 4))
        self.mode = replay.get("mode", "single")
        self.deck = int(replay.get("deck", 0))
        self.human = "player"
        self.obs_time = float(replay.get("obs_time", 2.0))
        self.settle_scale = anim_scale(self.obs_time)
        self.frames = build_steps(replay)
        self.index = 0 if self.frames else -1
        self.playing = False
        self.timer = 0.0
        self.cards = {}
        self.anim_kind = None
        self.anim_positions = ()
        self.anim_t = 0.0
        self.anim_duration = 0.30
        self.settle_applied = False
        self.settle_hidden = False
        self.settle_phase = None
        self.settle_t = 0.0
        self.assist = False
        self.memory_marks = CardMarks(colour=(150, 210, 255))
        self._sync_cards(immediate=True)

# 功能：步进step相关数据或界面。
# 参数：delta。
# 返回：无。
    def step(self, delta):
        if not self.frames:
            return
        before = self._frame()
        old_index = self.index
        self.index = max(0, min(len(self.frames) - 1,
                                self.index + delta))
        if self.index == old_index:
            return
        self.settle_applied = False
        self.settle_hidden = False
        self.settle_phase = None
        self.settle_t = 0.0
        frame = self._frame()
        if frame is not None and frame.get("phase") == "settle":
            self.settle_phase = "vanish"
        self._begin_anim(before, frame)
        if self.index >= len(self.frames) - 1:
            self.playing = False

# 功能：更新update相关数据或界面。
# 参数：dt。
# 返回：无。
    def update(self, dt):
        if self.anim_kind is not None:
            self.anim_t += dt
            if self.anim_t >= self.anim_duration:
                self.anim_kind = None
                self.anim_t = 0.0
        for card in self.cards.values():
            card.update(dt)
        frame = self._frame()
        if (frame is not None and frame.get("phase") == "settle"
                and self.settle_phase not in (None, "done")):
            self.settle_t += dt
            if self.settle_phase == "vanish":
                duration = phase_duration("vanish", self.settle_scale)
                if self.settle_t >= duration:
                    self.settle_t = 0.0
                    if frame.get("matched"):
                        self.settle_applied = True
                        self.settle_phase = "done"
                        self._sync_cards()
                    else:
                        self.settle_hidden = True
                        self.settle_phase = "hold"
                        self._sync_cards(immediate=True)
            elif self.settle_phase == "hold":
                duration = phase_duration("hold", self.settle_scale)
                if self.settle_t >= duration:
                    self.settle_t = 0.0
                    self.settle_phase = "appear"
            elif self.settle_phase == "appear":
                duration = phase_duration("appear", self.settle_scale)
                if self.settle_t >= duration:
                    self.settle_t = 0.0
                    self.settle_applied = True
                    self.settle_phase = "done"
                    self._sync_cards()
        if not self.playing:
            return
        self.timer += dt
        if self.timer >= self.PLAY_INTERVAL:
            self.timer = 0.0
            self.step(1)

# 功能：处理event相关数据或界面。
# 参数：event。
# 返回：界面动作标识；无动作时为 None。
    def handle_event(self, event):
        screen = display_surface()
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return "back"
            if event.key == pygame.K_m:
                self.assist = not self.assist
                return None
            if event.key in (pygame.K_LEFT, pygame.K_a):
                self.step(-1)
            elif event.key in (pygame.K_RIGHT, pygame.K_d,
                               pygame.K_SPACE):
                self.step(1)
            elif event.key == pygame.K_HOME:
                self.index = 0
                self.playing = False
                self.settle_applied = False
                self._sync_cards()
            elif event.key == pygame.K_END:
                self.index = max(0, len(self.frames) - 1)
                self.playing = False
                self.settle_applied = False
                self._sync_cards()
            elif event.key == pygame.K_p:
                self.playing = not self.playing
                self.timer = 0.0
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        for action, rect in self._button_rects(screen).items():
            if not rect.collidepoint(event.pos):
                continue
            if action == "back":
                return "back"
            if action == "prev":
                self.step(-1)
            elif action == "next":
                self.step(1)
            elif action == "start":
                self.index = 0
                self.playing = False
                self.settle_applied = False
                self._sync_cards()
            elif action == "end":
                self.index = max(0, len(self.frames) - 1)
                self.playing = False
                self.settle_applied = False
                self._sync_cards()
            elif action == "play":
                self.playing = not self.playing
                self.timer = 0.0
            return None
        return None

# 功能：功能：当前帧。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _frame(self):
        if 0 <= self.index < len(self.frames):
            return self.frames[self.index]
        return None

# 功能：功能：当前事件。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _event(self):
        frame = self._frame()
        return frame.get("event") if frame else None

# 功能：功能：当前牌桌（评测机实际数组；日志用）。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _board(self):
        frame = self._frame()
        if frame is None:
            return ([0] * (2 * self.n + 1), [0] * (2 * self.n + 1))
        return list(frame["actual"]), list(frame["par"])

# 功能：功能：当前事件要高亮的位置。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _marks(self):
        frame = self._frame()
        return set(frame["marks"]) if frame else set()

# 功能：功能：把卡牌动画目标同步到当前帧。
# 参数：immediate。
# 返回：无。
    def _sync_cards(self, immediate=False):
        frame = self._frame()
        if frame is None:
            return
        applied = (frame["phase"] == "settle" and self.settle_applied)
        values = frame["after_values"] if applied else frame["actual"]
        hidden = self.settle_hidden or applied
        face_up = set() if hidden else set(frame["face_up"])
        for position in range(1, 2 * self.n + 1):
            card = self.cards.get(position)
            if card is None:
                card = Card(position)
                self.cards[position] = card
            card.value = values[position]
            target = 1.0 if position in face_up else 0.0
            card.flip_target = target
            if immediate or hidden:
                card.flip = target
            card.vanish = 0.0
            card.num_alpha = 1.0

# 功能：功能：切换事件时决定要不要播翻牌 / 换牌 / 结算特效。
# 参数：before、frame。
# 返回：无。
    def _begin_anim(self, before, frame):
        self.anim_kind = None
        self.anim_positions = ()
        self.anim_t = 0.0
        if frame is None:
            return
        event = frame.get("event") or {}
        action = event.get("action")
        if event.get("type") != "move":
            self._sync_cards()
            return
        if action in ("pick", "reveal"):
            position = event.get("pos")
            if isinstance(position, int):
                self.anim_kind = "flip"
                self.anim_positions = (position,)
                self.anim_duration = 0.26
        elif action == "close":
            # 结算动作由 settle_phase 单独驱动 vanish → hold → appear。
            self.anim_kind = None
            self.anim_positions = tuple(frame.get("fx") or ())
            self.anim_duration = 0.0
        self._sync_cards()

# 功能：计算按钮rects相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _button_rects(self, screen):
        ui = metrics.for_screen(screen)
        labels = (("start", "开头"), ("prev", "上一步"),
                  ("play", "暂停" if self.playing else "播放"),
                  ("next", "下一步"), ("end", "结尾"),
                  ("back", "返回房间"))
        width, height = ui.px(metrics.LAYOUT['replay.control_w']), ui.px(metrics.LAYOUT['replay.control_h'])
        gap = ui.px(metrics.LAYOUT['replay.control_gap'])
        total = len(labels) * width + (len(labels) - 1) * gap
        x = ui.W // 2 - total // 2
        y = ui.H - ui.px(metrics.LAYOUT['replay.control_bottom'])
        return {key: pygame.Rect(x + index * (width + gap), y,
                                 width, height)
                for index, (key, _label) in enumerate(labels)}

# 功能：绘制draw相关数据或界面。
# 参数：screen。
# 返回：无。
    def draw(self, screen):
        width, height = screen.get_size()
        style.fill_bg(screen)
        style.draw_table(screen, width, height)
        ui = metrics.for_screen(screen)
        self._draw_header(screen, ui, width)
        self._draw_board(screen, ui)
        self._draw_assist(screen, ui)
        for action, rect in self._button_rects(screen).items():
            label = {"start": "开头", "prev": "上一步",
                     "play": "暂停" if self.playing else "播放",
                     "next": "下一步", "end": "结尾",
                     "back": "返回房间"}[action]
            metrics.region(screen, rect, 'game.scene_replay.ReplayScene.draw.409' + ':' + str(action), ('replay.control_bottom', 'replay.control_gap', 'replay.control_h', 'replay.control_w', 'replay.draw.button_font'))
            style.draw_button(screen, rect, label,
                              primary=(action == "next"),
                              text_size=ui.px(metrics.LAYOUT['replay.draw.button_font']))

# 功能：功能：从已步进的帧重建玩家侧记忆（辅助记忆用）。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _memory_marks(self):
        memory = CardMemory()
        for index in range(self.index + 1):
            frame = self.frames[index]
            actual = frame.get("actual") or []
            for position in frame.get("face_up") or ():
                if 0 < position < len(actual) and actual[position] > 0:
                    memory.observe(position, actual[position])
            if frame.get("phase") == "settle" and not frame.get("matched"):
                pair = frame.get("pair") or ()
                if (len(pair) == 2 and max(pair) < len(actual)
                        and actual[pair[0]] > 0 and actual[pair[1]] > 0):
                    memory.pair(pair[0], pair[1],
                                actual[pair[0]], actual[pair[1]])
            for position, value in enumerate(frame.get("par") or []):
                if position and value == -1:
                    memory.prune({position})
        return memory.display_marks(self.deck, to_display)

# 功能：功能：辅助记忆幽灵数字 + M 开关提示。
# 参数：screen、ui。
# 返回：无。
    def _draw_assist(self, screen, ui):
        if self.assist:
            marks = self._memory_marks()
            if marks:
                self.memory_marks.marks = marks
                slots = self._board_slots(screen, ui)
                rects = {index + 1: rect
                         for index, rect in enumerate(slots)}
                self.memory_marks.draw(screen, rects, ui)
        hint = ui.font(metrics.LAYOUT['replay.assist.font_14']).render(
            "M 辅助记忆：" + ("开" if self.assist else "关"),
            True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(hint, (ui.px(8),
                           screen.get_height() - ui.px(34)))
        metrics.region(screen, _layout_rect, 'game.scene_replay.ReplayScene._draw_assist.446', ('replay.assist.font_14',))

# 功能：功能：标题 / 元数据 / 当前事件。
# 参数：screen、ui、width。
# 返回：无。
    def _draw_header(self, screen, ui, width):
        title = ui.font(metrics.LAYOUT['replay.header.font_28'], bold=True).render(
            replay_title(self.data), True, style.C_ACCENT)
        _layout_rect = screen.blit(title, (ui.px(22), ui.px(18)))
        metrics.region(screen, _layout_rect, 'game.scene_replay.ReplayScene._draw_header.453', ('replay.header.font_28',))
        info = ui.font(metrics.LAYOUT['replay.header.font_15']).render(
            replay_subtitle(self.data) + " · "
            + getattr(self, "view_label", "玩家视角"),
            True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(info, (ui.px(24), ui.px(54)))
        metrics.region(screen, _layout_rect, 'game.scene_replay.ReplayScene._draw_header.458', ('replay.header.font_15',))
        frame = self._frame()
        label = frame.get("label") if frame else "（没有回放数据）"
        text = f"第 {self.index + 1}/{len(self.frames)} 步：{label}"
        shown = ui.font(metrics.LAYOUT['replay.header.font_17'], bold=True).render(
            text, True, style.C_TEXT)
        # 太长就截断，别盖到右边的视角提示
        limit = width - ui.px(48)
        while text and shown.get_width() > limit:
            text = text[:-1]
            shown = ui.font(metrics.LAYOUT['replay.header.font_17'], bold=True).render(
                text + "…", True, style.C_TEXT)
        _layout_rect = screen.blit(shown, (ui.px(24), ui.px(82)))
        metrics.region(screen, _layout_rect, 'game.scene_replay.ReplayScene._draw_header.470', ('replay.header.font_17',))

# 功能：功能：牌阵矩形。尽量沿用实际对局的排法（同样的行列），再把整片牌阵
# 参数：screen、ui。
# 返回：计算结果；无显式结果的分支返回 None。
    def _board_slots(self, screen, ui):
        top = ui.px(metrics.LAYOUT['replay.board_top'])
        slots = layout.card_rects(2 * self.n, screen.get_width(),
                                  screen.get_height(), top)
        if not slots:
            return slots
        max_bottom = screen.get_height() - ui.px(metrics.LAYOUT['replay.board_bottom'])
        bottom = max(rect.bottom for rect in slots)
        if bottom <= max_bottom:
            return slots
        bbox_top = min(rect.top for rect in slots)
        height = max(1, bottom - bbox_top)
        k = min(1.0, max(0.2, (max_bottom - top) / height))
        cx = sum(rect.centerx for rect in slots) // len(slots)
        out = []
        for rect in slots:
            w = max(8, int(rect.w * k))
            h = max(8, int(rect.h * k))
            center_x = int(cx + (rect.centerx - cx) * k)
            center_y = int(top + (rect.centery - bbox_top) * k)
            out.append(pygame.Rect(center_x - w // 2,
                                   center_y - h // 2, w, h))
        return out

# 功能：功能：牌桌。统一套用玩家视角：只显示翻开的牌，结算时播玩家侧
# 参数：screen、ui。
# 返回：无。
    def _draw_board(self, screen, ui):
        frame = self._frame()
        if frame is None:
            return
        slots = self._board_slots(screen, ui)
        visible = frame["values"]
        actual = frame["actual"]
        par = frame["par"]
        face_up = set(frame["face_up"])
        applied = frame.get("phase") == "settle" and self.settle_applied
        hidden = self.settle_hidden or applied
        if applied:
            visible = frame["after_values"]
            actual = frame["after_values"]
            par = frame["after_par"]
        if hidden:
            face_up = set()
        vanish_value = 0.0
        if (frame.get("phase") == "settle"
                and self.settle_phase in ("vanish", "hold", "appear")):
            duration = phase_duration(self.settle_phase, self.settle_scale)
            progress = min(1.0, self.settle_t / max(0.01, duration))
            if self.settle_phase == "vanish":
                vanish_value = progress
            elif self.settle_phase == "hold":
                vanish_value = 1.0
            else:
                vanish_value = 1.0 - progress
        for index, rect in enumerate(slots):
            position = index + 1
            value = visible[position] if position < len(visible) else 0
            removed = (position < len(par) and par[position] == -1) \
                or value == -1
            if removed:
                self._draw_placeholder(screen, rect)
                continue
            card = self.cards.get(position)
            if card is None:
                card = Card(position)
                self.cards[position] = card
            card.value = (actual[position] if position < len(actual)
                          else 0)
            card.flip_target = 1.0 if position in face_up else 0.0
            card.vanish = 0.0
            card.num_alpha = 1.0
            if (vanish_value > 0 and frame.get("phase") == "settle"
                    and position in (frame.get("pair") or ())):
                card.vanish = vanish_value
            metrics.region(screen, rect, 'game.scene_replay.ReplayScene._draw_board.548' + ':' + str(index), ('replay.board_bottom', 'replay.board_top', 'game.card_gap', 'game.card_bottom', 'game.card_margin', 'game.card_scale'))
            style.draw_card(screen, card, rect, deck=self.deck)
        if (frame.get("phase") == "settle"
                and self.settle_phase in ("vanish", "hold", "appear")):
            duration = phase_duration(self.settle_phase, self.settle_scale)
            progress = min(1.0, self.settle_t / max(0.01, duration))
            for position in frame.get("pair") or ():
                if isinstance(position, int) and 1 <= position <= len(slots):
                    style.draw_teleport_fx(screen, slots[position - 1],
                                           self.settle_phase, progress)
        if (frame.get("phase") == "settle"
                and self.settle_phase in ("vanish", "hold", "appear")):
            duration = phase_duration(self.settle_phase, self.settle_scale)
            progress = min(1.0, self.settle_t / max(0.01, duration))
            for position in frame.get("pair") or ():
                if isinstance(position, int) and 1 <= position <= len(slots):
                    style.draw_teleport_fx(screen, slots[position - 1],
                                           self.settle_phase, progress)

# 功能：绘制placeholder相关数据或界面。
# 参数：screen、rect。
# 返回：无。
    def _draw_placeholder(self, screen, rect):
        ui = metrics.for_screen(screen)
        plate = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(plate, (*style.C_TEXT_DIM, 24), plate.get_rect(),
                         border_radius=ui.px(10))
        pygame.draw.rect(plate, (*style.C_TEXT_DIM, 78), plate.get_rect(), 1,
                         border_radius=ui.px(10))
        screen.blit(plate, rect.topleft)


# 功能：功能：命运对战回放：牌桌 + 行动条 + 横幅 + Tab 状态。
# 参数：replay。
# 返回：类实例。
class FateReplayScene(ReplayScene):
    """命运对战的回放页；共用 ReplayScene 的牌桌 / 按钮 / 步进。"""

# 功能：初始化对象状态。
# 参数：replay。
# 返回：无。
    def __init__(self, replay):
        self.replay_events = list(replay.get("events") or [])
        self.state_events = [
            (index, event) for index, event in
            enumerate(self.replay_events)
            if event.get("type") == "state"]
        self.states = [event.get("data") or {}
                       for _, event in self.state_events]
        super().__init__(replay)
        self.frames = [self._state_frame(index, state)
                       for index, state in enumerate(self.states)]
        self.index = 0 if self.frames else -1
        self.tab_held = False
        self.perspective = int(replay.get("perspective", 0) or 0)
        name = ""
        first_state = self.states[0] if self.states else {}
        players = first_state.get("players") or []
        if 0 <= self.perspective < len(players):
            name = str(players[self.perspective].get("name", ""))
        self.view_label = "玩家视角" + (f" · {name}" if name else "")
        self._sync_cards(immediate=True)

# 功能：功能：把一条状态快照转成 ReplayScene 的牌桌帧。
# 参数：index、state。
# 返回：计算结果；无显式结果的分支返回 None。
    def _state_frame(self, index, state):
        flipped = self._state_flipped(index, state)
        size = 2 * self.n + 1
        values = [int(value) for value in (state.get("values") or [])]
        par = [int(value) for value in (state.get("par") or [])]
        values += [0] * max(0, size - len(values))
        par += [0] * max(0, size - len(par))
        return {
            "phase": "idle",
            "index": index,
            "state": state,
            "values": values[:size],
            "actual": values[:size],
            "after_values": values[:size],
            "par": par[:size],
            "after_par": par[:size],
            "face_up": [position for position in flipped
                        if isinstance(position, int)],
            "ghost": [],
            "marks": [],
            "fx": (),
            "pair": [],
            "matched": False,
            "label": state.get("label") or f"第 {index + 1} 步",
            "event": {"type": "state"},
        }

# 功能：获取状态state相关数据或界面。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _state(self):
        if 0 <= self.index < len(self.states):
            return self.states[self.index]
        return self.states[-1] if self.states else None

# 功能：功能：这一步哪些牌是翻开的（新回放有 flipped；旧回放从事件推）。
# 参数：index、state。
# 返回：计算结果；无显式结果的分支返回 None。
    def _state_flipped(self, index, state):
        flipped = [position for position in (state.get("flipped") or [])
                   if isinstance(position, int)]
        if flipped:
            return flipped
        if index >= len(self.state_events):
            return []
        limit = self.state_events[index][0]
        flipped = []
        for event in self.replay_events[:limit]:
            if (event.get("type") == "move"
                    and event.get("action") in ("open", "deal", "close")):
                flipped = []
            elif (event.get("type") == "judge_out"
                  and event.get("op") == "value"):
                position = event.get("pos")
                if isinstance(position, int):
                    flipped.append(position)
        return flipped

# 功能：功能：当前用户在该步的记忆。
# 参数：index。
# 返回：计算结果；无显式结果的分支返回 None。
    def _state_memory(self, index):
        if not 0 <= index < len(self.states):
            return None
        state = self.states[index]
        memory = CardMemory()
        entries = state.get("memory")
        if entries is not None:
            for key, entry in entries.items():
                position = int(key)
                if entry.get("state") == "D":
                    memory.entries[position] = {
                        "state": "D",
                        "value": int(entry.get("value", 0))}
                else:
                    memory.entries[position] = {
                        "state": "P",
                        "values": tuple(int(value) for value in
                                        entry.get("values", ())),
                        "cells": tuple(int(cell) for cell in
                                       entry.get("cells", ())),
                    }
            return memory
        limit = (self.state_events[index][0]
                 if index < len(self.state_events)
                 else len(self.replay_events))
        seen = {}
        values = state.get("values") or []
        for event in self.replay_events[:limit]:
            if (event.get("type") == "judge_out"
                    and event.get("op") == "value"):
                position = event.get("pos")
                value = event.get("value")
                if isinstance(position, int) and isinstance(value, int):
                    seen[position] = value
                    memory.observe(position, value)
            elif (event.get("type") == "judge_out"
                  and event.get("op") == "verdict"):
                pair = event.get("pair") or ()
                if len(pair) != 2:
                    continue
                if event.get("value"):
                    memory.prune(set(pair))
                    continue
                first, second = pair
                first_value = seen.get(
                    first, values[first] if first < len(values) else 0)
                second_value = seen.get(
                    second, values[second] if second < len(values) else 0)
                if first_value > 0 and second_value > 0:
                    memory.pair(first, second,
                                first_value, second_value)
        return memory

# 功能：功能：当前用户在该步的记忆标注。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _memory_marks(self):
        memory = self._state_memory(self.index)
        if memory is None:
            return {}
        return memory.display_marks(self.deck, to_display)

# 功能：功能：Tab 按住看状态（和局内一致）。
# 参数：event。
# 返回：界面动作标识；无动作时为 None。
    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
            self.tab_held = True
            return None
        if event.type == pygame.KEYUP and event.key == pygame.K_TAB:
            self.tab_held = False
            return None
        return super().handle_event(event)

# 功能：绘制draw相关数据或界面。
# 参数：screen。
# 返回：无。
    def draw(self, screen):
        super().draw(screen)
        state = self._state()
        if state is None:
            return
        ui = metrics.for_screen(screen)
        width, height = screen.get_size()
        self._draw_action_bar(screen, ui, state)
        self._draw_banner(screen, ui, state)
        if self.tab_held:
            self._draw_tab(screen, ui, width, height, state)

# 功能：功能：左上角行动条（当前玩家 + 队列）。
# 参数：screen、ui、state。
# 返回：无。
    def _draw_action_bar(self, screen, ui, state):
        rows = list(state.get("rows") or [])
        if not rows:
            return
        bar_w = ui.px(metrics.LAYOUT['replay.queue_w'])
        row_h = ui.px(metrics.LAYOUT['replay.queue_row_h'])
        shown = rows[:10]
        panel = pygame.Rect(ui.px(6), ui.px(metrics.LAYOUT['replay.queue_y']), bar_w,
                            ui.px(24) + row_h * len(shown)
                            + (ui.px(16) if len(rows) > 10 else 0))
        veil = pygame.Surface(panel.size, pygame.SRCALPHA)
        veil.fill((12, 8, 15, 210))
        _layout_rect = screen.blit(veil, panel.topleft)
        metrics.region(screen, _layout_rect, 'game.scene_replay.FateReplayScene._draw_action_bar.754', ('replay.queue_row_h', 'replay.queue_w', 'replay.queue_y'))
        metrics.region(screen, panel, 'game.scene_replay.FateReplayScene._draw_action_bar.755', ('replay.queue_row_h', 'replay.queue_w', 'replay.queue_y'))
        pygame.draw.rect(screen, (120, 78, 44), panel, 1,
                         border_radius=ui.px(6))
        x = panel.x + ui.px(8)
        y = panel.y + ui.px(6)
        _layout_rect = screen.blit(ui.font(metrics.LAYOUT['replay.action_bar.font_12'], bold=True).render(
            "行动条", True, style.C_TEXT_DIM), (x, y))
        metrics.region(screen, _layout_rect, 'game.scene_replay.FateReplayScene._draw_action_bar.759', ('replay.action_bar.font_12', 'replay.queue_row_h', 'replay.queue_w', 'replay.queue_y'))
        y += ui.px(17)
        for row in shown:
            current = bool(row.get("current"))
            if current:
                plate = pygame.Rect(panel.x + ui.px(4), y - ui.px(1),
                                    bar_w - ui.px(8), ui.px(19))
                metrics.region(screen, plate, 'game.scene_replay.FateReplayScene._draw_action_bar.767', ('replay.queue_row_h', 'replay.queue_w', 'replay.queue_y'))
                pygame.draw.rect(screen, (58, 33, 60), plate,
                                 border_radius=ui.px(4))
                metrics.region(screen, plate, 'game.scene_replay.FateReplayScene._draw_action_bar.769', ('replay.queue_row_h', 'replay.queue_w', 'replay.queue_y'))
                pygame.draw.rect(screen, (150, 96, 48), plate, 1,
                                 border_radius=ui.px(4))
            colour = (style.C_ACCENT if current else
                      (style.C_TEXT if row.get("alive") else (110, 92, 96)))
            font = ui.font(metrics.LAYOUT['replay.action_bar.font_15'], bold=current)
            text = f"|{row.get('name', '?')}"
            rendered = font.render(text, True, colour)
            while text and rendered.get_width() > bar_w - ui.px(18):
                text = text[:-1]
                rendered = font.render(text + "…", True, colour)
            _layout_rect = screen.blit(rendered, (x, y))
            metrics.region(screen, _layout_rect, 'game.scene_replay.FateReplayScene._draw_action_bar.779', ('replay.action_bar.font_15', 'replay.queue_row_h', 'replay.queue_w', 'replay.queue_y'))
            y += row_h
        if len(rows) > 10:
            _layout_rect = screen.blit(ui.font(metrics.LAYOUT['replay.action_bar.font_12']).render(
                f"… 还有 {len(rows) - 10} 人", True, style.C_TEXT_DIM),
                (x, y))
            metrics.region(screen, _layout_rect, 'game.scene_replay.FateReplayScene._draw_action_bar.782', ('replay.action_bar.font_12', 'replay.queue_row_h', 'replay.queue_w', 'replay.queue_y'))

# 功能：功能：顶部横幅：最近的事件提示。
# 参数：screen、ui、state。
# 返回：无。
    def _draw_banner(self, screen, ui, state):
        banners = [str(text) for text in (state.get("banners") or [])]
        if not banners:
            return
        text = banners[-1]
        shown = ui.font(metrics.LAYOUT['replay.banner.font_18'], bold=True).render(text, True, style.C_ACCENT)
        limit = max(ui.px(metrics.LAYOUT['replay.banner_min_w']), screen.get_width() - ui.px(metrics.LAYOUT['replay.banner_margin']))
        while text and shown.get_width() > limit:
            text = text[:-1]
            shown = ui.font(metrics.LAYOUT['replay.banner.font_18'], bold=True).render(
                text + "…", True, style.C_ACCENT)
        plate = pygame.Rect(0, 0, shown.get_width() + ui.px(28), ui.px(metrics.LAYOUT['replay.banner_h']))
        plate.center = (screen.get_width() // 2, ui.px(metrics.LAYOUT['replay.banner_y']))
        veil = pygame.Surface(plate.size, pygame.SRCALPHA)
        veil.fill((12, 8, 15, 210))
        _layout_rect = screen.blit(veil, plate.topleft)
        metrics.region(screen, _layout_rect, 'game.scene_replay.FateReplayScene._draw_banner.802', ('replay.banner.font_18', 'replay.banner_h', 'replay.banner_y'))
        metrics.region(screen, plate, 'game.scene_replay.FateReplayScene._draw_banner.803', ('replay.banner.font_18', 'replay.banner_h', 'replay.banner_y'))
        pygame.draw.rect(screen, (120, 78, 44), plate, 1,
                         border_radius=ui.px(8))
        _layout_rect = screen.blit(shown, shown.get_rect(center=plate.center))
        metrics.region(screen, _layout_rect, 'game.scene_replay.FateReplayScene._draw_banner.805', ('replay.banner.font_18', 'replay.banner_h', 'replay.banner_y'))

# 功能：功能：Tab 状态（和局内同款）。
# 参数：screen、ui、width、height、state。
# 返回：无。
    def _draw_tab(self, screen, ui, width, height, state):
        if state is None:
            state = self._state()
        if state is None:
            return
        draw_status_tab(screen, ui, width, height,
                        self._status_rows(state),
                        state.get("rows") or [],
                        int(state.get("current", 0)))

# 功能：功能：把状态快照里的玩家转成局内 status_rows 的格式。
# 参数：state。
# 返回：对应的矩形区域或区域映射。
    def _status_rows(self, state):
        rows = []
        for player in state.get("players") or []:
            index = int(player.get("index", 0))
            slots = list(player.get("slots") or [None, None, None])
            rows.append({
                "index": index,
                "name": str(player.get("name", "?")),
                "human": bool(player.get(
                    "human", index == self.perspective)),
                "hp": int(player.get("hp", 0)),
                "max_hp": int(player.get("max_hp", 20)),
                "dust": int(player.get("dust", 0)),
                "free_peeks": int(player.get("free_peeks", 0)),
                "damage_bonus": int(player.get("damage_bonus", 0)),
                "alive": bool(player.get("alive")),
                "slots": [slot.get("value") if slot else None
                          for slot in slots],
                "upright": [slot.get("upright") if slot else None
                            for slot in slots],
            })
        return rows
