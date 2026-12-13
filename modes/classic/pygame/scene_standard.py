"""主游戏场景：玩家点两张牌，配成一对；完全配对要清空整桌。

单次配对（``single``）：配成一对就结束；完全配对（``full``）：配对成功后
那一对会被收走，清空全部 n 对才结束。两种模式都没有回合上限，结算面板只
显示本局得分（快了分高）。

牌局走新引擎的 ``modes.classic.pygame.controller.MainGame``（评测机 + 手动玩家端口 +
魔女端口）；本文件只管点击、动画和显示。
"""
import os

import pygame
from game.presentation import display_surface
from game import assets, layout, metrics, style
from game.annotate import (AnnotationPicker, CardMarks, handle_annotation_event,
                           to_display)
from game.card import Card
from modes.memory import CardMemory
from game.config import DIFFICULTY_NAMES
from modes.classic.judge.game import MainGame
from game.fonts import get_font
from game.paths import asset_path
from game.replay import ReplayRecorder
from game.timeline import STRICT_BUFFER, anim_scale, phase_duration
from scoring import records
from modes.presentation import ModePresenter

L = metrics.LAYOUT
_WITCH_CACHE = {}


# 作用：在牌阵上方画魔女（探出半个身子）。
# 输入：surface 画布；width 画面宽度；height 画面高度；cards_top 牌阵顶部
# 输出：无。
def _draw_witch_overlay(surface, width, height, cards_top):
    key = (width, height, L["witch.w"])
    if key not in _WITCH_CACHE:
        img = None
        path = asset_path("images", "witch_top.png")
        if os.path.exists(path):
            try:
                raw = pygame.image.load(path).convert_alpha()
                w = int(width * L["witch.w"] / 100.0)
                h = int(raw.get_height() * w / raw.get_width())
                img = pygame.transform.smoothscale(raw, (w, h))
            except Exception:
                img = None
        _WITCH_CACHE[key] = img
    img = _WITCH_CACHE[key]
    if not img:
        return
    k = width / 1440.0
    x = width // 2 + int(L["witch.dx"] * k)
    y = cards_top - img.get_height() + int(L["witch.dy"] * k)
    _layout_rect = surface.blit(img, img.get_rect(midtop=(x, y)))
    metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.._draw_witch_overlay.53', ('witch.dx', 'witch.dy', 'witch.w'))


# 作用：单次 / 完全配对主游戏：点击选牌、动画、结算。
# 输入：n 卡牌对数；obs_time 观察秒数；difficulty 难度下标；seed 随机种子；deck 牌组样式；strict 严格计时开关；mode 游戏模式；game 对局控制器；net 联机开关；session 联机会话；reaction 反应秒数；online 房间广播开关；game_id 房间对局标识；assist 辅助记忆开关；timed 决策限时开关；record 回放开关；agent_player_match 代理玩家开关
# 输出：StandardScene 实例。
class StandardScene:
    """单次 / 完全配对主游戏：点击选牌、动画、结算。"""

    @property
    # 作用：读取牌阵顶部位置。
    # 输入：无。
    # 输出：牌阵顶部坐标。
    def grid_top(self):
        return (L["game.grid_top"] if self._grid_top_override is None
                else self._grid_top_override)

    @grid_top.setter
    # 作用：设置牌阵顶部覆盖值。
    # 输入：value 顶部坐标覆盖值。
    # 输出：无。
    def grid_top(self, value):
        self._grid_top_override = value

    # 作用：开一局。
    # 输入：n 卡牌对数；obs_time 观察秒数；difficulty 难度下标；seed 随机种子；deck 牌组样式；strict 严格计时开关；mode 游戏模式；game 对局控制器；net 联机开关；session 联机会话；reaction 反应秒数；online 房间广播开关；game_id 房间对局标识；assist 辅助记忆开关；timed 决策限时开关；record 回放开关；agent_player_match 代理玩家开关
    # 输出：无。
    def __init__(self, n, obs_time=2.0, difficulty=4, seed=0, deck=0,
                 strict=False, mode="single", game=None, net=False,
                 session=None, reaction=3.0, online=False, game_id=None,
                 assist=False, timed=False, record=True, agent_player_match=False):
        self.agent_player_match = bool(agent_player_match)
        self.n = n
        self.obs_time = obs_time
        self.difficulty = difficulty
        self.deck = deck
        self.strict = strict
        self.mode = mode
        self.seed = seed
        self.net = net
        self.online = online
        self.session = session
        self.game_id = game_id
        self.reaction = reaction
        self.timed = bool(timed)
        self.record = bool(record)
        self.decision = 0.0
        self._grid_top_override = None
        self.marks = CardMarks()               # 卡牌幽灵数字（右键标注）
        self.annotator = AnnotationPicker()
        self.assist = bool(assist)             # 辅助记忆（自动标注）
        self.memory = CardMemory()             # 玩家侧记忆 U / P / D
        self.memory_marks = CardMarks(colour=(150, 210, 255))
        self.advance = False
        self.exit_to_menu = False
        self.exit_to_room = False
        self.connection_lost = False
        self.lost_timer = 0.0
        self._net_match_seen = bool(session is not None
                                    and getattr(session, "match_id", None))
        self._injected_game = game
        self.show_witch = True
        self.show_stats = True
        self._publish_timer = 0.0
        self._start_game()

    # 作用：录像里真人一方的名字。
    # 输入：无。
    # 输出：当前用户显示名称。
    def _human_name(self):
        if self.session is not None:
            return self.session.my_name()
        return "你"

    # 作用：重开一局（换一个种子）。
    # 输入：无。
    # 输出：无。
    def _start_game(self):
        if self._injected_game is not None:
            self.game = self._injected_game
            self._injected_game = None
        else:
            recorder = ReplayRecorder(
                getattr(self, "replay_kind", "classic"),
                self.n, self.mode, deck=self.deck,
                difficulty=self.difficulty,
                players=[self._human_name(),
                         f"魔女·{DIFFICULTY_NAMES[self.difficulty]}"],
                extra={"online": bool(self.net or self.online),
                       "human_side": "player",
                       "obs_time": self.obs_time})
            self.game = MainGame(self.n, difficulty=self.difficulty,
                                 seed=self.seed, obs_time=self.obs_time,
                                 strict=self.strict, mode=self.mode,
                                 deck=self.deck, recorder=recorder if self.record else None,
                                  agent_match=self.agent_player_match)
        self.presenter = ModePresenter(self.game)
        self.cards = {position: Card(position)
                      for position in range(1, 2 * self.n + 1)}
        self.rects = {}
        self.removed = set()
        self.marks.clear()
        self.annotator.close()
        self.memory.clear()
        self.memory_marks.clear()
        self.phase = "idle"
        self.debug = getattr(self, "debug", False)
        self.first_pos = None
        self.second_pos = None
        self.first_val = None
        self.second_val = None
        self.waiting_pos = None
        self.waiting_second = False
        self.decision = 0.0
        self.timer = 0.0
        self.anim_t = 0.0
        self.flip_elapsed = 0.0
        self.matched = False
        self.won = False
        self.elapsed = 0.0
        self.run_started = False
        self.recorded = False
        self.new_record = False
        self._publish_timer = 0.0
        self._ended_published = False
        self.debug_snapshot = self.game.card_values()
        self._sync_anim_scale()
        self._sync_cards()

    # 作用：联机时对手的昵称。
    # 输入：无。
    # 输出：联机对手昵称；无会话时为“魔女”。
    def _peer(self):
        if self.session is not None:
            return self.session.peer_name()
        return "魔女"

    # 作用：观察时间越短动画越快。
    # 输入：无。
    # 输出：无。
    def _sync_anim_scale(self):
        self.anim_scale = anim_scale(self.obs_time)
        for card in self.cards.values():
            card.speed_scale = 1.0 / self.anim_scale

    # 作用：把魔女当前的牌值同步到卡牌对象（背面朝上时不会露出来）。
    # 输入：无。
    # 输出：无。
    def _sync_cards(self):
        values = self.game.card_values()
        for position, card in self.cards.items():
            if position < len(values):
                card.value = values[position]

    # 作用：重新开一局。
    # 输入：无。
    # 输出：无。
    def restart(self):
        self.seed += 1
        self._start_game()

    # 作用：处理鼠标事件。
    # 输入：event pygame 事件
    # 输出：无。
    def handle_event(self, event):
        if self._annotation_event(event):
            return
        if self._toggle_assist_event(event):
            return
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        if self.phase == "over":
            width, height = display_surface().get_size()
            buttons = self._over_buttons(width, height)
            if "room" in buttons:
                if buttons["room"].collidepoint(event.pos):
                    self.exit_to_room = True
                return
            if "advance" in buttons:
                if buttons["advance"].collidepoint(event.pos):
                    self.advance = True
                return
            if buttons["restart"] is None:
                if buttons["menu"].collidepoint(event.pos):
                    self.exit_to_menu = True
                return
            if buttons["restart"].collidepoint(event.pos):
                self.restart()
            elif buttons["menu"].collidepoint(event.pos):
                self.exit_to_menu = True
            return
        if self.phase == "net_wait":
            return
        self._handle_card_click(event.pos)

    # 作用：计算绘制和点击检测共用的牌阵矩形。
    # 输入：width 画面宽度；height 画面高度
    # 输出：按牌位排列的矩形列表。
    def _card_rects(self, width, height):
        """Return the board geometry shared by drawing and pointer handling."""
        return layout.card_rects(
            2 * self.n, width, height,
            metrics.Ui(width, height).px(self.grid_top))

    # 作用：把点击坐标换成卡牌位置。
    # 输入：pos 鼠标坐标
    # 输出：无。
    def _handle_card_click(self, pos):
        if self.phase not in ("idle", "waiting_j"):
            return
        surface = display_surface()
        width, height = surface.get_size()
        rects = self._card_rects(width, height)
        for index, rect in enumerate(rects):
            if rect.collidepoint(pos):
                self._select_card(index + 1)
                return

    # 作用：右键标注用的牌位矩形（还没画过就现算一份）。
    # 输入：无。
    # 输出：牌位到标注矩形的映射。
    def _annotation_rects(self):
        if self.rects:
            return self.rects
        surface = display_surface()
        if surface is None:
            return {}
        width, height = surface.get_size()
        rects = self._card_rects(width, height)
        return {index + 1: rect for index, rect in enumerate(rects)}

    # 作用：处理标注相关事件；返回 True 表示事件已经被吃掉。
    # 输入：event pygame 事件
    # 输出：是否已处理该标注事件。
    def _annotation_event(self, event):
        return handle_annotation_event(
            self.marks, self.annotator, event,
            self._annotation_rects(), self.removed, self.n,
            deck=self.deck, allow_open=self.phase != "over")

    # 作用：辅助记忆用哪份记忆（子类可以换成自己的）。
    # 输入：无。
    # 输出：当前视图的卡牌记忆对象。
    def _memory(self):
        return self.memory

    # 作用：M 键开关辅助记忆；返回 True 表示事件已被吃掉。
    # 输入：event pygame 事件
    # 输出：是否已处理辅助记忆切换。
    def _toggle_assist_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_m:
            self.assist = not self.assist
            return True
        return False

    # 画之前先按整套牌“每个值两张”补全只剩 1 / 2 张未知牌的局面。
    # 作用：按玩家侧记忆刷新蓝色幽灵数字（关掉辅助记忆就清空）。
    # 输入：无。
    # 输出：无。
    def _sync_memory_marks(self):
        if not self.assist:
            self.memory_marks.clear()
            return
        memory = self._memory()
        active = [position for position in range(1, 2 * self.n + 1)
                  if position not in self.removed]
        memory.complete(active, self.n)
        self.memory_marks.marks = memory.display_marks(self.deck, to_display)

    # 作用：画幽灵数字：先手动标注，再辅助记忆。
    # 输入：surface 画布
    # 输出：无。
    def _draw_annotations(self, surface):
        self._sync_memory_marks()
        self.marks.prune(self.removed)
        self.marks.draw(surface, self.rects, metrics.Ui(*surface.get_size()))
        self.memory_marks.prune(self.removed)
        self.memory_marks.draw(surface, self.rects,
                               metrics.Ui(*surface.get_size()))

    # 作用：画数字面板（由 App 统一画在最上层，免得被子类遮罩盖住）。
    # 输入：surface 画布
    # 输出：无。
    def draw_annotator(self, surface):
        self.annotator.draw(surface, surface)

    # 作用：反应时间用完：Agent 或计时器提交一个玩家牌位输入。
    # 输入：无。
    # 输出：无。
    def _auto_pick(self):
        if self.agent_player_match:
            position = self.game.agent_position()
        else:
            position = self.presenter.call('timeout_position')
        if position is None:
            return
        self.decision = 0.0
        self._select_card(position)

    # 作用：选一张牌：第一张进入翻牌动画，第二张翻完结算。
    # 输入：position 卡牌位置
    # 输出：无。
    def _select_card(self, position):
        if not self.game.is_playable(position):
            return
        if self.phase == "idle":
            if not self.run_started:
                self.run_started = True
                self.elapsed = 0.0
            value = self.presenter.call('pick', position=position)
            if value is None:
                self.waiting_pos = position
                self.waiting_second = False
                self.phase = "net_wait"
                return
            self._begin_flip(position, value)
        elif self.phase == "waiting_j":
            value = self.presenter.call('pick', position=position)
            if value is None:
                self.waiting_pos = position
                self.waiting_second = True
                self.phase = "net_wait"
                return
            self._begin_flip(position, value, second=True)

    # 作用：拿到了牌值，开始翻这张牌。
    # 输入：position 卡牌位置；value 牌值或待设置值；second 次个位置或次张标记
    # 输出：无。
    def _begin_flip(self, position, value, second=False):
        cue = self.presenter.cue('flip')
        if cue is not None and cue.payload['position'] == position:
            position = cue.payload['position']
            value = cue.payload['value']
            second = cue.payload['second']
        self._sync_cards()
        if not second:
            self.first_pos = position
            self.first_val = value
            self.flip_elapsed = 0.0
            self.phase = "flip1"
        else:
            self.second_pos = position
            self.second_val = value
            self.phase = "flip2"
        self.cards[position].flip_target = 1.0
        self.cards[position].num_alpha = 1.0
        self.decision = 0.0
        # 翻开的牌进入玩家侧记忆（辅助记忆据此自动标注）。
        self.memory.observe(position, value)

    # 作用：联机对手掉线 / 离开时，冻结对局并在 2 秒后回房间。
    # 输入：dt 经过秒数
    # 输出：True 表示这一帧不用再推进。
    def _check_connection(self, dt):
        if not self.net or self.session is None:
            return False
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

    # 作用：推进动画和阶段。
    # 输入：dt 经过秒数
    # 输出：无。
    def update(self, dt):
        if self._check_connection(dt):
            return
        if self.run_started and self.phase != "over":
            self.elapsed += dt

        half = max(0.05, self.obs_time * 0.5)
        for card in self.cards.values():
            if (self.strict and card.flip >= 0.99
                    and card.flip_target >= 0.99):
                card.num_timer += dt
                k = min(1.0, max(0.0, (card.num_timer - half) / half))
                card.num_alpha = 1.0 - k
            elif card.flip <= 0.01:
                card.num_timer = 0.0
                card.num_alpha = 1.0
            card.update(dt)

        if ((self.net or self.timed) and self.phase in ("idle", "waiting_j")
                and self.game.phase in ("first", "second")):
            self.decision += dt
            if self.reaction > 0 and self.decision >= self.reaction:
                self._auto_pick()
        if self.phase == "net_wait":
            value = self.presenter.call('resume')
            if value is not None:
                self._begin_flip(self.waiting_pos, value,
                                 second=self.waiting_second)
                self.waiting_pos = None
        elif self.phase == "idle" and self.game.phase == "head":
            if self.presenter.call('resume_head'):          # 对手开下一回合了
                self._sync_cards()
        if self.phase in ("flip1", "flip2"):
            self.flip_elapsed += dt
        if self.phase == "flip1":
            if self.cards[self.first_pos].flip >= 0.999:
                self.phase = "waiting_j"
        elif self.phase == "flip2":
            if self.cards[self.second_pos].flip >= 0.999:
                self._finish_turn()
        elif self.phase == "observing":
            self.timer += dt
            second_blank = (self.second_pos is None
                            or self.cards[self.second_pos].num_alpha
                            <= 0.001)
            need = self.obs_time + (STRICT_BUFFER if self.strict else 0.0)
            if self.timer >= need and (not self.strict or second_blank):
                self.phase = "vanish"
                self.anim_t = 0.0
        elif self.phase in ("vanish", "hold", "appear"):
            self.anim_t += dt
            duration = phase_duration(self.phase, self.anim_scale)
            k = min(1.0, self.anim_t / duration) if duration else 1.0
            if self.phase == "vanish":
                for pos in (self.first_pos, self.second_pos):
                    self.cards[pos].vanish = k
                if k >= 1.0:
                    if self.matched:
                        self._commit_removal()
                    else:
                        for pos in (self.first_pos, self.second_pos):
                            card = self.cards[pos]
                            card.flip = card.flip_target = 0.0
                            card.vanish = 1.0
                        self.phase = "hold"
                        self.anim_t = 0.0
            elif self.phase == "hold":
                if k >= 1.0:
                    self.phase = "appear"
                    self.anim_t = 0.0
            else:
                for pos in (self.first_pos, self.second_pos):
                    self.cards[pos].vanish = 1.0 - k
                if k >= 1.0:
                    self._finish_move()
        self._publish_state(dt)

    # 和玩家屏幕保持一致——只有当前正面朝上的牌才发真值，其余发 0， 已收走的发 -1，这样观战看到的是真人玩家视角。
    # 作用：把「玩家看到的样子」广播给房间里的观战者。
    # 输入：dt 经过秒数；force 是否立即发布
    # 输出：无。
    def _publish_state(self, dt, force=False):
        if self.session is None or self.game_id is None:
            return
        self._publish_timer += dt
        if not force and self._publish_timer < 0.2:
            return
        self._publish_timer = 0.0
        size = 2 * self.n
        values = []
        for position in range(size + 1):
            if position == 0:
                values.append(0)
            elif position in self.removed:
                values.append(-1)
            else:
                card = self.cards.get(position)
                if card is not None and card.flip >= 0.5:
                    values.append(card.value)
                else:
                    values.append(0)
        state = {
            "kind": "classic",
            "n": self.n,
            "mode": self.mode,
            "deck": self.deck,
            "values": values,
            "first": self.first_pos,
            "second": self.second_pos,
            "first_value": self.first_val,
            "second_value": self.second_val,
            "steps": self.game.step_count,
            "elapsed": round(self.elapsed, 2),
            "phase": self.phase,
            "over": self.phase == "over",
            "score": round(self.game.score(), 1)
            if self.phase == "over" else 0,
            "message": self._state_message(),
        }
        role = "player" if self.net else "solo"
        self.session.publish_state(self.game_id, role, state)
        if self.phase == "over" and not self._ended_published:
            self._ended_published = True
            self.session.end_game(self.game_id)

    # 作用：给观战页的一句话状态。
    # 输入：无。
    # 输出：房间广播使用的状态字典。
    def _state_message(self):
        if self.phase == "over":
            return "本局结束"
        if self.game.phase == "head":
            return "等待对手开下一回合…"
        if self.phase == "idle":
            return "玩家正在选第一张牌"
        if self.phase == "waiting_j":
            return "玩家正在选第二张牌"
        if self.phase in ("flip1", "flip2"):
            return "翻牌中…"
        if self.phase == "observing":
            return f"观察中（{max(0.0, self.obs_time - self.timer):.1f} 秒）"
        if self.phase in ("vanish", "hold"):
            return "魔女正在施法…"
        if self.phase == "appear":
            return "卡牌已放回"
        return ""

    # 作用：第二张翻完：结算，决定进入观察还是直接结束。
    # 输入：无。
    # 输出：无。
    def _finish_turn(self):
        self.matched = bool(self.presenter.call('settle'))
        self._remember_turn()
        self.won = self.game.won
        self.debug_snapshot = self.game.card_values()
        if self.game.over:
            self.phase = "over"
            self._record()
            self._publish_state(0.0, force=True)
            return
        self.phase = "observing"
        self.timer = (self.flip_elapsed if self.strict else 0.0)

    # 作用：本回合没配上时，两张牌记成一组 P（魔女可能把它们对换）。
    # 输入：无。
    # 输出：无。
    def _remember_turn(self):
        if (not self.matched and self.first_pos is not None
                and self.second_pos is not None
                and self.first_val is not None
                and self.second_val is not None):
            self.memory.pair(self.first_pos, self.second_pos,
                             self.first_val, self.second_val)

    # 作用：完全配对：把这一对收走（放占位框）。
    # 输入：无。
    # 输出：无。
    def _commit_removal(self):
        self.decision = 0.0
        cue = self.presenter.cue('remove')
        pair = (tuple(cue.payload['positions']) if cue is not None
                else (self.first_pos, self.second_pos))
        self.removed.update(pair)
        self.marks.prune(self.removed)
        self.memory.prune(self.removed)
        for position in pair:
            card = self.cards[position]
            card.flip = card.flip_target = 0.0
            card.fly = card.fly_target = 0.0
            card.vanish = 0.0
        self.debug_snapshot = self.game.card_values()
        self.first_pos = self.second_pos = None
        self.first_val = self.second_val = None
        self.matched = False
        self.phase = "idle"

    # 作用：收拾本回合，回到可点击状态。
    # 输入：无。
    # 输出：无。
    def _finish_move(self):
        self.decision = 0.0
        self.debug_snapshot = self.game.card_values()
        self.first_pos = self.second_pos = None
        self.first_val = self.second_val = None
        self.matched = False
        self.phase = "idle"

    # 作用：把本局得分记进最高分记录（每局只记一次；联机不记）。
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
            "t": self.obs_time,
            "diff": self.difficulty,
            "diff_name": DIFFICULTY_NAMES[self.difficulty],
            "steps": self.game.step_count,
            "mode": self.mode,
        }
        self.new_record = records.record(self.mode, entry)

    # 作用：画整个场景。
    # 输入：surface 画布
    # 输出：无。
    def draw(self, surface):
        width, height = surface.get_size()
        style.fill_bg(surface)
        style.draw_table(surface, width, height)

        rects = self._card_rects(width, height)
        self.rects = {index + 1: rect for index, rect in enumerate(rects)}
        order = sorted(self.cards,
                       key=lambda pos: 0 if self.cards[pos].fly < 0.01 else 1)
        for position in order:
            if position in self.removed:
                self._draw_placeholder(surface, self.rects[position])
            else:
                metrics.region(surface, self.rects[position], 'modes.classic.pygame.scene_standard.StandardScene.draw.598' + ':' + str(position), ('game.grid_top', 'game.card_gap', 'game.card_bottom', 'game.card_margin', 'game.card_scale'))
                style.draw_card(surface, self.cards[position],
                                self.rects[position], deck=self.deck,
                                back=assets.BACK_SIMPLE)

        self._draw_annotations(surface)

        if self.phase in ("vanish", "hold", "appear") and self.first_pos:
            duration = phase_duration(self.phase, self.anim_scale)
            t = min(1.0, self.anim_t / duration) if duration else 1.0
            for pos in (self.first_pos, self.second_pos):
                style.draw_teleport_fx(surface, self.rects[pos],
                                       self.phase, t)

        if self.show_witch:
            _draw_witch_overlay(surface, width, height,
                                min(rect.y for rect in self.rects.values()))
        if self.debug:
            self._draw_debug(surface)
        self._draw_topbar(surface, width)

        if self.phase == "over":
            self._draw_overlay(surface, width, height)
        if self.connection_lost:
            ui = metrics.Ui(width, height)
            text = ui.font(metrics.LAYOUT['classic.draw.font_24'], bold=True).render(
                "对手已断开，正在返回房间…", True, (255, 210, 180))
            veil = pygame.Surface((width, height), pygame.SRCALPHA)
            veil.fill((0, 0, 0, 120))
            surface.blit(veil, (0, 0))
            _layout_rect = surface.blit(text, text.get_rect(
                center=(width // 2, height // 2)))
            metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene.draw.627', ('classic.draw.font_24',))

    # 作用：调试模式下把每张牌的真实数值画在角上。
    # 输入：surface 画布
    # 输出：无。
    def _draw_debug(self, surface):
        for position, rect in self.rects.items():
            if position in self.removed:
                continue
            value = self.debug_snapshot[position]
            radius = max(10, int(rect.width * 0.20))
            plate = pygame.Surface(rect.size, pygame.SRCALPHA)
            pygame.draw.circle(plate, (0, 0, 0, 155),
                               (rect.width // 2, rect.height // 2),
                               radius)
            surface.blit(plate, rect.topleft)
            font = get_font(max(14, int(rect.width * 0.26)), bold=True)
            text = font.render(str(value), True, style.C_DEBUG)
            surface.blit(text, text.get_rect(center=rect.center))

    # 作用：完全配对里被收走的格子画一个占位框。
    # 输入：surface 画布；rect 目标矩形
    # 输出：无。
    def _draw_placeholder(self, surface, rect):
        size = rect.size
        plate = pygame.Surface(size, pygame.SRCALPHA)
        pygame.draw.rect(plate, (*style.C_TEXT_DIM, 24), plate.get_rect(),
                         border_radius=10)
        pygame.draw.rect(plate, (*style.C_TEXT_DIM, 78), plate.get_rect(), 1,
                         border_radius=10)
        cx, cy = size[0] // 2, size[1] // 2
        half = max(5, int(rect.width * 0.075))
        pygame.draw.polygon(plate, (*style.C_TEXT_DIM, 120),
                            [(cx, cy - half), (cx + half, cy),
                             (cx, cy + half), (cx - half, cy)], 1)
        surface.blit(plate, rect.topleft)

    # 作用：顶部提示：当前该做什么、步数、计时。
    # 输入：surface 画布；width 画面宽度
    # 输出：无。
    def _draw_topbar(self, surface, width):
        ui = metrics.Ui(width, surface.get_height())
        message = ""
        if self.game.phase == "head":
            message = "等待对手开下一回合…"
        elif self.phase == "idle":
            message = "请选择第一张牌"
        elif self.phase == "waiting_j":
            message = "请翻第二张牌"
        if ((self.net or self.timed) and self.reaction > 0
                and self.phase in ("idle", "waiting_j")
                and self.game.phase in ("first", "second")):
            left = max(0.0, self.reaction - self.decision)
            message += f"（剩余 {left:.1f} 秒）"
        elif self.phase == "net_wait":
            message = "等待对手换牌…"
        elif self.phase == "observing":
            remain = max(0.0, self.obs_time - self.timer)
            message = f"观察时间：{remain:.1f} 秒"
        elif self.phase in ("vanish", "hold"):
            message = (f"{self._peer()} 正在施法…" if self.net
                       else "魔女正在施法…")
        elif self.phase == "appear":
            message = "卡牌已放回"
        elif self.phase in ("flip1", "flip2"):
            message = "翻牌中…"
        if message:
            font = ui.font(metrics.LAYOUT['classic.topbar.font_28'], bold=True)
            text = font.render(message, True, style.C_ACCENT)
            _layout_rect = surface.blit(text, text.get_rect(
                center=(width // 2, ui.px(L["game.msg_y"]))))
            metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_topbar.691', ('classic.topbar.font_28', 'game.msg_y'))

        hint_text = getattr(self, "duel_label", None)
        if hint_text is None:
            hint_text = ("ESC 返回房间" if (self.net or self.online)
                         else "ESC 返回菜单")
        hint = ui.font(metrics.LAYOUT['classic.topbar.font_16']).render(
            hint_text, True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(hint, (ui.px(L["hint.x"]), ui.px(L["hint.y"])))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_topbar.697', ('classic.topbar.font_16', 'hint.x', 'hint.y'))

        if not self.show_stats:
            return
        pad = ui.px(L["game.info_pad"])
        y = ui.px(L["game.info_y"])
        step = ui.px(L["game.info_dy"])
        name = (self._peer() if self.net
                else DIFFICULTY_NAMES[self.difficulty])
        diff = ui.font(metrics.LAYOUT['classic.topbar.font_20'], bold=True).render(name, True, style.C_ACCENT)
        _layout_rect = surface.blit(diff, (width - diff.get_width() - pad, y))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_topbar.707', ('classic.topbar.font_20', 'game.info_pad', 'game.info_y'))

        if self.mode == "full":
            text = (f"步数: {self.game.step_count} · "
                    f"已消除: {self.game.cleared_pairs()}/{self.n}")
        else:
            text = f"步数: {self.game.step_count}"
        steps = ui.font(metrics.LAYOUT['classic.topbar.font_22'], bold=True).render(text, True, style.C_TEXT)
        _layout_rect = surface.blit(steps, (width - steps.get_width() - pad, y + step))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_topbar.715', ('classic.topbar.font_22', 'classic.topbar.font_28', 'game.info_dy', 'game.info_pad', 'game.info_y'))

        timer = ui.font(metrics.LAYOUT['classic.topbar.font_18'], bold=True).render(
            f"秒表: {self.elapsed:.1f} s", True, style.C_ACCENT)
        _layout_rect = surface.blit(timer, (width - timer.get_width() - pad, y + 2 * step))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_topbar.719', ('classic.topbar.font_18', 'game.info_dy', 'game.info_pad', 'game.info_y'))

    # 作用：联机的回合结算面板（不计分，只有继续）。
    # 输入：surface 画布；ui 缩放与字体上下文；width 画面宽度；height 画面高度
    # 输出：无。
    def _draw_net_overlay(self, surface, ui, width, height):
        panel = pygame.Rect(0, 0, ui.px(L["game.panel_w"]),
                            ui.px(L["game.panel_h"]))
        panel.center = (width // 2, height // 2)
        metrics.region(surface, panel, 'modes.classic.pygame.scene_standard.StandardScene._draw_net_overlay.726', ('game.panel_h', 'game.panel_w'))
        style.draw_panel(surface, panel, radius=ui.px(18))
        number = self.session.round if self.session is not None else 1
        title = ui.font(metrics.LAYOUT['classic.net_overlay.font_38'], bold=True).render(
            f"第 {number} 回合结束", True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(title, title.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.title_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_net_overlay.730', ('classic.net_overlay.font_38', 'game.title_dy'))
        turns = self.game.step_count
        big = ui.font(metrics.LAYOUT['classic.net_overlay.font_56'], bold=True).render(
            f"{turns} 回合", True, style.C_ACCENT)
        _layout_rect = surface.blit(big, big.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.score_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_net_overlay.735', ('classic.net_overlay.font_56', 'game.score_dy'))
        entry = (self.session.results.get(number, {})
                 if self.session is not None else {})
        elapsed = entry.get("time")
        if elapsed is None and self.session is not None:
            elapsed = getattr(self, "elapsed", None)
        sub = (f"用时 {elapsed:.1f} 秒" if elapsed is not None
               else "等待对手…")
        text = ui.font(metrics.LAYOUT['classic.net_overlay.font_22']).render(sub, True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(text, text.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.sub_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_net_overlay.745', ('classic.net_overlay.font_22', 'game.sub_dy'))
        buttons = self._over_buttons(width, height)
        hint = ("点击继续（对手还没结算完…）"
                if not self._round_ready() else "点击继续")
        metrics.region(surface, buttons['advance'], 'modes.classic.pygame.scene_standard.StandardScene._draw_net_overlay.750', ('classic.net_overlay.button_font', 'game.btn_dx', 'game.btn_dy', 'game.btn_h', 'game.btn_w'))
        style.draw_button(surface, buttons["advance"], "继续",
                          primary=self._round_ready(),
                          text_size=ui.px(metrics.LAYOUT['classic.net_overlay.button_font']))
        tip = ui.font(metrics.LAYOUT['classic.net_overlay.font_15']).render(hint, True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(tip, tip.get_rect(
            center=(width // 2, height // 2
                    + ui.px(L["game.btn_dy"] + 50))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_net_overlay.754', ('classic.net_overlay.font_15', 'game.btn_dy'))

    # 作用：两边这回合的成绩都到齐了吗。
    # 输入：无。
    # 输出：双方是否准备完成。
    def _round_ready(self):
        if self.session is None:
            return True
        return self.session.round_ready()

    # 作用：房间里的单人对局结算面板（不记分，回房间）。
    # 输入：surface 画布；ui 缩放与字体上下文；width 画面宽度；height 画面高度
    # 输出：无。
    def _draw_online_overlay(self, surface, ui, width, height):
        panel = pygame.Rect(0, 0, ui.px(L["game.panel_w"]),
                            ui.px(L["game.panel_h"]))
        panel.center = (width // 2, height // 2)
        metrics.region(surface, panel, 'modes.classic.pygame.scene_standard.StandardScene._draw_online_overlay.769', ('game.panel_h', 'game.panel_w'))
        style.draw_panel(surface, panel, radius=ui.px(18))
        title = ui.font(metrics.LAYOUT['classic.online_overlay.font_38'], bold=True).render(
            "本局得分", True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(title, title.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.title_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_online_overlay.772', ('classic.online_overlay.font_38', 'game.title_dy'))
        score = ui.font(metrics.LAYOUT['classic.online_overlay.font_56'], bold=True).render(
            f"{self.game.score():,.0f}", True, style.C_ACCENT)
        _layout_rect = surface.blit(score, score.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.score_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_online_overlay.776', ('classic.online_overlay.font_56', 'game.score_dy'))
        mode_label = "完全配对" if self.mode == "full" else "单次配对"
        sub = (f"{self.game.step_count} 步 · {self.n} 对 · {mode_label} · "
               f"联机观战")
        text = ui.font(metrics.LAYOUT['classic.online_overlay.font_20']).render(sub, True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(text, text.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.sub_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_online_overlay.782', ('classic.online_overlay.font_20', 'game.sub_dy'))
        buttons = self._over_buttons(width, height)
        metrics.region(surface, buttons['room'], 'modes.classic.pygame.scene_standard.StandardScene._draw_online_overlay.785', ('classic.online_overlay.button_font', 'game.btn_dx', 'game.btn_dy', 'game.btn_h', 'game.btn_w'))
        style.draw_button(surface, buttons["room"], "返回房间", primary=True,
                          text_size=ui.px(metrics.LAYOUT['classic.online_overlay.button_font']))

    # 作用：结算面板上的两个按钮。
    # 输入：width 画面宽度；height 画面高度
    # 输出：结束面板按钮矩形字典。
    def _over_buttons(self, width, height):
        ui = metrics.Ui(width, height)
        bw, bh = ui.px(L["game.btn_w"]), ui.px(L["game.btn_h"])
        dx = bw // 2 + ui.px(L["game.btn_dx"])
        cx, cy = width // 2, height // 2 + ui.px(L["game.btn_dy"])
        if self.net:
            advance = pygame.Rect(0, 0, bw, bh)
            advance.center = (cx, cy)
            return {"advance": advance}
        if self.online:
            room = pygame.Rect(0, 0, bw, bh)
            room.center = (cx, cy)
            return {"room": room}
        menu = pygame.Rect(0, 0, bw, bh)
        menu.center = (cx + dx, cy)
        restart = pygame.Rect(0, 0, bw, bh)
        restart.center = (cx - dx, cy)
        return {"restart": restart, "menu": menu}

    # 作用：结算面板。
    # 输入：surface 画布；width 画面宽度；height 画面高度
    # 输出：无。
    def _draw_overlay(self, surface, width, height):
        ui = metrics.Ui(width, height)
        veil = pygame.Surface((width, height), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 175))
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
        metrics.region(surface, panel, 'modes.classic.pygame.scene_standard.StandardScene._draw_overlay.824', ('game.panel_h', 'game.panel_w'))
        style.draw_panel(surface, panel, radius=ui.px(18))

        title = ui.font(metrics.LAYOUT['classic.overlay.font_40'], bold=True).render(
            "本局得分", True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(title, title.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.title_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_overlay.828', ('classic.overlay.font_40', 'game.title_dy'))
        score = ui.font(metrics.LAYOUT['classic.overlay.font_58'], bold=True).render(
            f"{self.game.score():,.0f}", True, style.C_ACCENT)
        _layout_rect = surface.blit(score, score.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.score_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_overlay.832', ('classic.overlay.font_58', 'game.score_dy'))

        mode_label = "完全配对" if self.mode == "full" else "单次配对"
        opponent = (self._peer() if self.net
                    else DIFFICULTY_NAMES[self.difficulty])
        sub = (f"{self.game.step_count} 步 · {self.n} 对 · "
               f"观察 {self.obs_time:g} 秒 · 难度 "
               f"{opponent} · {mode_label}")
        if self.new_record:
            sub += " · 新纪录"
        text = ui.font(metrics.LAYOUT['classic.overlay.font_22']).render(sub, True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(text, text.get_rect(
            center=(width // 2, height // 2 + ui.px(L["game.sub_dy"]))))
        metrics.region(surface, _layout_rect, 'modes.classic.pygame.scene_standard.StandardScene._draw_overlay.844', ('classic.overlay.font_22', 'game.sub_dy'))

        buttons = self._over_buttons(width, height)
        if buttons["restart"] is not None:
            metrics.region(surface, buttons['restart'], 'modes.classic.pygame.scene_standard.StandardScene._draw_overlay.849', ('classic.overlay.button_font', 'game.btn_dx', 'game.btn_dy', 'game.btn_h', 'game.btn_w'))
            style.draw_button(surface, buttons["restart"], "再来一局",
                              primary=True, text_size=ui.px(metrics.LAYOUT['classic.overlay.button_font']))
        metrics.region(surface, buttons['menu'], 'modes.classic.pygame.scene_standard.StandardScene._draw_overlay.851', ('classic.overlay.button_font', 'game.btn_dx', 'game.btn_dy', 'game.btn_h', 'game.btn_w'))
        style.draw_button(surface, buttons["menu"], "返回主菜单",
                          primary=(buttons["restart"] is None),
                          text_size=ui.px(metrics.LAYOUT['classic.overlay.button_font']))


