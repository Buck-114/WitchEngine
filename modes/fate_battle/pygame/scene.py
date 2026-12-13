"""命运对战 pygame 映射：行动条、三牌位、星辰技能、命运裁判和淘汰。

画面布局和三牌阵 / 经典模式一致：牌桌占中间那块（同样的 `game.grid_top`），
顶部透明状态栏显示自己与其他玩家，**按住 Tab** 看完整状态。

- 左金框与牌桌之间是竖向行动时间轴；新增节点从首节点向下挤出，
  到位后显示姓名，被淘汰的变灰，轮到时直接跳过；
- 底部四个行为 1 按键：再现 1 / 窥视 1 / 回复 3 / 洗牌 5，只在回合头能点
  （翻过牌就变灰）；
- 配上后先选一个空牌位放入（自动判正逆位），再选一名场上玩家打 1 点；
  三个牌位满时自动触发命运裁判。

状态栏、时间轴和原有操作提示独立排版，牌桌点击几何保持不变。
"""
from collections import deque

import pygame
from game.presentation import display_surface
from modes.fate_battle.pygame.tab import draw_status_tab
from modes.fate_battle.pygame.hud import FateHud
from modes.fate_battle.pygame.broadcast import draw_broadcast
from game.replay import ReplayRecorder
from game import assets, layout, metrics, style
from game.card import Card
from modes.classic.pygame.scene_standard import StandardScene
from modes.fate_battle.judge.game import (SKILL_COST, SLOT_NAMES,
                                          SLOT_RANGES, FateBattleGame)

AI_DELAY = 0.55
PEEK_TIME = 2.4
TOAST_TIME = 2.0        # 每条事件提示停留 2 秒
SKILL_ORDER = ("push", "peek", "heal", "shuffle")
SKILL_SHORT = {"push": "再现", "peek": "窥视",
               "heal": "回复", "shuffle": "洗牌"}


# 作用：呈现命运对战并协调输入、动画、回放和联机。
# 输入：n 卡牌对数、players 玩家数、seed 随机种子、names 玩家名列表、obs_time 观察秒数、online、assist 辅助显示开关、bot_tier 默认人机难度、seats 联机座位配置、game_id 联机对局标识、session 联机会话、my_mid、bot_tiers 各座位人机难度、human 真人控制标记、agent_match。
# 输出：FateBattleScene 实例。
class FateBattleScene(StandardScene):
    """命运对战场景：共用牌桌 + 行动条 + 技能栏。"""

    # 作用：初始化场景或展示状态及所需资源。
    # 输入：n 卡牌对数、players 玩家数、seed 随机种子、names 玩家名列表、obs_time 观察秒数、online、assist 辅助显示开关、bot_tier 默认人机难度、seats 联机座位配置、game_id 联机对局标识、session 联机会话、my_mid、bot_tiers 各座位人机难度、human 真人控制标记、agent_match。
    # 输出：无（返回 None）。
    def __init__(self, n=22, players=2, seed=0, names=None,
                 obs_time=2.0, online=False, assist=False, bot_tier=2,
                 seats=None, game_id=None, session=None, my_mid=None,
                 bot_tiers=None, human=True, agent_match=False):
        self.ai_timer = 0.0
        self.human = bool(human)
        self.agent_match = bool(agent_match)
        self.agent_paused = False
        self.playback_speed = 1
        self.hud = FateHud()
        self.bot_tier = max(0, min(3, int(bot_tier)))
        self.bot_tiers = (list(bot_tiers) if bot_tiers is not None
                          else [self.bot_tier] * max(1, int(players)))
        self.seats = [dict(seat) for seat in seats] if seats else None
        self.game_id = game_id
        self.session = session
        self.my_mid = my_mid
        self.my_seat = None
        self.remote_actions = deque()
        self.start_grace = 3.0
        self._publish_timer = 0.0
        self._ended_published = False
        self._applying_remote = False
        if self.seats:
            players = len(self.seats)
            for index, seat in enumerate(self.seats):
                if seat.get("mid") == my_mid:
                    self.my_seat = index
                    break
        self.online = bool(online or self.seats)
        self.assist = bool(assist)
        self.skill_mode = None
        self.peek = None
        self.peek_timer = 0.0
        self.message = ""
        self.message_timer = 0.0
        self.tab_held = False
        self.placement_value = None
        self.toast = ""
        self.toast_timer = 0.0
        self.toasts = []
        self.broadcast = None
        self._event_seq = 0
        if self.seats:
            player_names = [seat.get("name") or f"玩家{index + 1}"
                            for index, seat in enumerate(self.seats)]
        elif names:
            player_names = list(names)
        else:
            player_names = [f"玩家{index + 1}"
                            for index in range(int(players))]
        recorder = ReplayRecorder(
            "fate", n=n, mode="full", deck=assets.DECK_TAROT,
            difficulty=0, players=player_names,
            extra={"online": bool(self.seats), "human_side": "player",
                   "agent_match": self.agent_match,
                   "perspective": (self.my_seat
                                   if self.my_seat is not None else 0)})
        game = FateBattleGame(n=n, players=players, seed=seed, names=names,
                              bot_tier=self.bot_tier, seats=self.seats,
                              bot_tiers=self.bot_tiers, human=self.human,
                              recorder=recorder,
                               agent_controlled_human=self.agent_match)
        super().__init__(n, obs_time=obs_time, difficulty=0, seed=seed,
                         deck=assets.DECK_TAROT, strict=False, mode="full",
                         game=game, assist=assist, online=self.online,
                         session=session, game_id=game_id)
        self.show_witch = False
        self.show_stats = False
        self.phase = "idle"
        self.game.defer_transitions = True
        self._turn_ready_time = 0.0
        self._event_seq = 0
        self._poll_events(0)
        self._sync_cards()

    # 作用：重置计时与对局状态并以新种子重开，联机场景禁止单方面重开。
    # 输入：无。
    # 输出：无（返回 None）。
    def restart(self):
        if self.seats:
            self._say("联机对局不能单方面重开")
            return
        self.seed += 1
        self.hud = FateHud()
        self.ai_timer = 0.0
        self.agent_paused = False
        self.playback_speed = 1
        self.skill_mode = None
        self.peek = None
        self.peek_timer = 0.0
        self.message = ""
        self.message_timer = 0.0
        self.tab_held = False
        self.placement_value = None
        self.toast = ""
        self.toast_timer = 0.0
        self.toasts = []
        self.broadcast = None
        self.memory_marks.clear()
        names = [player.name for player in self.game.players]
        recorder = ReplayRecorder(
            "fate", n=self.n, mode="full", deck=assets.DECK_TAROT,
            difficulty=0, players=names,
            extra={"perspective": 0, "human_side": "player",
                   "agent_match": self.agent_match})
        self._injected_game = FateBattleGame(
            n=self.n, players=len(self.game.players), seed=self.seed,
            names=names, bot_tier=self.bot_tier,
            bot_tiers=self.bot_tiers, human=self.human,
            recorder=recorder,
                               agent_controlled_human=self.agent_match)
        super()._start_game()
        self.phase = "idle"
        self.game.defer_transitions = True
        self._turn_ready_time = 0.0
        self._event_seq = 0
        self._poll_events(0)
        self._sync_cards()

    # 作用：判断指定座位是否由本机操作。
    # 输入：player 玩家对象。
    # 输出：是否本机座位的布尔值。
    def _seat_is_local(self, player):
        if self.seats is None:
            return bool(player.human)
        return player.index == self.my_seat

    # 作用：判断指定座位是否为其他真人玩家。
    # 输入：player 玩家对象。
    # 输出：是否远端真人的布尔值。
    def _seat_is_remote(self, player):
        return (self.seats is not None and bool(player.human)
                and player.index != self.my_seat)

    # 作用：将本机操作广播给联机座位，避免远端回放重复发送。
    # 输入：kind 操作或事件类型、**payload 事件载荷。
    # 输出：无（返回 None）。
    def _send_action(self, kind, **payload):
        if (not self.seats or self.session is None
                or self._applying_remote or self.my_seat is None):
            return
        self.session.party_send_action(self.my_seat, kind, **payload)

    # 作用：取得当前玩家及后续队列的行动条数据。
    # 输入：无。
    # 输出：行动条状态行列表。
    def _action_rows(self):
        return self.game.queue_rows()

    # 作用：计算四个技能按钮的矩形位置。
    # 输入：width 宽度、height 高度。
    # 输出：技能名称到 Rect 的字典。
    def _skill_rects(self, width, height):
        ui = metrics.Ui(width, height)
        widths = (ui.px(metrics.LAYOUT['fate.skill_w']), ui.px(metrics.LAYOUT['fate.skill_w']), ui.px(metrics.LAYOUT['fate.skill_w']), ui.px(metrics.LAYOUT['fate.skill_w']))
        gap = ui.px(metrics.LAYOUT['fate.skill_gap'])
        total = sum(widths) + gap * (len(widths) - 1)
        x = (width - total) // 2
        y = height - ui.px(metrics.LAYOUT['fate.skill_bottom'])
        out = {}
        for key, w in zip(SKILL_ORDER, widths):
            out[key] = pygame.Rect(x, y, w, ui.px(metrics.LAYOUT['fate.skill_h']))
            x += w + gap
        return out

    # 作用：计算三个牌位选择按钮的矩形位置。
    # 输入：width 宽度、height 高度。
    # 输出：三个牌位 Rect 的列表。
    def _placement_rects(self, width, height):
        ui = metrics.Ui(width, height)
        w, h = ui.px(metrics.LAYOUT['fate.slot_w']), ui.px(metrics.LAYOUT['fate.slot_h'])
        gap = ui.px(metrics.LAYOUT['fate.slot_gap'])
        total = 3 * w + 2 * gap
        x = (width - total) // 2
        y = height // 2 - h // 2 + ui.px(metrics.LAYOUT['fate.slot_dy'])
        return [pygame.Rect(x + index * (w + gap), y, w, h)
                for index in range(3)]

    # 作用：计算存活玩家的目标选择按钮。
    # 输入：width 宽度、height 高度。
    # 输出：玩家与对应 Rect 的元组列表。
    def _target_rects(self, width, height):
        ui = metrics.Ui(width, height)
        alive = self.game.alive_players()
        bw, bh = ui.px(metrics.LAYOUT['fate.target_w']), ui.px(metrics.LAYOUT['fate.target_h'])
        gap = ui.px(metrics.LAYOUT['fate.target_gap'])
        total = len(alive) * bh + max(0, len(alive) - 1) * gap
        x = width // 2 - bw // 2
        y = height // 2 - total // 2 + ui.px(metrics.LAYOUT['fate.target_dy'])
        return [(player, pygame.Rect(x, y + index * (bh + gap), bw, bh))
                for index, player in enumerate(alive)]

    # 作用：按当前阶段处理键鼠事件并产生场景切换指令。
    # 输入：event 待处理事件。
    # 输出：场景切换指令字符串；无切换时为 None。
    def handle_event(self, event):
        if (self.agent_match and event.type == pygame.KEYDOWN
                and event.key == pygame.K_SPACE):
            self.agent_paused = not self.agent_paused
            return None
        if (self.agent_match and event.type == pygame.KEYDOWN
                and event.key in (pygame.K_1, pygame.K_2, pygame.K_3)):
            self.playback_speed = event.key - pygame.K_0
            return None
        if self._annotation_event(event):
            return None
        if self._toggle_assist_event(event):
            return None
        if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
            self.tab_held = True
            return None
        if event.type == pygame.KEYUP and event.key == pygame.K_TAB:
            self.tab_held = False
            return None
        if self.toast_timer > 0 or self.toasts or self._event_seq < self.game.event_seq:
            return None
        if self.phase == "over":
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                buttons = self._result_buttons(*display_surface()
                                               .get_size())
                if ("restart" in buttons
                        and buttons["restart"].collidepoint(event.pos)):
                    return "restart"
                if buttons["menu"].collidepoint(event.pos):
                    return "room" if self.online else "menu"
            return None
        if self.phase == "placing":
            self._handle_placement_event(event)
            return None
        if self.phase == "target":
            if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                    and self._seat_is_local(self.game.current_player())):
                width, height = display_surface().get_size()
                for player, rect in self._target_rects(width, height):
                    if rect.collidepoint(event.pos):
                        self._choose_target(player.index)
                        return None
            return None
        player = self.game.current_player()
        if not self._seat_is_local(player):
            return None
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_1:
                self._use_skill("push")
                return None
            if event.key == pygame.K_2:
                self._begin_peek()
                return None
            if event.key == pygame.K_3:
                self._use_skill("heal")
                return None
            if event.key == pygame.K_4:
                self._use_skill("shuffle")
                return None
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            width, height = display_surface().get_size()
            for key, rect in self._skill_rects(width, height).items():
                if not rect.collidepoint(event.pos):
                    continue
                if key == "peek":
                    self._begin_peek()
                else:
                    self._use_skill(key)
                return None
            self._handle_card_click(event.pos)
            return None
        return None

    # 作用：在本机行动时处理空牌位的点击。
    # 输入：event 待处理事件。
    # 输出：无（返回 None）。
    def _handle_placement_event(self, event):
        if not self._seat_is_local(self.game.current_player()):
            return
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        width, height = display_surface().get_size()
        player = self.game.current_player()
        for index, rect in enumerate(self._placement_rects(width, height)):
            if rect.collidepoint(event.pos) and player.slots[index] is None:
                self._choose_slot(index)
                return

    # 作用：将牌桌点击交给当前阶段的翻牌或窥视操作。
    # 输入：pos。
    # 输出：无（返回 None）。
    def _handle_card_click(self, pos):
        if self.phase not in ("idle", "waiting_j"):
            return
        if not self._seat_is_local(self.game.current_player()):
            return
        surface = display_surface()
        width, height = surface.get_size()
        ui = metrics.Ui(width, height)
        rects = layout.card_rects(2 * self.n, width, height,
                                  ui.px(self.grid_top))
        for index, rect in enumerate(rects):
            if not rect.collidepoint(pos):
                continue
            position = index + 1
            if self.skill_mode == "peek":
                value = self.presenter.call("skill_peek", position=position)
                if value is not None:
                    self.peek = (position, value)
                    self.peek_timer = PEEK_TIME
                    self.message = f"{position} 号位是 {value} 号牌"
                    self.message_timer = 1.6
                    self._send_action("skill", skill="peek", pos=position)
                self.skill_mode = None
                return
            if self.game.is_playable(position):
                self._select_card(position)
                self._send_action("pick", pos=position)
            return

    # 作用：切换窥视选牌状态并提示不能施放的原因。
    # 输入：无。
    # 输出：无（返回 None）。
    def _begin_peek(self):
        if self.skill_mode == "peek":
            self.skill_mode = None
            self._say("已取消窥视")
            return
        if not self.game.can_use("peek"):
            self._say("星辰不足，或已经翻过牌了" if self.game.phase != "first"
                      else "星辰不足")
            return
        self.skill_mode = "peek"
        self._say("选择一张牌窥视（再点一次按键取消）")

    # 作用：施放所选技能并同步联机操作与短暂提示。
    # 输入：kind 操作或事件类型。
    # 输出：无（返回 None）。
    def _use_skill(self, kind):
        if kind == "peek":
            self._begin_peek()
            return
        self.skill_mode = None
        if not self.game.can_use(kind):
            if self.game.phase != "first":
                self._say("翻过牌了，行为 1 已经变灰")
            else:
                self._say("星辰不足")
            return
        if kind == "push":
            ok = self.presenter.call("skill_push")
        elif kind == "heal":
            ok = self.presenter.call("skill_heal")
        else:
            ok = self.presenter.call("skill_shuffle")
        if ok:
            self._say(f"{SKILL_SHORT[kind]}（-{self.game.skill_cost(kind)} 星辰）")
            self._send_action("skill", skill=kind)
        else:
            self._say("现在用不了")

    # 作用：设置短暂提示内容及显示计时。
    # 输入：text 文字。
    # 输出：无（返回 None）。
    def _say(self, text):
        self.message = text
        self.message_timer = 2.0

    # 作用：结算两张牌并切换放置、观察或结束阶段。
    # 输入：无。
    # 输出：无（返回 None）。
    def _finish_turn(self):
        verdict = self.presenter.call("settle")
        self.matched = bool(verdict)
        self.debug_snapshot = self.game.card_values()
        if self.game.over:
            self.phase = "idle"
            return
        if self.game.phase == "placing":
            self.phase = "placing"
            self.placement_value = self.game.pending_placement["value"]
            return
        self.phase = "vanish"
        self.anim_t = 0.0

    # 作用：提交牌位选择并同步网络及后续动画阶段。
    # 输入：index 下标。
    # 输出：无（返回 None）。
    def _choose_slot(self, index):
        self.presenter.call("choose_slot", index=index)
        self._send_action("slot", slot=index)
        self.placement_value = None
        if self.game.phase == "target" and not self.game.over:
            self.phase = "target"
            return
        # 没有下一步（自己被打死 / 对局结束）：收牌并交还行动。
        self.phase = "vanish"
        self.anim_t = 0.0

    # 作用：提交伤害目标并进入收牌动画。
    # 输入：index 下标。
    # 输出：无（返回 None）。
    def _choose_target(self, index):
        self.presenter.call("choose_target", index=index)
        self._send_action("target", target=index)
        self.phase = "vanish"
        self.anim_t = 0.0

    # 作用：提交收牌展示后完成规则层待处理行动。
    # 输入：无。
    # 输出：无（返回 None）。
    def _commit_removal(self):
        super()._commit_removal()
        self.presenter.call("complete_action")

    # 作用：完成移动展示后完成规则层待处理行动。
    # 输入：无。
    # 输出：无（返回 None）。
    def _finish_move(self):
        super()._finish_move()
        self.presenter.call("complete_action")

    # 作用：禁用经典模式的最高分记录。
    # 输入：无。
    # 输出：无（返回 None）。
    def _record(self):
        return

    # 作用：推进计时、动画及场景控制状态。
    # 输入：dt 时间步（秒）。
    # 输出：无（返回 None）。
    def update(self, dt):
        if self.agent_match:
            if self.agent_paused:
                return
            dt *= self.playback_speed
        if not self.broadcast or self.broadcast.get("kind") not in (
                "round_start", "round_end", "turn_end"):
            self.hud.update(self.game, dt)
        self._poll_net(dt)
        self._poll_events(dt)
        self._publish_state(dt)
        if self.peek_timer > 0:
            self.peek_timer = max(0.0, self.peek_timer - dt)
            if self.peek_timer <= 0:
                self.peek = None
        if self.message_timer > 0:
            self.message_timer = max(0.0, self.message_timer - dt)
        # 事件提示期间整局也停留 2 秒：动画、AI、计时都不走，留出反应时间。
        if self.toast_timer > 0 or self.toasts:
            return
        if self.game.over:
            self.phase = "over"
            return
        super().update(dt)
        if self.phase == "over":
            return
        self._poll_events(0)
        if self.toast_timer > 0 or self.toasts:
            return
        self._apply_remote_actions()
        self._poll_events(0)
        if self.toast_timer > 0 or self.toasts:
            return
        player = self.game.current_player()
        agent_input = (self.agent_match and player.human
                       and player.index == 0)
        if self.phase == "placing":
            if self._seat_is_remote(player):
                return
            if not player.human or agent_input:
                self.ai_timer += dt
                if self.ai_timer >= AI_DELAY:
                    self.ai_timer = 0.0
                    index = self.presenter.call("auto_slot")
                    if index is not None:
                        self._choose_slot(index)
            return
        if self.phase == "target":
            if self._seat_is_remote(player):
                return
            if not player.human or agent_input:
                self.ai_timer += dt
                if self.ai_timer >= AI_DELAY:
                    self.ai_timer = 0.0
                    index = self.presenter.call("auto_target")
                    if index is not None:
                        self._choose_target(index)
            return
        if self._seat_is_remote(player):
            return
        if player.human and not agent_input:
            self.ai_timer = 0.0
            return
        if self.phase not in ("idle", "waiting_j"):
            return
        if self.game.phase not in ("first", "second"):
            return
        self.ai_timer += dt
        if self.ai_timer < AI_DELAY:
            return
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
            if not isinstance(seat, int) or not 0 <= seat < len(
                    self.game.players):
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
        if self.game.players[seat].hp <= 0:
            return
        in_transition = self.phase in ("vanish", "hold", "appear")
        was_current = self.game.current == seat
        self.presenter.call("forfeit", index=seat,
                            finish_pending=not in_transition)
        if seat < len(self.seats):
            self.seats[seat]["bot"] = True
        if was_current and not in_transition:
            self.first_pos = self.second_pos = None
            self.first_val = self.second_val = None
            self.placement_value = None
            self.phase = "idle"
            self._sync_cards()
        if self.game.over:
            self.phase = "over"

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
        players = []
        for player in self.game.players:
            slots = []
            for slot in player.slots:
                slots.append(dict(slot) if slot else None)
            players.append({
                "name": player.name,
                "hp": int(player.hp),
                "max_hp": int(player.max_hp),
                "dust": int(player.dust),
                "alive": bool(player.alive),
                "human": bool(player.human),
                "damage_bonus": int(player.damage_bonus),
                "slots": slots,
            })
        current = self.game.current_player()
        values = [0] * (2 * self.n + 1)
        for position in range(1, 2 * self.n + 1):
            if position in self.removed:
                values[position] = -1
                continue
            card = self.cards.get(position)
            if card is not None and card.flip >= 0.5:
                values[position] = card.value
        if self.game.over:
            message = "对局结束"
        elif self.message_timer > 0 and self.message:
            message = self.message
        elif self.phase == "observing":
            message = f"观察中（{max(0.0, self.obs_time - self.timer):.1f} 秒）"
        elif self.phase in ("flip1", "flip2"):
            message = "翻牌中…"
        elif self.phase in ("vanish", "hold"):
            message = "收起卡牌…"
        elif self.phase == "appear":
            message = "卡牌已放回"
        else:
            message = f"{current.name} 的回合"
        state = {
            "kind": "fate",
            "n": self.n,
            "mode": "full",
            "deck": 1,
            "players": players,
            "current": self.game.current,
            "queue": list(self.game.queue),
            "values": values,
            "phase": self.phase,
            "steps": self.game.step_count,
            "over": bool(self.game.over),
            "winner": self.game.winner,
            "message": message,
        }
        self.session.publish_state(self.game_id, "solo", state)
        if self.game.over and not self._ended_published:
            self._ended_published = True
            self.session.end_game(self.game_id)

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
            player = self.game.players[index]
            if not player.human:
                continue
            self.presenter.call("take_over", index=index, seed=self.seed,
                                tier=self.bot_tier)
            seat["bot"] = True

    # 作用：按场景阶段消费并应用排队的远端操作。
    # 输入：无。
    # 输出：无（返回 None）。
    def _apply_remote_actions(self):
        if not self.seats or not self.remote_actions:
            return
        while self.remote_actions:
            if self.toast_timer > 0 or self.toasts or self._event_seq < self.game.event_seq:
                return
            action = self.remote_actions[0]
            player = self.game.current_player()
            if (not self._seat_is_remote(player)
                    or action.get("seat") != player.index):
                self.remote_actions.popleft()
                continue
            kind = action.get("kind")
            if kind == "pick":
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
            elif kind == "skill":
                if self.game.phase != "first":
                    self.remote_actions.popleft()
                    continue
                self.remote_actions.popleft()
                self._apply_remote_skill(action)
            elif kind == "slot":
                if self.phase != "placing":
                    return
                self.remote_actions.popleft()
                self._applying_remote = True
                try:
                    self._choose_slot(int(action.get("slot", 0)))
                finally:
                    self._applying_remote = False
            elif kind == "target":
                if self.phase != "target":
                    return
                self.remote_actions.popleft()
                self._applying_remote = True
                try:
                    self._choose_target(int(action.get("target", 0)))
                finally:
                    self._applying_remote = False
            else:
                self.remote_actions.popleft()

    # 作用：按远端技能类型调用规则层对应操作。
    # 输入：action。
    # 输出：无（返回 None）。
    def _apply_remote_skill(self, action):
        skill = action.get("skill")
        if skill == "peek":
            position = action.get("pos")
            if isinstance(position, int):
                self.game.skill_peek(position)
        elif skill in ("push", "heal", "shuffle"):
            getattr(self.game, "skill_" + skill)()

    # 作用：消费对局事件，串行推进播报和行动转换。
    # 输入：dt 时间步（秒）。
    # 输出：无（返回 None）。
    def _poll_events(self, dt):
        durations = {"turn": 0.8, "turn_end": 0.8, "round_start": 1.2,
                     "round_end": 1.2, "upright": 2.4, "judgment": 3.0}
        for entry in self.game.events:
            kind = entry.get("kind")
            if (entry["seq"] >= self._event_seq and not entry.get("hidden")
                    and (kind in durations or kind == "skill")):
                self.toasts.append(dict(entry))
                if kind in ("turn_end", "round_end"):
                    self.toasts.append({"kind": "gap"})
        self._event_seq = self.game.event_seq
        was_active = self.toast_timer > 0
        self.toast_timer = max(0.0, self.toast_timer - dt)
        if self.toast_timer > 0:
            return
        self.broadcast = None
        self.toast = ""
        if not self.toasts:
            return
        entry = self.toasts[0]
        kind = entry.get("kind")
        if kind == "turn":
            settled = all(abs(node["y"] - (i + 1)) < 0.001
                          and not node["born"]
                          for i, node in enumerate(self.hud.nodes))
            if not settled:
                self._turn_ready_time = 0.0
                return
            if not was_active:
                self._turn_ready_time += dt
            if self._turn_ready_time < 1.0:
                return
            self._turn_ready_time = 0.0
        self.toasts.pop(0)
        if kind == "gap":
            self.toast_timer = 0.6
        elif kind == "skill":
            self.toast = entry["text"]
            self.toast_timer = TOAST_TIME
        else:
            self.broadcast = entry
            self.toast_timer = durations[kind]

    # 作用：绘制当前事件播报或文字提示。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度。
    # 输出：无（返回 None）。
    def _draw_toast(self, surface, ui, width):
        if not self.toast:
            return
        text = ui.font(metrics.LAYOUT['fate.toast.font_20'], bold=True).render(self.toast, True, style.C_TEXT)
        size = (text.get_width() + ui.px(40),
                text.get_height() + ui.px(18))
        plate = pygame.Surface(size, pygame.SRCALPHA)
        plate.fill((12, 8, 15, 228))
        pygame.draw.rect(plate, (150, 96, 48), plate.get_rect(), 1,
                         border_radius=ui.px(8))
        rect = pygame.Rect(0, 0, *size)
        rect.center = (width // 2, ui.px(96))
        _layout_rect = surface.blit(plate, rect.topleft)
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_toast.677', ('fate.toast.font_20',))
        _layout_rect = surface.blit(text, text.get_rect(center=rect.center))
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_toast.678', ('fate.toast.font_20',))
        if self.toasts:
            more = ui.font(metrics.LAYOUT['fate.toast.font_13']).render(
                f"还有 {len(self.toasts)} 条…", True, style.C_TEXT_DIM)
            _layout_rect = surface.blit(more, more.get_rect(
                center=(width // 2, rect.bottom + ui.px(12))))
            metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_toast.682', ('fate.toast.font_13', 'fate.toast.font_20'))

    # 作用：绘制当前场景及其状态和覆盖层。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def draw(self, surface):
        super().draw(surface)
        if self.phase == "over":
            return
        ui = metrics.Ui(*surface.get_size())
        width, height = surface.get_size()
        self._draw_skills(surface, ui, width, height)
        if self.broadcast:
            draw_broadcast(surface, self.rects, self.broadcast)
            return
        if self.phase == "placing":
            self._draw_placement(surface, ui, width, height)
        elif self.phase == "target":
            self._draw_target(surface, ui, width, height)
        if self.peek is not None:
            self._draw_peek(surface, ui)
        if self.tab_held:
            self._draw_tab(surface, ui, width, height)
        self._draw_toast(surface, ui, width)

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
        ui = metrics.Ui(width, surface.get_height())
        height = surface.get_height()
        self.hud.draw_status(surface, self)
        self._draw_action_bar(surface, ui)
        self._draw_message(surface, ui, width)
        hint_text = ("Space 暂停/继续 · 1/2/3 倍速 · ESC 退出"
                     if self.agent_match else
                     "ESC 退出对局 · 按住 Tab 看完整状态")
        hint = ui.font(metrics.LAYOUT['fate.topbar.font_15']).render(
            hint_text, True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(hint, (ui.px(18), height - ui.px(16)))
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_topbar.715', ('fate.topbar.font_15',))

    # 作用：绘制行动时间轴。
    # 输入：surface 绘制目标、ui 布局缩放工具。
    # 输出：无（返回 None）。
    def _draw_action_bar(self, surface, ui):
        self.hud.draw_timeline(surface, self)

    # 作用：绘制技能按钮、费用和可用状态。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度、height 高度。
    # 输出：无（返回 None）。
    def _draw_skills(self, surface, ui, width, height):
        player = self.game.current_player()
        usable = self.game.usable_skills()
        for key, rect in self._skill_rects(width, height).items():
            can = usable[key] and player.human
            metrics.region(surface, rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_skills.766' + ':' + str(key), ('fate.skill_bottom', 'fate.skill_gap', 'fate.skill_h', 'fate.skill_w'))
            pygame.draw.rect(surface, (24, 14, 30), rect,
                             border_radius=ui.px(9))
            if self.skill_mode == "peek" and key == "peek" and can:
                metrics.region(surface, rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_skills.769' + ':' + str(key), ('fate.skill_bottom', 'fate.skill_gap', 'fate.skill_h', 'fate.skill_w'))
                pygame.draw.rect(surface, (78, 44, 82), rect,
                                 border_radius=ui.px(9))
            metrics.region(surface, rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_skills.771' + ':' + str(key), ('fate.skill_bottom', 'fate.skill_gap', 'fate.skill_h', 'fate.skill_w'))
            pygame.draw.rect(surface, style.C_ACCENT if can
                             else (74, 52, 38), rect, 2,
                             border_radius=ui.px(9))
            if key == "peek" and player.free_peeks > 0:
                label = f"{SKILL_SHORT[key]} 免费"
            else:
                label = f"{SKILL_SHORT[key]} {self.game.skill_cost(key)}"
            colour = style.C_TEXT if can else (128, 112, 104)
            text = ui.font(metrics.LAYOUT['fate.skills.font_17'], bold=True).render(label, True, colour)
            _layout_rect = surface.blit(text, text.get_rect(
                center=(rect.centerx, rect.centery)))
            metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_skills.780' + ':' + str(key), ('fate.skill_bottom', 'fate.skill_gap', 'fate.skill_h', 'fate.skill_w', 'fate.skills.font_17'))
            if not can:
                veil = pygame.Surface(rect.size, pygame.SRCALPHA)
                veil.fill((8, 6, 12, 110))
                _layout_rect = surface.blit(veil, rect.topleft)
                metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_skills.785' + ':' + str(key), ('fate.skill_bottom', 'fate.skill_gap', 'fate.skill_h', 'fate.skill_w'))

    # 作用：绘制当前阶段的操作提示。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度。
    # 输出：无（返回 None）。
    def _draw_message(self, surface, ui, width):
        if not self.message or self.message_timer <= 0 or self.toast:
            return
        if self.broadcast or self.phase in ("placing", "target") or self.tab_held:
            return                       # 弹窗 / Tab 自己有说明，别叠一层字
        text, colour = self.message, style.C_ACCENT
        label = ui.font(metrics.LAYOUT['fate.message.font_18'], bold=True).render(text, True, colour)
        plate = pygame.Surface((label.get_width() + ui.px(24),
                                label.get_height() + ui.px(8)),
                               pygame.SRCALPHA)
        plate.fill((12, 8, 15, 190))
        rect = label.get_rect(center=(
            width // 2, ui.px(metrics.LAYOUT["fate.hud.message_y"])))
        _layout_rect = surface.blit(plate, plate.get_rect(center=rect.center))
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_message.823', ('fate.message.font_18', 'fate.hud.message_y'))
        _layout_rect = surface.blit(label, rect)
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_message.824', ('fate.message.font_18', 'fate.hud.message_y'))

    # 作用：绘制待放牌及三个牌位选择界面。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度、height 高度。
    # 输出：无（返回 None）。
    def _draw_placement(self, surface, ui, width, height):
        veil = pygame.Surface((width, height), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 150))
        surface.blit(veil, (0, 0))
        player = self.game.current_player()
        rects = self._placement_rects(width, height)
        panel = pygame.Rect(rects[0].x - ui.px(metrics.LAYOUT['fate.placement_pad']),
                            rects[0].y - ui.px(metrics.LAYOUT['fate.placement_top']),
                            rects[-1].right - rects[0].x + ui.px(metrics.LAYOUT['fate.placement_width_pad']),
                            rects[0].h + ui.px(metrics.LAYOUT['fate.placement_height_pad']))
        metrics.region(surface, panel, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_placement.837', ('fate.placement_height_pad', 'fate.placement_pad', 'fate.placement_top', 'fate.placement_width_pad', 'fate.slot_dy', 'fate.slot_gap', 'fate.slot_h', 'fate.slot_w'))
        style.draw_panel(surface, panel, radius=ui.px(16))
        title = ui.font(metrics.LAYOUT['fate.placement.font_26'], bold=True).render(
            f"{player.name} · 配对成功 · {self.placement_value} 号牌",
            True, style.C_ACCENT)
        _layout_rect = surface.blit(title, title.get_rect(
            center=(panel.centerx, panel.y + ui.px(34))))
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_placement.841', ('fate.placement.font_26', 'fate.placement_height_pad', 'fate.placement_pad', 'fate.placement_top', 'fate.placement_width_pad', 'fate.slot_dy', 'fate.slot_gap', 'fate.slot_h', 'fate.slot_w'))
        sub = ui.font(metrics.LAYOUT['fate.placement.font_16']).render(
            "点击一个空牌位放入（牌值在区间内才是正位）",
            True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(sub, sub.get_rect(
            center=(panel.centerx, panel.y + ui.px(76))))
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_placement.846', ('fate.placement.font_16', 'fate.placement_height_pad', 'fate.placement_pad', 'fate.placement_top', 'fate.placement_width_pad', 'fate.slot_dy', 'fate.slot_gap', 'fate.slot_h', 'fate.slot_w'))
        for index, (rect, name) in enumerate(zip(rects, SLOT_NAMES)):
            slot = player.slots[index]
            low, high = SLOT_RANGES[index]
            upright = player.slot_upright(index, self.placement_value)
            tip = "正位" if upright else "逆位"
            colour = style.C_ACCENT if upright else style.C_DANGER
            label = ui.font(metrics.LAYOUT['fate.placement.font_16'], bold=True).render(
                f"{name} · {low}-{high}", True, style.C_ACCENT)
            _layout_rect = surface.blit(label, label.get_rect(
                center=(rect.centerx, rect.y - ui.px(26))))
            metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_placement.856' + ':' + str(index), ('fate.placement.font_16', 'fate.slot_dy', 'fate.slot_gap', 'fate.slot_h', 'fate.slot_w'))
            if slot is None:
                plate = pygame.Surface(rect.size, pygame.SRCALPHA)
                pygame.draw.rect(plate, (*style.C_TEXT_DIM, 24),
                                 plate.get_rect(),
                                 border_radius=ui.px(10))
                pygame.draw.rect(plate, (*style.C_TEXT_DIM, 110),
                                 plate.get_rect(), ui.px(2),
                                 border_radius=ui.px(10))
                _layout_rect = surface.blit(plate, rect.topleft)
                metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_placement.866' + ':' + str(index), ('fate.slot_dy', 'fate.slot_gap', 'fate.slot_h', 'fate.slot_w'))
                tag = ui.font(metrics.LAYOUT['fate.placement.font_19'], bold=True).render(
                    f"放入（{tip}）", True, colour)
                _layout_rect = surface.blit(tag, tag.get_rect(
                    center=(rect.centerx, rect.centery)))
                metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_placement.869' + ':' + str(index), ('fate.placement.font_15', 'fate.placement.font_19', 'fate.slot_dy', 'fate.slot_gap', 'fate.slot_h', 'fate.slot_w'))
            else:
                card = Card(index + 1)
                card.value = slot["value"]
                card.flip = 1.0
                metrics.region(surface, rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_placement.875' + ':' + str(index), ('fate.slot_dy', 'fate.slot_gap', 'fate.slot_h', 'fate.slot_w'))
                style.draw_card(surface, card, rect, deck=self.deck,
                                back=assets.BACK_SIMPLE)
                tag = ui.font(metrics.LAYOUT['fate.placement.font_15'], bold=True).render(
                    "正位" if slot["upright"] else "逆位", True,
                    style.C_ACCENT if slot["upright"] else style.C_DANGER)
                _layout_rect = surface.blit(tag, tag.get_rect(
                    center=(rect.centerx, rect.bottom + ui.px(12))))
                metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_placement.880' + ':' + str(index), ('fate.placement.font_15', 'fate.placement.font_19', 'fate.slot_dy', 'fate.slot_gap', 'fate.slot_h', 'fate.slot_w'))

    # 作用：绘制伤害目标选择界面。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度、height 高度。
    # 输出：无（返回 None）。
    def _draw_target(self, surface, ui, width, height):
        veil = pygame.Surface((width, height), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 150))
        surface.blit(veil, (0, 0))
        rects = self._target_rects(width, height)
        panel = pygame.Rect(0, 0, ui.px(metrics.LAYOUT['fate.target_panel_w']), ui.px(metrics.LAYOUT['fate.target_panel_pad'] + len(rects) * (metrics.LAYOUT['fate.target_h'] + metrics.LAYOUT['fate.target_gap'])))
        panel.center = (width // 2, height // 2)
        metrics.region(surface, panel, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_target.891', ('fate.target_dy', 'fate.target_gap', 'fate.target_h', 'fate.target_panel_pad', 'fate.target_panel_w', 'fate.target_w'))
        style.draw_panel(surface, panel, radius=ui.px(16))
        title = ui.font(metrics.LAYOUT['fate.target.font_26'], bold=True).render(
            "选择一名玩家，造成 1 点伤害", True, style.C_ACCENT)
        _layout_rect = surface.blit(title, title.get_rect(
            center=(panel.centerx, panel.y + ui.px(32))))
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_target.894', ('fate.target.font_26', 'fate.target_dy', 'fate.target_gap', 'fate.target_h', 'fate.target_panel_pad', 'fate.target_panel_w', 'fate.target_w'))
        current = self.game.current_player()
        for player, rect in rects:
            metrics.region(surface, rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_target.898', ('fate.target.button_font', 'fate.target_dy', 'fate.target_gap', 'fate.target_h', 'fate.target_w'))
            style.draw_button(surface, rect,
                              f"{player.name}  ·  HP {player.hp}/{player.max_hp}"
                              f"  ·  星辰 {player.dust}",
                              primary=player is current,
                              text_size=ui.px(metrics.LAYOUT['fate.target.button_font']))

    # 作用：绘制限时窥视牌值。
    # 输入：surface 绘制目标、ui 布局缩放工具。
    # 输出：无（返回 None）。
    def _draw_peek(self, surface, ui):
        if not self.rects:
            return
        position, value = self.peek
        rect = self.rects.get(position)
        if rect is None or position in self.removed:
            return
        plate = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(plate, (0, 0, 0, 170), plate.get_rect(),
                         border_radius=ui.px(8))
        surface.blit(plate, rect.topleft)
        text = ui.font(metrics.LAYOUT['fate.peek.font_40'], bold=True).render(str(value), True,
                                             style.C_ACCENT)
        _layout_rect = surface.blit(text, text.get_rect(center=rect.center))
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_peek.918', ('fate.peek.font_40',))

    # 作用：取得本地视角玩家的辅助记忆。
    # 输入：无。
    # 输出：本地视角的玩家记忆。
    def _memory(self):
        if self.seats is not None and self.my_seat is not None:
            return self.game.players[self.my_seat].memory
        return self.game.players[0].memory

    # 作用：绘制完整状态或已放置牌阵的 Tab 面板。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度、height 高度。
    # 输出：无（返回 None）。
    def _draw_tab(self, surface, ui, width, height):
        draw_status_tab(surface, ui, width, height,
                        self.game.status_rows(),
                        self.game.queue_rows(),
                        self.game.current)

    # 作用：绘制最终结果、统计和返回按钮。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度、height 高度。
    # 输出：无（返回 None）。
    def _draw_result(self, surface, ui, width, height):
        veil = pygame.Surface((width, height), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 180))
        surface.blit(veil, (0, 0))
        panel = pygame.Rect(0, 0, max(1, min(width - ui.px(metrics.LAYOUT['fate.result_margin_x']), ui.px(metrics.LAYOUT['fate.result_w']))),
                            max(1, min(height - ui.px(metrics.LAYOUT['fate.result_margin_y']), ui.px(metrics.LAYOUT['fate.result_h']))))
        panel.center = (width // 2, height // 2)
        metrics.region(surface, panel, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_result.942', ('fate.result_h', 'fate.result_margin_x', 'fate.result_margin_y', 'fate.result_w'))
        style.draw_panel(surface, panel, radius=ui.px(18))
        winner = (self.game.players[self.game.winner]
                  if self.game.winner is not None else None)
        title = ui.font(metrics.LAYOUT['fate.result.font_36'], bold=True).render(
            "命运对战 · 结算", True, style.C_ACCENT)
        _layout_rect = surface.blit(title, title.get_rect(
            center=(panel.centerx, panel.y + ui.px(40))))
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_result.947', ('fate.result.font_36', 'fate.result_h', 'fate.result_margin_x', 'fate.result_margin_y', 'fate.result_w'))
        text = f"{winner.name} 获胜" if winner else "无人获胜"
        result = ui.font(metrics.LAYOUT['fate.result.font_24'], bold=True).render(text, True, style.C_TEXT)
        _layout_rect = surface.blit(result, result.get_rect(
            center=(panel.centerx, panel.y + ui.px(80))))
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_result.951', ('fate.result.font_24', 'fate.result_h', 'fate.result_margin_x', 'fate.result_margin_y', 'fate.result_w'))
        y = panel.y + ui.px(118)
        for player in self.game.players:
            line = (f"{player.name:<8}  HP {player.hp:>2}/{player.max_hp}"
                    f"  星辰 {player.dust}"
                    + ("  已淘汰" if not player.alive else ""))
            colour = (style.C_ACCENT if player is winner else style.C_TEXT_DIM)
            _layout_rect = surface.blit(ui.font(metrics.LAYOUT['fate.result.font_17']).render(line, True, colour),
                         (panel.x + ui.px(58), y))
            metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_result.959', ('fate.result.font_17', 'fate.result_h', 'fate.result_margin_x', 'fate.result_margin_y', 'fate.result_w'))
            y += ui.px(28)
        steps = ui.font(metrics.LAYOUT['fate.result.font_15']).render(
            f"共 {self.game.step_count} 次行动 · 剩余 {self.game.remaining()}"
            f" 张牌", True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(steps, steps.get_rect(
            center=(panel.centerx, panel.bottom - ui.px(122))))
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_result.965', ('fate.result.font_15', 'fate.result_h', 'fate.result_margin_x', 'fate.result_margin_y', 'fate.result_w'))
        if self.seats is not None:
            note = ui.font(metrics.LAYOUT['fate.result.font_14']).render(
                "联机对局：真人座位由本人操作，掉线座位由人机接管",
                True, style.C_TEXT_DIM)
            _layout_rect = surface.blit(note, note.get_rect(
                center=(panel.centerx, panel.bottom - ui.px(98))))
            metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.scene.FateBattleScene._draw_result.971', ('fate.result.font_14', 'fate.result_h', 'fate.result_margin_x', 'fate.result_margin_y', 'fate.result_w'))
        buttons = self._result_buttons(width, height)
        if "restart" in buttons:
            metrics.region(surface, buttons['restart'], 'modes.fate_battle.pygame.scene.FateBattleScene._draw_result.975', ('fate.result.button_font', 'fate.result_button_bottom', 'fate.result_button_gap', 'fate.result_button_h', 'fate.result_button_w', 'fate.result_h', 'fate.result_margin_x', 'fate.result_margin_y', 'fate.result_w'))
            style.draw_button(surface, buttons["restart"], "再来一局",
                              primary=True, text_size=ui.px(metrics.LAYOUT['fate.result.button_font']))
        metrics.region(surface, buttons['menu'], 'modes.fate_battle.pygame.scene.FateBattleScene._draw_result.977', ('fate.result.button_font', 'fate.result_button_bottom', 'fate.result_button_gap', 'fate.result_button_h', 'fate.result_button_w', 'fate.result_h', 'fate.result_margin_x', 'fate.result_margin_y', 'fate.result_w'))
        style.draw_button(surface, buttons["menu"],
                          "返回房间" if self.online else "返回主菜单",
                          text_size=ui.px(metrics.LAYOUT['fate.result.button_font']))

    # 作用：计算结算页重开及返回按钮的矩形。
    # 输入：width 宽度、height 高度。
    # 输出：按钮名称到 Rect 的字典。
    def _result_buttons(self, width, height):
        ui = metrics.Ui(width, height)
        panel = pygame.Rect(0, 0, max(1, min(width - ui.px(metrics.LAYOUT['fate.result_margin_x']), ui.px(metrics.LAYOUT['fate.result_w']))),
                            max(1, min(height - ui.px(metrics.LAYOUT['fate.result_margin_y']), ui.px(metrics.LAYOUT['fate.result_h']))))
        panel.center = (width // 2, height // 2)
        bw, bh = ui.px(metrics.LAYOUT['fate.result_button_w']), ui.px(metrics.LAYOUT['fate.result_button_h'])
        gap = ui.px(metrics.LAYOUT['fate.result_button_gap'])
        y = panel.bottom - ui.px(metrics.LAYOUT['fate.result_button_bottom'])
        if self.seats is not None:
            menu = pygame.Rect(0, 0, bw, bh)
            menu.center = (panel.centerx, y)
            return {"menu": menu}
        return {
            "restart": pygame.Rect(panel.centerx - bw - gap // 2,
                                   y - bh // 2, bw, bh),
            "menu": pygame.Rect(panel.centerx + gap // 2,
                                y - bh // 2, bw, bh),
        }
