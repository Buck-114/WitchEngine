"""魔女模式：人类当魔女，AI 当玩家。

规则（和旧工程一致，牌局换成新引擎）：

- 人类全程看得见所有牌值：没翻开的牌是牌背 + 半透明数值（魔女的情报），
  翻开过的牌正面朝上；
- 对面 AI 玩家每半回合挑一张牌，翻开之前人类要在反应时间内选“把哪张牌
  换到这个位置”：AI 选的位置 ``par[i] == 0`` 时所有 ``par == 0`` 的牌都
  可能，``par[i] != 0`` 时只有 ``i`` 和 ``par[i]`` 两张可能；点中的牌和
  AI 选的位置互换牌值，AI 看到的就是互换后的值；
- 反应时间内没点，就按原样翻开；
- 配对方式：``single`` 单次配对（AI 配成一对即赢）或 ``full`` 完全配对
  （AI 清空整桌才赢）；步数用尽算魔女赢。
"""
import os

import pygame

from game import layout, metrics, style
from game.annotate import (AnnotationPicker, CardMarks, handle_annotation_event,
                           to_display)
from game.card import Card
from modes.memory import CardMemory
from game.config import DIFFICULTY_NAMES
from modes.classic.judge.game import WitchGame
from game.fonts import get_font
from game.paths import asset_path
from game.replay import ReplayRecorder
from scoring import records
from modes.presentation import ModePresenter

L = metrics.LAYOUT

AI_THINK_DELAY = 0.5
FLIP_TIME = 0.35        # 翻牌动画时长
FIRST_HOLD = 0.45       # 第一张翻开后停留
LAST_HOLD = 1.0         # 最后一张翻开后停留（再结算）
VANISH_TIME = 0.32
HOLD_TIME = 0.16
APPEAR_TIME = 0.32

_WITCH_CACHE = {}


# 作用：取倒立的魔女图像（缓存）。
# 输入：width 画面宽度
# 输出：Surface 或 None。
def _witch_image(width):
    percent = L["witch_art.w"]
    key = (width, percent)
    if key not in _WITCH_CACHE:
        image = None
        path = asset_path("images", "witch_top.png")
        if os.path.exists(path):
            try:
                raw = pygame.image.load(path).convert_alpha()
                w = int(width * percent / 100.0)
                h = int(raw.get_height() * w / raw.get_width())
                image = pygame.transform.flip(
                    pygame.transform.smoothscale(raw, (w, h)), False, True)
            except Exception:
                image = None
        _WITCH_CACHE[key] = image
    return _WITCH_CACHE[key]


# 作用：人机对局：人类当魔女，AI 当玩家。
# 输入：n 卡牌对数；reaction 反应秒数；difficulty 难度下标；seed 随机种子；deck 牌组样式；mode 游戏模式；game 对局控制器；net 联机开关；session 联机会话；online 房间广播开关；game_id 房间对局标识；assist 辅助记忆开关；record 回放开关；obs_time 观察秒数
# 输出：WitchScene 实例。
class WitchScene:
    """人机对局：人类当魔女，AI 当玩家。"""

    # 作用：创建一局魔女模式。
    # 输入：n 卡牌对数；reaction 反应秒数；difficulty 难度下标；seed 随机种子；deck 牌组样式；mode 游戏模式；game 对局控制器；net 联机开关；session 联机会话；online 房间广播开关；game_id 房间对局标识；assist 辅助记忆开关；record 回放开关；obs_time 观察秒数
    # 输出：无。
    def __init__(self, n, reaction=3.0, difficulty=2, seed=0, deck=0,
                 mode="single", game=None, net=False, session=None,
                 online=False, game_id=None, assist=False, record=True,
                 obs_time=None):
        self.n = n
        self.reaction = reaction
        self.custom_obs_time = obs_time is not None
        self.obs_time = 2.0 if obs_time is None else float(obs_time)
        self.difficulty = difficulty
        self.deck = deck
        self.mode = mode
        self.seed = seed
        self.net = net
        self.online = online
        self.session = session
        self.game_id = game_id
        self.assist = bool(assist)
        self.record = bool(record)
        self.advance = False
        self.exit_to_room = False
        self.connection_lost = False
        self.lost_timer = 0.0
        self._net_match_seen = bool(session is not None
                                    and getattr(session, "match_id", None))
        self.elapsed = 0.0
        self._publish_timer = 0.0
        self._ended_published = False
        if game is not None:
            self.game = game
        else:
            recorder = ReplayRecorder(
                "witch", n, mode, deck=deck, difficulty=difficulty,
                players=[self._human_name(),
                         f"玩家·{DIFFICULTY_NAMES[difficulty]}"],
                extra={"online": bool(net or online),
                       "human_side": "witch",
                       "obs_time": self.obs_time})
            self.game = WitchGame(n, difficulty=difficulty, seed=seed,
                                  mode=mode, reaction=reaction,
                                  recorder=recorder if self.record else None)
        self.presenter = ModePresenter(self.game)
        self.cards = {position: Card(position)
                      for position in range(1, 2 * n + 1)}
        self.rects = {}
        self.removed = set()
        self.marks = CardMarks()               # 卡牌幽灵数字（右键标注）
        self.annotator = AnnotationPicker()
        self.memory = CardMemory()             # AI 玩家实际看到的牌值
        self.memory_marks = CardMarks(colour=(150, 210, 255))

        # think / witch / flip / show / vanish / hold / appear / over
        self.phase = "think"
        self.is_first = True
        self.pending = None
        self.candidates = set()
        self.witch_timer = 0.0
        self.phase_timer = AI_THINK_DELAY
        self.first_position = None
        self.second_position = None
        self.shown = None
        self.revealed = set()       # 本回合翻开过的位置（正面朝上）
        self.teleport_positions = ()
        self.teleport_removes = False
        self.recorded = False
        self.new_record = False
        self.message = f"{self._peer()} 正在思考…"
        self.exit_to_menu = False

    # 作用：联机时对手的昵称。
    # 输入：无。
    # 输出：联机对手昵称；无会话时为“对手”。
    def _peer(self):
        if self.session is not None:
            return self.session.peer_name()
        return "对手"

    # 作用：录像里真人一方的名字。
    # 输入：无。
    # 输出：当前用户显示名称。
    def _human_name(self):
        if self.session is not None:
            return self.session.my_name()
        return "你"

    # 作用：联机对手掉线 / 离开时，冻结对局并在 2 秒后回房间。
    # 输入：dt 经过秒数
    # 输出：连接是否断开的布尔值。
    def _check_connection(self, dt):
        if not self.net or self.session is None:
            return False
        if (not self.connection_lost and self.session is not None
                and getattr(self.session, "match_peer_lost_at", None)
                is not None):
            ui = metrics.Ui(width, height)
            text = ui.font(metrics.LAYOUT['witch_scene._check_connection.font_20'], bold=True).render(
                "对手连接不稳定，等待重连…", True, (255, 220, 160))
            _layout_rect = surface.blit(text, text.get_rect(
                center=(width // 2, ui.px(60))))
            metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._check_connection.162', ('witch_scene._check_connection.font_20',))
        if self.connection_lost:
            self.lost_timer = max(0.0, self.lost_timer - dt)
            if self.lost_timer <= 0.0:
                self.exit_to_room = True
            return True
        if (self._net_match_seen
                and self.session.match_id is None
                and self.session.phase == "room"):
            self.connection_lost = True
            self.lost_timer = 2.0
            self.session.notice = "对手已断开，这一局取消"
            return True
        return False

    # 作用：推进计时、动画和对局阶段。
    # 输入：dt 经过秒数
    # 输出：无。
    def update(self, dt):
        if self._check_connection(dt):
            return
        if self.phase != "over":
            self.elapsed += dt
        for card in self.cards.values():
            card.update(dt)

        if self.phase == "think":
            if self.net:
                self._ai_pick()
            else:
                self.phase_timer -= dt
                if self.phase_timer <= 0:
                    self._ai_pick()
        elif self.phase == "witch":
            self.witch_timer -= dt
            if self.witch_timer <= 0:
                self._reveal()
        elif self.phase == "flip":
            self.phase_timer -= dt
            if self.phase_timer <= 0:
                self._after_flip()
        elif self.phase == "show":
            self.phase_timer -= dt
            if self.phase_timer <= 0:
                self._after_show()
        elif self.phase == "vanish":
            self.phase_timer -= dt
            self._set_vanish(1.0 - max(0.0, self.phase_timer) / VANISH_TIME)
            if self.phase_timer <= 0:
                self._set_vanish(1.0)
                if self.teleport_removes:
                    self.removed.update(self.teleport_positions)
                    self._next_turn()
                else:
                    self.phase = "hold"
                    self.phase_timer = HOLD_TIME
        elif self.phase == "hold":
            self.phase_timer -= dt
            if self.phase_timer <= 0:
                self.phase = "appear"
                self.phase_timer = APPEAR_TIME
                for position in self.teleport_positions:
                    self.cards[position].flip_target = 0.0
        elif self.phase == "appear":
            self.phase_timer -= dt
            self._set_vanish(max(0.0, self.phase_timer) / APPEAR_TIME)
            if self.phase_timer <= 0:
                self._set_vanish(0.0)
                self._next_turn()
        self._publish_state(dt)

    # 作用：把魔女看到的牌桌广播给房间里的观战者（人类当魔女 = 全知视角）。
    # 输入：dt 经过秒数；force 是否立即发布
    # 输出：无。
    def _publish_state(self, dt, force=False):
        if self.session is None or self.game_id is None:
            return
        self._publish_timer += dt
        if not force and self._publish_timer < 0.2:
            return
        self._publish_timer = 0.0
        values = self.game.card_values()
        state = {
            "kind": "witch",
            "n": self.n,
            "mode": self.mode,
            "deck": self.deck,
            "values": list(values),
            "par": list(self.game.par),
            "first": self.first_position,
            "second": self.second_position,
            "pending": self.pending,
            "candidates": sorted(self.candidates),
            "revealed": sorted(self.revealed),
            "steps": self.game.step_count,
            "elapsed": round(self.elapsed, 2),
            "phase": self.phase,
            "over": self.phase == "over",
            "score": round(self.game.score(), 1)
            if self.phase == "over" else 0,
            "message": self.message,
        }
        role = "witch" if self.net else "solo"
        self.session.publish_state(self.game_id, role, state)
        if self.phase == "over" and not self._ended_published:
            self._ended_published = True
            self.session.end_game(self.game_id)

    # 作用：AI 选一张牌；需要魔女决定牌面时进入选择阶段。
    # 输入：无。
    # 输出：无。
    def _ai_pick(self):
        position = self.presenter.call('ai_pick')
        if position is None:                  # 联机：对手还没选
            self.message = f"等待 {self._peer()} 选牌…"
            return
        self.pending = position
        self.candidates = set(self.game.swap_candidates())
        if not self.candidates:
            self.message = (f"{self._peer()} 选了 {position} 号位"
                            "（无可换牌，直接翻开）")
            self._reveal()
            return
        self.witch_timer = self.reaction
        self.phase = "witch"
        self.message = (f"{self._peer()} 选了 {position} 号位："
                        "点一张可能出现在这里的牌")

    # 作用：翻开 AI 选的牌（人类换过的值生效），进入翻牌动画。
    # 输入：无。
    # 输出：无。
    def _reveal(self):
        position = self.pending
        value = self.presenter.call('reveal')
        cue = self.presenter.cue('flip')
        if cue is not None:
            position, value = cue.payload['position'], cue.payload['value']
        self.revealed.add(position)
        self.cards[position].flip_target = 1.0
        self.cards[position].num_alpha = 1.0
        self.shown = (position, value)
        self.memory.observe(position, value)
        if self.is_first:
            self.first_position = position
        else:
            self.second_position = position
        self.candidates = set()
        self.witch_timer = 0.0
        self.pending = None
        self.phase = "flip"
        self.phase_timer = FLIP_TIME
        self.message = f"{position} 号位翻开：{value}"

    # 作用：翻牌动画结束，进入停留阶段。
    # 输入：无。
    # 输出：无。
    def _after_flip(self):
        self.phase = "show"
        if self.custom_obs_time:
            self.phase_timer = max(
                0.05, self.obs_time * (0.5 if self.is_first else 1.0))
        else:
            self.phase_timer = FIRST_HOLD if self.is_first else LAST_HOLD

    # 作用：停留结束：第一张进入第二张；第二张结算。
    # 输入：无。
    # 输出：无。
    def _after_show(self):
        if self.is_first:
            self.is_first = False
            self.phase = "think"
            self.phase_timer = AI_THINK_DELAY
            self.message = f"{self._peer()} 正在选第二张…"
            return

        pair = (self.first_position, self.second_position)
        first_value, second_value = self.game.first_value, self.game.second_value
        matched = self.presenter.call('settle')
        if matched:
            if self.mode == "full":
                self.memory.prune(self.removed | set(pair))
        else:
            self.memory.pair(*pair, first_value, second_value)
        self.is_first = True
        self.first_position = None
        self.second_position = None
        self.teleport_positions = pair
        self.teleport_removes = bool(matched and self.mode == "full")
        if self.game.over:
            self.phase = "over"
            self.message = f"{self._peer()} 配成了"
            self._record()
            self._publish_state(0.0, force=True)
            return
        self.phase = "vanish"
        self.phase_timer = VANISH_TIME
        peer = self._peer()
        self.message = (f"{peer} 配上了，牌被收走…" if matched
                        else f"{peer} 没配上，你把牌收走…")

    # 作用：把本局得分记进最高分记录（每局只记一次）。
    # 输入：无。
    # 输出：无。
    def _record(self):
        if self.recorded or self.net or self.online or not self.record:
            self.recorded = True
            return
        self.recorded = True
        entry = {
            "score": round(self.game.score(), 2),
            "n": self.n,
            "t": self.reaction,
            "diff": self.difficulty,
            "diff_name": DIFFICULTY_NAMES[self.difficulty],
            "turns": self.game.step_count,
            "mode": self.mode,
        }
        self.new_record = records.record(
            f"witch_{self.mode}", entry)

    # 作用：房间里的单人魔女对局结算面板。
    # 输入：surface 画布；ui 缩放与字体上下文；width 画面宽度；height 画面高度
    # 输出：无。
    def _draw_online_overlay(self, surface, ui, width, height):
        panel = pygame.Rect(0, 0, ui.px(L["game.panel_w"]),
                            ui.px(L["game.panel_h"]))
        panel.center = (width // 2, height // 2)
        metrics.region(surface, panel, 'modes.classic.pygame.scene_witch.WitchScene._draw_online_overlay.359', ('game.panel_h', 'game.panel_w'))
        style.draw_panel(surface, panel, radius=ui.px(16))
        title = ui.font(metrics.LAYOUT['witch_scene.online_overlay.font_38'], bold=True).render(
            "本局得分", True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(title, title.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.title_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._draw_online_overlay.362', ('game.title_dy', 'witch_scene.online_overlay.font_38'))
        score = ui.font(metrics.LAYOUT['witch_scene.online_overlay.font_56'], bold=True).render(
            f"{self.game.score():,.0f}", True, style.C_ACCENT)
        _layout_rect = surface.blit(score, score.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.score_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._draw_online_overlay.366', ('game.btn_dy', 'game.btn_h', 'game.btn_w', 'game.score_dy', 'witch_scene.online_overlay.font_56'))
        mode_label = "完全配对" if self.mode == "full" else "单次配对"
        sub = (f"{self.game.step_count} 回合 · {self.n} 对 · "
               f"{mode_label} · 联机观战")
        text = ui.font(metrics.LAYOUT['witch_scene.online_overlay.font_20']).render(sub, True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(text, text.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.sub_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._draw_online_overlay.372', ('game.btn_dy', 'game.btn_h', 'game.btn_w', 'game.sub_dy', 'witch_scene.online_overlay.font_20'))
        button = pygame.Rect(0, 0, ui.px(L["game.btn_w"]),
                             ui.px(L["game.btn_h"]))
        button.center = (width // 2,
                         height // 2 + ui.px(L["game.btn_dy"]))
        metrics.region(surface, button, 'modes.classic.pygame.scene_witch.WitchScene._draw_online_overlay.378', ('game.btn_dy', 'game.btn_h', 'game.btn_w', 'witch_scene.online_overlay.button_font'))
        style.draw_button(surface, button, "返回房间", primary=True,
                          text_size=ui.px(metrics.LAYOUT['witch_scene.online_overlay.button_font']))
        self._room_button = button

    # 作用：联机的回合结算面板。
    # 输入：surface 画布；ui 缩放与字体上下文；width 画面宽度；height 画面高度
    # 输出：无。
    def _draw_net_overlay(self, surface, ui, width, height):
        panel = pygame.Rect(0, 0, ui.px(L["game.panel_w"]),
                            ui.px(L["game.panel_h"]))
        panel.center = (width // 2, height // 2)
        metrics.region(surface, panel, 'modes.classic.pygame.scene_witch.WitchScene._draw_net_overlay.387', ('game.panel_h', 'game.panel_w'))
        style.draw_panel(surface, panel, radius=ui.px(16))
        number = self.session.round if self.session is not None else 1
        title = ui.font(metrics.LAYOUT['witch_scene.net_overlay.font_38'], bold=True).render(
            f"第 {number} 回合结束", True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(title, title.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.title_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._draw_net_overlay.391', ('game.title_dy', 'witch_scene.net_overlay.font_38'))
        big = ui.font(metrics.LAYOUT['witch_scene.net_overlay.font_56'], bold=True).render(
            f"{self._peer()} 用了 {self.game.step_count} 回合",
            True, style.C_ACCENT)
        _layout_rect = surface.blit(big, big.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.score_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._draw_net_overlay.396', ('game.score_dy', 'witch_scene.net_overlay.font_56'))
        entry = (self.session.results.get(number, {})
                 if self.session is not None else {})
        elapsed = entry.get("time")
        sub = (f"用时 {elapsed:.1f} 秒" if elapsed is not None
               else "等待对手报成绩…")
        text = ui.font(metrics.LAYOUT['witch_scene.net_overlay.font_22']).render(sub, True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(text, text.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.sub_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._draw_net_overlay.404', ('game.sub_dy', 'witch_scene.net_overlay.font_22'))
        hint = ui.font(metrics.LAYOUT['witch_scene.net_overlay.font_20']).render(
            "点击继续", True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(hint, hint.get_rect(
            center=(width // 2, height // 2
                    + ui.px(L["game.btn_dy"] + 40))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._draw_net_overlay.408', ('game.btn_dy', 'witch_scene.net_overlay.font_20'))

    # 作用：设置传送特效的消失程度。
    # 输入：amount 消失动画进度
    # 输出：无。
    def _set_vanish(self, amount):
        for position in self.teleport_positions:
            if position in self.cards:
                self.cards[position].vanish = amount

    # 作用：传送结束，开始下一回合。
    # 输入：无。
    # 输出：无。
    def _next_turn(self):
        for position in self.teleport_positions:
            card = self.cards.get(position)
            if card is not None:
                card.vanish = 0.0
                card.flip = card.flip_target = 0.0
        self.revealed.clear()
        self.teleport_positions = ()
        self.teleport_removes = False
        self.shown = None
        self.first_position = None
        self.second_position = None
        self.presenter.call('begin_turn')
        self.phase = "think"
        self.phase_timer = AI_THINK_DELAY
        self.message = f"{self._peer()} 正在思考…"

    # 作用：处理鼠标 / 键盘事件。
    # 输入：event pygame 事件
    # 输出：无。
    def handle_event(self, event):
        if self._annotation_event(event):
            return
        if self._toggle_assist_event(event):
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.exit_to_menu = True
            return
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        if self.phase == "over":
            if self.net:
                self.advance = True
            elif self.online:
                self.exit_to_room = True
            else:
                self.exit_to_menu = True
            return
        if self.phase != "witch":
            return
        for position, rect in self.rects.items():
            if rect.collidepoint(event.pos) and position in self.candidates:
                self.presenter.call('choose_swap', target=position)
                self._reveal()
                return

    # 作用：处理标注相关事件；返回 True 表示事件已经被吃掉。
    # 输入：event pygame 事件
    # 输出：是否已处理该标注事件。
    def _annotation_event(self, event):
        return handle_annotation_event(
            self.marks, self.annotator, event, self.rects, self.removed,
            self.n, deck=self.deck, allow_open=self.phase != "over")

    # 作用：M 键开关辅助记忆；返回 True 表示事件已被吃掉。
    # 输入：event pygame 事件
    # 输出：是否已处理辅助记忆切换。
    def _toggle_assist_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_m:
            self.assist = not self.assist
            return True
        return False

    # 作用：辅助记忆只显示 AI 玩家实际获得的牌值信息。
    # 输入：无。
    # 输出：无。
    def _sync_memory_marks(self):
        if not self.assist:
            self.memory_marks.clear()
            return
        active = [position for position in range(1, 2 * self.n + 1)
                  if position not in self.removed]
        self.memory.complete(active, self.n)
        self.memory_marks.marks = self.memory.display_marks(
            self.deck, to_display)

    # 作用：画数字面板（由 App 统一画在最上层）。
    # 输入：surface 画布
    # 输出：无。
    def draw_annotator(self, surface):
        self.annotator.draw(surface, surface)

    # 作用：绘制整个场景。
    # 输入：surface 画布
    # 输出：无。
    def draw(self, surface):
        width, height = surface.get_size()
        style.fill_bg(surface)
        style.draw_table(surface, width, height)
        ui = metrics.Ui(width, height)

        witch = _witch_image(width)
        witch_top = height
        if witch is not None:
            overhang = int(witch.get_height()
                           * L["witch_art.overhang"] / 100.0)
            _layout_rect = surface.blit(witch, witch.get_rect(
                midbottom=(width // 2, height + overhang)))
            metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene.draw.507', ('witch_art.overhang',))
            witch_top = height + overhang - witch.get_height()

        top = ui.px(L["game.grid_top"])
        slots = layout.card_rects(2 * self.n, width, height, top)
        rects = list(slots)
        if rects and witch is not None:
            grid_bottom = max(rect.bottom for rect in rects)
            shift = max(0, grid_bottom
                        + ui.px(L["witch.grid_gap"]) - witch_top)
            grid_top = min(rect.top for rect in rects)
            shift = min(shift, max(
                0, grid_top - ui.px(L["witch.grid_keep"])))
            for rect in rects:
                rect.y -= shift
        self.rects = {index + 1: rect for index, rect in enumerate(rects)}

        values = self.game.card_values()
        for position, rect in self.rects.items():
            if position in self.removed:
                continue
            card = self.cards[position]
            card.value = values[position]
            card.fly = card.fly_target = 0.0
            metrics.region(surface, rect, 'modes.classic.pygame.scene_witch.WitchScene.draw.532' + ':' + str(position), ('game.grid_top', 'witch.grid_gap', 'witch.grid_keep', 'witch_art.overhang', 'game.card_gap', 'game.card_bottom', 'game.card_margin', 'game.card_scale'))
            style.draw_card(surface, card, rect, deck=self.deck)
            if position not in self.revealed and card.flip < 0.5:
                self._draw_ghost_value(surface, rect, card.value)

        self.marks.prune(self.removed)
        self.marks.draw(surface, self.rects, ui)
        self._sync_memory_marks()
        self.memory_marks.prune(self.removed)
        self.memory_marks.draw(surface, self.rects, ui)

        self._draw_marks(surface)
        self._draw_topbar(surface, width)
        if self.phase == "over":
            self._draw_overlay(surface, width, height)

    # 功能：给没翻开的牌画一个半透明数值（魔女的情报）。
        if self.connection_lost:
            overlay = pygame.Surface((width, height), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 120))
            surface.blit(overlay, (0, 0))
            text = ui.font(metrics.LAYOUT['witch_scene.draw.font_24'], bold=True).render(
                "对手已断开，正在返回房间…", True, (255, 210, 180))
            _layout_rect = surface.blit(text, text.get_rect(
                center=(width // 2, height // 2)))
            metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene.draw.554', ('witch_scene.draw.font_24',))
    # 作用：绘制未翻牌的半透明牌值。
    # 输入：surface 画布；rect 目标矩形；value 牌值或待设置值
    # 输出：无。
    def _draw_ghost_value(self, surface, rect, value):
        font = get_font(max(20, int(rect.width * 0.40)))
        text = font.render(str(value), True, (255, 240, 214))
        text.set_alpha(225)
        radius = max(16, int(rect.width * 0.20))
        plate = pygame.Surface((radius * 2, radius * 2),
                               pygame.SRCALPHA)
        pygame.draw.circle(plate, (12, 9, 16, 200),
                           (radius, radius), radius)
        surface.blit(plate, (rect.centerx - radius, rect.centery - radius))
        surface.blit(text, text.get_rect(center=rect.center))

    # 作用：画候选高亮、其余变暗、AI 选中的位置标记、传送特效。
    # 输入：surface 画布
    # 输出：无。
    def _draw_marks(self, surface):
        phase = self.phase
        if phase in ("vanish", "hold", "appear") and self.teleport_positions:
            t = 1.0
            if phase == "vanish":
                t = 1.0 - max(0.0, self.phase_timer) / VANISH_TIME
            elif phase == "appear":
                t = 1.0 - max(0.0, self.phase_timer) / APPEAR_TIME
            for position in self.teleport_positions:
                rect = self.rects.get(position)
                if rect is not None:
                    style.draw_teleport_fx(surface, rect, phase, t)
        if phase != "witch":
            return
        for position, rect in self.rects.items():
            if position in self.removed:
                continue
            if position in self.candidates:
                pygame.draw.rect(surface, style.C_ACCENT, rect, 4,
                                 border_radius=10)
            else:
                veil = pygame.Surface(rect.size, pygame.SRCALPHA)
                veil.fill((6, 5, 9, 150))
                surface.blit(veil, rect.topleft)
        if self.pending in self.rects and self.pending not in self.removed:
            pygame.draw.rect(surface, style.C_DANGER,
                             self.rects[self.pending], 5,
                             border_radius=10)

    # 作用：共用经典模式的提示和对局信息布局，保留换牌倒计时。
    # 输入：surface 画布；width 画面宽度
    # 输出：无。
    def _draw_topbar(self, surface, width):
        ui = metrics.Ui(width, surface.get_height())
        text = ui.font(L['classic.topbar.font_28'], bold=True).render(
            self.message, True, style.C_ACCENT)
        _layout_rect = surface.blit(text, text.get_rect(
            center=(width // 2, ui.px(L["game.msg_y"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._draw_topbar.603', ('game.msg_y', 'classic.topbar.font_28'))
        if self.phase == "witch" and self.reaction > 0:
            bar_w = ui.px(L["witch.bar_w"])
            bar_h = ui.px(L["witch.bar_h"])
            x = width // 2 - bar_w // 2
            y = ui.px(L["game.msg_y"]) + ui.px(L["witch.bar_dy"])
            metrics.region(surface, pygame.Rect(x, y, bar_w, bar_h), 'modes.classic.pygame.scene_witch.WitchScene._draw_topbar.610', ('game.msg_y', 'witch.bar_dy', 'witch.bar_h', 'witch.bar_w'))
            pygame.draw.rect(surface, style.C_BTN_SEC,
                             pygame.Rect(x, y, bar_w, bar_h),
                             border_radius=bar_h // 2)
            ratio = max(0.0, min(1.0, self.witch_timer / self.reaction))
            if ratio > 0:
                metrics.region(surface, pygame.Rect(x, y, int(bar_w * ratio), bar_h), 'modes.classic.pygame.scene_witch.WitchScene._draw_topbar.615', ('game.msg_y', 'witch.bar_dy', 'witch.bar_h', 'witch.bar_w'))
                pygame.draw.rect(
                    surface, style.C_ORANGE,
                    pygame.Rect(x, y, int(bar_w * ratio), bar_h),
                    border_radius=bar_h // 2)
        hint_text = getattr(self, "duel_label", None)
        if hint_text is None:
            hint_text = ("ESC 返回房间" if (self.net or self.online)
                         else "ESC 返回菜单")
        hint = ui.font(L['classic.topbar.font_16']).render(
            hint_text, True, style.C_TEXT_DIM)
        hint_rect = surface.blit(hint, (ui.px(L['hint.x']), ui.px(L['hint.y'])))
        metrics.region(surface, hint_rect,
                       'modes.classic.pygame.scene_witch.WitchScene.hud.exit',
                       ('classic.topbar.font_16', 'hint.x', 'hint.y'))

        name = self._peer() if self.net else DIFFICULTY_NAMES[self.difficulty]
        steps = f"步数: {self.game.step_count}"
        if self.mode == "full":
            cleared = self.n - self.game.remaining() // 2
            steps += f" · 已消除: {cleared}/{self.n}"
        rows = [
            (name, 'classic.topbar.font_20', style.C_ACCENT),
            (steps, 'classic.topbar.font_22', style.C_TEXT),
            (f"秒表: {self.elapsed:.1f} s", 'classic.topbar.font_18', style.C_ACCENT),
        ]
        if self.net:
            number = self.session.round if self.session is not None else 1
            rows.append((f"第 {number} 回合", 'classic.topbar.font_18', style.C_TEXT_DIM))
            results = self.session.results if self.session is not None else {}
            for round_number in sorted(results):
                result = results[round_number]
                elapsed = result.get('time')
                if elapsed is not None:
                    rows.append((f"第 {round_number} 回合: {result['turns']} 步 · "
                                 f"{elapsed:.1f} s",
                                 'classic.topbar.font_18', style.C_TEXT_DIM))
        pad = ui.px(L['game.info_pad'])
        y = ui.px(L['game.info_y'])
        step = ui.px(L['game.info_dy'])
        for index, (label, font_key, colour) in enumerate(rows):
            text = ui.font(L[font_key], bold=True).render(label, True, colour)
            rect = surface.blit(text, (width - text.get_width() - pad,
                                       y + index * step))
            metrics.region(surface, rect,
                           f'modes.classic.pygame.scene_witch.WitchScene.hud.info.{index}',
                           (font_key, 'game.info_pad', 'game.info_y', 'game.info_dy'))

    # 作用：结束遮罩。
    # 输入：surface 画布；width 画面宽度；height 画面高度
    # 输出：无。
    def _draw_overlay(self, surface, width, height):
        ui = metrics.Ui(width, height)
        veil = pygame.Surface((width, height), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 210))
        surface.blit(veil, (0, 0))
        if self.net:
            self._draw_net_overlay(surface, ui, width, height)
            return
        if self.online:
            self._draw_online_overlay(surface, ui, width, height)
            return
        panel = pygame.Rect(0, 0, ui.px(L["game.panel_w"]),
                            ui.px(L["game.panel_h"]))
        panel.center = (width // 2, height // 2)
        plate = pygame.Surface(panel.size, pygame.SRCALPHA)
        plate.fill((22, 16, 30, 236))
        _layout_rect = surface.blit(plate, panel.topleft)
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._draw_overlay.648', ('game.panel_h', 'game.panel_w'))
        metrics.region(surface, panel, 'modes.classic.pygame.scene_witch.WitchScene._draw_overlay.649', ('game.panel_h', 'game.panel_w'))
        style.draw_panel(surface, panel, radius=ui.px(16))

        title = ui.font(metrics.LAYOUT['witch_scene.overlay.font_40'], bold=True).render(
            "本局得分", True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(title, title.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.title_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._draw_overlay.653', ('game.title_dy', 'witch_scene.overlay.font_40'))
        score = ui.font(metrics.LAYOUT['witch_scene.overlay.font_58'], bold=True).render(
            f"{self.game.score():,.0f}", True, style.C_ACCENT)
        _layout_rect = surface.blit(score, score.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.score_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._draw_overlay.657', ('game.score_dy', 'witch_scene.overlay.font_58'))
        mode_label = "完全配对" if self.mode == "full" else "单次配对"
        opponent = ("联机" if self.net
                    else DIFFICULTY_NAMES[self.difficulty])
        sub = (f"{self._peer()} 用掉 {self.game.step_count} 回合 · "
               f"反应 {self.reaction:g} 秒 · "
               f"{opponent} · {mode_label}")
        if self.new_record:
            sub += " · 新纪录"
        text = ui.font(metrics.LAYOUT['witch_scene.overlay.font_22']).render(sub, True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(text, text.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.sub_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._draw_overlay.668', ('game.sub_dy', 'witch_scene.overlay.font_22'))
        hint = ui.font(metrics.LAYOUT['witch_scene.overlay.font_22']).render(
            "点击任意处返回主菜单" if self.net else "点击任意处返回设置",
            True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(hint, hint.get_rect(
            center=(width // 2, height // 2
                    + ui.px(L["game.btn_dy"] + 40))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_witch.WitchScene._draw_overlay.673', ('game.btn_dy', 'witch_scene.overlay.font_22'))

