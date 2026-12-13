"""塔罗竞速 pygame 映射：双人轮流、命运牌、记分和结算。

- 开局先放大展示命运牌 3 秒；
- 共用一张牌桌，人类在下方，随机玩家在上方；
- 配对成功结算后牌直接从桌面消失；
- 普通牌 +1，命运牌 +2，先到 4 分结束；
- 魔女（发牌 / 换牌）由 swap=0.5 的 agent 驱动。
"""
from collections import deque

import pygame
from game.presentation import display_surface
from game.replay import ReplayRecorder
from game import assets, layout, metrics, style
from modes.classic.pygame.scene_standard import StandardScene
from modes.tarot_race.judge.game import TarotRaceGame, WITCH_DIFFICULTY
from modes.tarot_race.pygame.hud import header_rect, draw_lunar_header
from modes.tarot_race.pygame.fate_intro import draw_fate_intro
from modes.tarot_race.agent.tier_catalog import MAX_RACE_AGENT_TIER

FATE_TIME = 3.0
AI_DELAY = 0.65


# 作用：呈现竞速翻牌、命运牌展示和双人联机状态。
# 输入：n 卡牌对数、obs_time 观察秒数、seed 随机种子、assist 辅助显示开关、bot_tier 默认人机难度、witch_tier、seats 联机座位配置、session 联机会话、my_mid、game_id 联机对局标识、bot_tiers 各座位人机难度、agent_match。
# 输出：TarotRaceScene 实例。
class TarotRaceScene(StandardScene):
    # 作用：初始化场景或展示状态及所需资源。
    # 输入：n 卡牌对数、obs_time 观察秒数、seed 随机种子、assist 辅助显示开关、bot_tier 默认人机难度、witch_tier、seats 联机座位配置、session 联机会话、my_mid、game_id 联机对局标识、bot_tiers 各座位人机难度、agent_match。
    # 输出：无（返回 None）。
    def __init__(self, n=12, obs_time=2.0, seed=0, assist=False,
                 bot_tier=2, witch_tier=1, seats=None, session=None,
                 my_mid=None, game_id=None, bot_tiers=None,
                 agent_match=False):
        self.agent_match = bool(agent_match)
        self.fate_timer = 0.0
        self.ai_timer = 0.0
        self.bot_tier = max(0, min(MAX_RACE_AGENT_TIER, int(bot_tier)))
        # Legacy scene callers may still supply a tier; race Witch is fixed D1.
        self.witch_tier = WITCH_DIFFICULTY
        self.bot_tiers = (list(bot_tiers) if bot_tiers is not None
                          else [self.bot_tier, self.bot_tier])
        self.seats = [dict(seat) for seat in seats] if seats else None
        self.session = session
        self.my_mid = my_mid
        self.game_id = game_id
        self.my_seat = None
        self.remote_actions = deque()
        self.message = ""
        self.message_timer = 0.0
        self.start_grace = 3.0
        self._applying_remote = False
        human_seats = None
        if self.seats:
            for index, seat in enumerate(self.seats):
                if seat.get("mid") == my_mid:
                    self.my_seat = index
                    break
            human_seats = [not bool(seat.get("bot")) for seat in self.seats]
            for index, seat in enumerate(self.seats):
                if seat.get("tier") is not None:
                    self.bot_tiers[index] = max(
                        0, min(MAX_RACE_AGENT_TIER, int(seat["tier"])))
        names = ([seat.get("name") or f"玩家{index + 1}"
                  for index, seat in enumerate(self.seats)]
                 if self.seats else ["玩家", "魔女"])
        self.player_names = names
        recorder = ReplayRecorder(
            "race", n=n, mode="full", deck=assets.DECK_TAROT,
            difficulty=self.witch_tier, players=names,
            extra={"online": bool(self.seats), "human_side": "player",
                   "player_agent_tier": self.bot_tier})
        game = TarotRaceGame(n=n, seed=seed, difficulty=self.witch_tier,
                             bot_tier=self.bot_tier,
                             human_seats=human_seats,
                             bot_tiers=self.bot_tiers,
                             recorder=recorder,
                              agent_controlled_human=self.agent_match)
        super().__init__(n, obs_time=obs_time, difficulty=WITCH_DIFFICULTY, seed=seed,
                         deck=assets.DECK_TAROT, strict=False, mode="full",
                         game=game, assist=assist, online=bool(self.seats),
                         session=session, game_id=game_id)
        self.show_witch = False
        self.show_stats = False
        self.phase = "fate"
        self.fate_timer = 0.0
        self._publish_timer = 0.0
        self._ended_published = False

    # 作用：重置计时与对局状态并以新种子重开，联机场景禁止单方面重开。
    # 输入：无。
    # 输出：无（返回 None）。
    def restart(self):
        if self.seats:
            self._say("联机对局不能单方面重开")
            return
        self.seed += 1
        self.witch_tier = WITCH_DIFFICULTY
        self.difficulty = WITCH_DIFFICULTY
        self.fate_timer = 0.0
        self.ai_timer = 0.0
        recorder = ReplayRecorder(
            "race", n=self.n, mode="full", deck=assets.DECK_TAROT,
            difficulty=self.witch_tier, players=["玩家", "魔女"],
            extra={"human_side": "player",
                   "player_agent_tier": self.bot_tier})
        self._injected_game = TarotRaceGame(
            n=self.n, seed=self.seed, difficulty=self.witch_tier,
            bot_tier=self.bot_tier, bot_tiers=self.bot_tiers,
            human_seats=None,
            recorder=recorder,
                              agent_controlled_human=self.agent_match)
        super()._start_game()
        self.phase = "fate"
        self.fate_timer = 0.0

    # 作用：读取兼容旧布局设置的牌桌顶部位置。
    # 输入：无。
    # 输出：牌桌顶部位置数值。
    @property
    def grid_top(self):
        # Retain the legacy setting for debug tools; race geometry uses the HUD.
        return max(metrics.LAYOUT['race.board_top'],
                   getattr(self, '_grid_top_override', None) or 0)

    # 作用：保存旧布局接口的牌桌顶部覆盖值。
    # 输入：value 数值。
    # 输出：无（返回 None）。
    @grid_top.setter
    def grid_top(self, value):
        self._grid_top_override = value

    # 作用：取得本机座位，未知时回退为零号。
    # 输入：无。
    # 输出：零或一的座位下标。
    def _local_seat(self):
        return self.my_seat if self.my_seat in (0, 1) else 0

    # 作用：结合计分栏边界计算牌桌卡牌矩形。
    # 输入：width 宽度、height 高度。
    # 输出：卡牌矩形序列。
    def _card_rects(self, width, height):
        ui = metrics.Ui(width, height)
        header_bottom = header_rect(width, height).bottom
        top = max(header_bottom + ui.px(12), ui.px(self.grid_top))
        bottom = max(metrics.LAYOUT['game.card_bottom'],
                     int(height * metrics.LAYOUT['game.card_margin']))
        return layout.compute_layout(
            2 * self.n, width, height, top=top, bottom=bottom,
            gap=ui.px(metrics.LAYOUT['game.card_gap']),
            aspect_ratio=layout.CARD_ASPECT_RATIO, margin_ratio=0.05)

    # 作用：将卡牌位置编号映射到绘制矩形。
    # 输入：width 宽度、height 高度。
    # 输出：位置编号到 Rect 的字典。
    def _board_rects(self, width, height):
        return {index + 1: rect for index, rect in enumerate(
            self._card_rects(width, height))}

    # 作用：将牌桌点击交给当前阶段的翻牌或窥视操作。
    # 输入：pos。
    # 输出：父类点击处理结果；非本机回合为 None。
    def _handle_card_click(self, pos):
        if not self._seat_is_local(self.game.turn):
            return
        return super()._handle_card_click(pos)

    # 作用：设置短暂提示内容及显示计时。
    # 输入：text 文字。
    # 输出：无（返回 None）。
    def _say(self, text):
        self.message = text
        self.message_timer = 2.0

    # 作用：判断指定座位是否由本机操作。
    # 输入：seat 座位下标。
    # 输出：是否本机座位的布尔值。
    def _seat_is_local(self, seat):
        if self.seats is None:
            return True
        return seat == self.my_seat

    # 作用：判断指定座位是否为其他真人玩家。
    # 输入：seat 座位下标。
    # 输出：是否远端真人的布尔值。
    def _seat_is_remote(self, seat):
        return (self.seats is not None and seat != self.my_seat
                and bool(self.game.human_seats[seat]))

    # 作用：将本机操作广播给联机座位，避免远端回放重复发送。
    # 输入：kind 操作或事件类型、**payload 事件载荷。
    # 输出：无（返回 None）。
    def _send_action(self, kind, **payload):
        if (not self.seats or self.session is None
                or self._applying_remote or self.my_seat is None):
            return
        self.session.party_send_action(self.game.turn, kind, **payload)

    # 作用：按节流间隔广播观战状态，结束时发布完成通知。
    # 输入：dt 时间步（秒）、force 强制发送标记。
    # 输出：无（返回 None）。
    def _publish_state(self, dt, force=False):
        if self.session is None or self.game_id is None:
            return
        self._publish_timer += dt
        if not force and self._publish_timer < 0.25:
            return
        self._publish_timer = 0.0
        values = [0] * (2 * self.n + 1)
        for position in range(1, 2 * self.n + 1):
            if position in self.removed:
                values[position] = -1
                continue
            card = self.cards.get(position)
            if card is not None and card.flip >= 0.5:
                values[position] = card.value
        turn = self.game.turn
        if self.phase == "fate":
            message = "本局命运牌 · 即将开始"
        elif self.game.over:
            message = "对局结束"
        else:
            message = f"{self.player_names[turn]} 的回合"
            if self.message_timer > 0 and self.message:
                message = self.message
        state = {
            "kind": "race",
            "n": self.n,
            "mode": "full",
            "deck": 1,
            "values": values,
            "first": self.first_pos,
            "second": self.second_pos,
            "turn": turn,
            "players": list(self.player_names),
            "scores": list(self.game.scores),
            "claimed": [list(values) for values in self.game.claimed],
            "fate": self.game.fate_value,
            "steps": self.game.step_count,
            "elapsed": round(self.elapsed, 2),
            "phase": self.phase,
            "over": bool(self.game.over),
            "message": message,
        }
        self.session.publish_state(self.game_id, "solo", state)
        if self.game.over and not self._ended_published:
            self._ended_published = True
            self.session.end_game(self.game_id)

    # 作用：执行本地选牌并广播位置，远端回放时不重复发送。
    # 输入：position 牌位置。
    # 输出：无（返回 None）。
    def _select_card(self, position):
        super()._select_card(position)
        if not self._applying_remote:
            self._send_action("pick", pos=position)

    # 作用：按当前阶段处理键鼠事件并产生场景切换指令。
    # 输入：event 待处理事件。
    # 输出：场景切换指令字符串；无切换时为 None。
    def handle_event(self, event):
        if self._annotation_event(event):
            return None
        if self._toggle_assist_event(event):
            return None
        if self.phase == "fate":
            return None
        if self.phase == "over":
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                buttons = self._result_buttons(*display_surface()
                                               .get_size())
                if ("restart" in buttons
                        and buttons["restart"].collidepoint(event.pos)):
                    return "restart"
                if buttons["menu"].collidepoint(event.pos):
                    return "room" if self.seats else "menu"
            return None
        if not self._seat_is_local(self.game.turn):
            return None
        return super().handle_event(event)

    # 作用：结算两张牌并切换放置、观察或结束阶段。
    # 输入：无。
    # 输出：无（返回 None）。
    def _finish_turn(self):
        self.matched = bool(self.presenter.call("settle"))
        self._remember_turn()
        self.won = self.game.won
        self.debug_snapshot = self.game.card_values()
        # Commit before publishing the result, including the winning pair.
        if self.matched:
            self._commit_removal()
        else:
            self.phase = "observing"
            self.timer = 0.0
        if self.game.over:
            self.phase = "over"
            self._record()
            self._publish_state(0.0, force=True)

    # 作用：推进计时、动画及场景控制状态。
    # 输入：dt 时间步（秒）。
    # 输出：无（返回 None）。
    def update(self, dt):
        self._poll_net(dt)
        self._publish_state(dt)
        if self.message_timer > 0:
            self.message_timer = max(0.0, self.message_timer - dt)
        if self.phase == "fate":
            self.fate_timer += dt
            if self.fate_timer >= FATE_TIME:
                self.phase = "idle"
                self.ai_timer = 0.0
            return
        super().update(dt)
        if self.phase == "over":
            return
        self._apply_remote_actions()
        if self._seat_is_remote(self.game.turn):
            return
        agent_input = (self.agent_match and self.game.turn == 0
                       and self.game.current_is_human())
        if self.game.current_is_human() and not agent_input:
            self.ai_timer = 0.0
            return
        if self.phase in ("idle", "waiting_j"):
            self.ai_timer += dt
            if self.ai_timer >= AI_DELAY:
                self.ai_timer = 0.0
                result = self.presenter.call("auto_pick")
                if result is not None:
                    position, value, second = result
                    self._begin_flip(position, value, second=second)

    # 作用：轮询房间消息并排队或处理远端操作。
    # 输入：dt 时间步（秒）。
    # 输出：无（返回 None）。
    def _poll_net(self, dt):
        if self.session is None or not self.seats:
            return
        self.session.poll()
        for action in self.session.party_take_actions():
            self.remote_actions.append(action)
        for message in self.session.party_take_quits():
            seat = message.get("seat")
            if not isinstance(seat, int) or not 0 <= seat < 2:
                continue
            if seat == self.my_seat:
                continue
            self._handle_party_quit(seat)
        if self.start_grace > 0:
            self.start_grace = max(0.0, self.start_grace - dt)
            return
        self._take_over_disconnected()

    # 作用：处理指定座位退出并同步结果及展示状态。
    # 输入：seat 座位下标。
    # 输出：无（返回 None）。
    def _handle_party_quit(self, seat):
        if self.game.over:
            return
        other = 1 - seat
        self.presenter.call("forfeit", index=seat)
        self.phase = "over"
        self.remote_actions.clear()
        self._publish_state(0.0, force=True)
        self._say(f"{self.player_names[seat]} 退出，{self.player_names[other]} 获胜")

    # 作用：检查联机掉线状态并让人机接管座位。
    # 输入：无。
    # 输出：无（返回 None）。
    def _take_over_disconnected(self):
        for index, seat in enumerate(self.seats):
            mid = seat.get("mid")
            if not mid or seat.get("bot") or mid == self.my_mid:
                continue
            if self.session.has_member(mid):
                continue
            if not self.game.human_seats[index]:
                continue
            self.presenter.call("take_over", index=index, seed=self.seed,
                                tier=self.bot_tiers[index])
            seat["bot"] = True
            self._say(f"{seat.get('name', '对手')} 掉线，由人机接管")

    # 作用：按场景阶段消费并应用排队的远端操作。
    # 输入：无。
    # 输出：无（返回 None）。
    def _apply_remote_actions(self):
        if not self.seats or not self.remote_actions:
            return
        while self.remote_actions:
            action = self.remote_actions[0]
            kind = action.get("kind")
            if (not self._seat_is_remote(self.game.turn)
                    or action.get("seat") != self.game.turn):
                self.remote_actions.popleft()
                continue
            if kind != "pick":
                self.remote_actions.popleft()
                continue
            if self.phase not in ("idle", "waiting_j"):
                return
            if self.game.phase not in ("first", "second"):
                return
            position = action.get("pos")
            self.remote_actions.popleft()
            if not isinstance(position, int):
                continue
            self._applying_remote = True
            try:
                self._select_card(position)
            finally:
                self._applying_remote = False

    # 不记经典模式最高分；塔罗竞速的双方分数在 game.scores。
    # 作用：禁用经典模式的最高分记录。
    # 输入：无。
    # 输出：无（返回 None）。
    def _record(self):
        return

    # 作用：绘制当前场景及其状态和覆盖层。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def draw(self, surface):
        super().draw(surface)
        if self.message_timer > 0 and self.phase != "over":
            ui = metrics.Ui(*surface.get_size())
            width, height = surface.get_size()
            text = ui.font(metrics.LAYOUT['race.draw.font_18'], bold=True).render(
                self.message, True, (255, 220, 160))
            _layout_rect = surface.blit(text, text.get_rect(
                center=(width // 2, height - ui.px(150))))
            metrics.region(surface, _layout_rect, 'modes.tarot_race.pygame.scene.TarotRaceScene.draw.353', ('race.draw.font_18',))
        if self.phase == "over":
            return
        ui = metrics.Ui(*surface.get_size())
        width, height = surface.get_size()
        if self.phase == "fate":
            self._draw_fate(surface, ui, width, height)

    # 作用：绘制本模式的覆盖层或替代父类覆盖层。
    # 输入：surface 绘制目标、width 宽度、height 高度。
    # 输出：无（返回 None）。
    def _draw_overlay(self, surface, width, height):
        ui = metrics.Ui(width, height)
        self._draw_result(surface, ui, width, height)

    # 作用：绘制本模式顶部状态或替代父类顶部栏。
    # 输入：surface 绘制目标、width 宽度。
    # 输出：无（返回 None）。
    def _draw_topbar(self, surface, width):
        # This hook runs before StandardScene's result/connection overlays.
        height = surface.get_height()
        ui = metrics.Ui(width, height)
        self._draw_header(surface, ui, width, height)

    # 作用：按真实对局和动画状态生成两个座位的显示状态。
    # 输入：无。
    # 输出：按座位顺序排列的状态字符串列表。
    def _hud_statuses(self):
        if self.phase == "fate":
            return ["命运揭晓", "命运揭晓"]
        if self.game.over or self.phase == "over":
            return ["获胜" if seat == self.game.winner else "对局结束"
                    for seat in range(2)]
        statuses = ["等待行动", "等待行动"]
        seat = self.game.turn
        text = "你的回合" if seat == self._local_seat() else "行动中"
        if self.phase == "waiting_j":
            text += " · 第二张牌"
        elif self.phase == "observing":
            text = f"观察中 · {max(0.0, self.obs_time - self.timer):.1f} 秒"
        elif self.phase in ("vanish", "hold"):
            text = "魔女正在施法"
        elif self.phase == "appear":
            text = "卡牌已放回"
        elif self.phase in ("flip1", "flip2"):
            text = "翻牌中"
        statuses[seat] = text
        for index in range(2):
            if self.game.scores[index] == 3:
                statuses[index] += " · 差 1 分获胜"
        return statuses

    # 作用：绘制本地在左的月相计分栏。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度、height 高度。
    # 输出：月相计分栏绘制区域的 Rect。
    def _draw_header(self, surface, ui, width, height):
        return draw_lunar_header(
            surface, ui, scores=self.game.scores,
            player_names=self.player_names, local_seat=self._local_seat(),
            statuses=self._hud_statuses())

    # 作用：兼容旧回合文字绘制接口，不另行绘制。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度。
    # 输出：无（返回 None）。
    def _draw_turn(self, surface, ui, width):
        # Turn status belongs to the lunar header, never a separate overlay.
        return None

    # 作用：绘制开局命运牌自动展示动画。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度、height 高度。
    # 输出：无（返回 None）。
    def _draw_fate(self, surface, ui, width, height):
        draw_fate_intro(surface, ui, fate_value=self.game.fate_value,
                        elapsed=self.fate_timer, duration=FATE_TIME,
                        deck=self.deck)

    # 作用：绘制最终结果、统计和返回按钮。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度、height 高度。
    # 输出：无（返回 None）。
    def _draw_result(self, surface, ui, width, height):
        veil = pygame.Surface((width, height), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 175))
        surface.blit(veil, (0, 0))
        panel = pygame.Rect(0, 0, max(1, min(width - ui.px(metrics.LAYOUT['race.result_margin_x']), ui.px(metrics.LAYOUT['race.result_w']))),
                            max(1, min(height - ui.px(metrics.LAYOUT['race.result_margin_y']), ui.px(metrics.LAYOUT['race.result_h']))))
        panel.center = (width // 2, height // 2)
        metrics.region(surface, panel, 'modes.tarot_race.pygame.scene.TarotRaceScene._draw_result.540', ('race.result_h', 'race.result_margin_x', 'race.result_margin_y', 'race.result_w'))
        style.draw_panel(surface, panel, radius=ui.px(18))
        title = ui.font(metrics.LAYOUT['race.result.font_38'], bold=True).render(
            "塔罗竞速 · 结算", True, style.C_ACCENT)
        _layout_rect = surface.blit(title, title.get_rect(
            center=(panel.centerx, panel.y + ui.px(44))))
        metrics.region(surface, _layout_rect, 'modes.tarot_race.pygame.scene.TarotRaceScene._draw_result.543', ('race.result.font_38', 'race.result_h', 'race.result_margin_x', 'race.result_margin_y', 'race.result_w'))
        local_seat = self.my_seat if self.my_seat is not None else 0
        winner = "你获胜" if self.game.winner == local_seat else "对手获胜"
        result = ui.font(metrics.LAYOUT['race.result.font_24'], bold=True).render(
            winner, True, style.C_TEXT)
        _layout_rect = surface.blit(result, result.get_rect(
            center=(panel.centerx, panel.y + ui.px(86))))
        metrics.region(surface, _layout_rect, 'modes.tarot_race.pygame.scene.TarotRaceScene._draw_result.549', ('race.result.font_24', 'race.result_h', 'race.result_margin_x', 'race.result_margin_y', 'race.result_w'))
        score = ui.font(metrics.LAYOUT['race.result.font_34'], bold=True).render(
            f"{self.game.scores[0]}  :  {self.game.scores[1]}",
            True, style.C_ACCENT)
        _layout_rect = surface.blit(score, score.get_rect(
            center=(panel.centerx, panel.y + ui.px(142))))
        metrics.region(surface, _layout_rect, 'modes.tarot_race.pygame.scene.TarotRaceScene._draw_result.554', ('race.result.font_34', 'race.result_h', 'race.result_margin_x', 'race.result_margin_y', 'race.result_w'))
        labels = ui.font(metrics.LAYOUT['race.result.font_16']).render(
            f"你                 对手 · 回合 {self.game.step_count}",
            True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(labels, labels.get_rect(
            center=(panel.centerx, panel.y + ui.px(174))))
        metrics.region(surface, _layout_rect, 'modes.tarot_race.pygame.scene.TarotRaceScene._draw_result.559', ('race.result.font_16', 'race.result_h', 'race.result_margin_x', 'race.result_margin_y', 'race.result_w'))
        fate = ui.font(metrics.LAYOUT['race.result.font_17']).render(
            f"本局命运牌：{self.game.fate_value} · "
            f"你收下 {len(self.game.claimed[0])} 对 / "
            f"对手收下 {len(self.game.claimed[1])} 对",
            True, style.C_TEXT)
        _layout_rect = surface.blit(fate, fate.get_rect(
            center=(panel.centerx, panel.y + ui.px(216))))
        metrics.region(surface, _layout_rect, 'modes.tarot_race.pygame.scene.TarotRaceScene._draw_result.566', ('race.result.font_17', 'race.result_h', 'race.result_margin_x', 'race.result_margin_y', 'race.result_w'))
        # 结算页也展示双方收下的牌（缩小）
        for side, label in ((0, "你"), (1, "对手")):
            values = self.game.claimed[side]
            small = ui.font(metrics.LAYOUT['race.result.font_15']).render(
                f"{label}：" + (" ".join(f"{value}" for value in values)
                                or "—"),
                True, style.C_TEXT_DIM)
            _layout_rect = surface.blit(small, small.get_rect(
                center=(panel.centerx,
                        panel.y + ui.px(258) + side * ui.px(26))))
            metrics.region(surface, _layout_rect, 'modes.tarot_race.pygame.scene.TarotRaceScene._draw_result.575' + ':' + str(side), ('race.result.font_15', 'race.result_h', 'race.result_margin_x', 'race.result_margin_y', 'race.result_w'))
        buttons = self._result_buttons(width, height)
        if "restart" in buttons:
            metrics.region(surface, buttons['restart'], 'modes.tarot_race.pygame.scene.TarotRaceScene._draw_result.580', ('race.result.button_font', 'race.result_button_gap', 'race.result_button_h', 'race.result_button_w', 'race.result_h', 'race.result_margin_x', 'race.result_margin_y', 'race.result_w'))
            style.draw_button(surface, buttons["restart"], "再来一局",
                              primary=True, text_size=ui.px(metrics.LAYOUT['race.result.button_font']))
        metrics.region(surface, buttons['menu'], 'modes.tarot_race.pygame.scene.TarotRaceScene._draw_result.582', ('race.result.button_font', 'race.result_button_gap', 'race.result_button_h', 'race.result_button_w', 'race.result_h', 'race.result_margin_x', 'race.result_margin_y', 'race.result_w'))
        style.draw_button(surface, buttons["menu"],
                          "返回房间" if self.seats else "返回主菜单",
                          text_size=ui.px(metrics.LAYOUT['race.result.button_font']))

    # 作用：计算结算页重开及返回按钮的矩形。
    # 输入：width 宽度、height 高度。
    # 输出：按钮名称到 Rect 的字典。
    def _result_buttons(self, width, height):
        ui = metrics.Ui(width, height)
        panel = pygame.Rect(0, 0, max(1, min(width - ui.px(metrics.LAYOUT['race.result_margin_x']), ui.px(metrics.LAYOUT['race.result_w']))),
                            max(1, min(height - ui.px(metrics.LAYOUT['race.result_margin_y']), ui.px(metrics.LAYOUT['race.result_h']))))
        panel.center = (width // 2, height // 2)
        bw, bh = ui.px(metrics.LAYOUT['race.result_button_w']), ui.px(metrics.LAYOUT['race.result_button_h'])
        gap = ui.px(metrics.LAYOUT['race.result_button_gap'])
        y = panel.bottom - ui.px(metrics.LAYOUT['race.result_button_h'])
        if self.seats:
            menu = pygame.Rect(0, 0, bw, bh)
            menu.center = (panel.centerx, y)
            return {"menu": menu}
        left = pygame.Rect(panel.centerx - bw - gap // 2,
                           y - bh // 2, bw, bh)
        right = pygame.Rect(panel.centerx + gap // 2,
                            y - bh // 2, bw, bh)
        return {"restart": left, "menu": right}


