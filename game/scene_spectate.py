"""对局列表与观战页。

房间里的每局游戏都会把状态广播出来（``NetSession.games``）：

* 单人的经典 / 魔女：只有一份 ``solo`` 状态。经典模式广播的是「真人玩家
  视角」（只包含玩家已经翻开过的牌），魔女模式广播的是魔女看到的全部牌；
* 双人：玩家侧发 ``player``（只含玩家已知的牌），魔女侧发 ``witch``（全部
  牌），观战页可以在两个视角之间切换。

观战页只画静态牌桌，不参与判定；ESC / 返回按钮回到房间。
"""
import pygame
from game.presentation import display_surface
from game import layout, metrics, style
from game.card import Card
from game.replay import load_replays
from game.scene_replay import replay_subtitle, replay_title

L = metrics.LAYOUT

KIND_LABELS = {"classic": "经典单人", "witch": "魔女模式",
               "duel": "双人对战", "race": "塔罗竞速",
               "fate": "命运对战"}
MODE_LABELS = {"single": "单次配对", "full": "完全配对"}


# 功能：功能：一局游戏的标题。
# 参数：record。
# 返回：计算结果；无显式结果的分支返回 None。
def game_title(record):
    if record.get("kind") == "duel":
        roles = record.get("roles") or {}
        player = roles.get("player") or "玩家"
        witch = roles.get("witch") or "魔女"
        text = f"{player} vs {witch}"
        if record.get("round"):
            text += f" · 第 {record['round']} 回合"
        return text
    return f"{record.get('owner_nick', '玩家')} · " \
           f"{KIND_LABELS.get(record.get('kind'), '对局')}"


# 功能：功能：一局游戏的副标题。
# 参数：record。
# 返回：计算结果；无显式结果的分支返回 None。
def game_subtitle(record):
    mode = MODE_LABELS.get(record.get("mode"), "单次配对")
    if record.get("kind") in ("race", "fate"):
        return f"{record.get('n', '?')} 对 · 联机"
    text = f"{record.get('n', '?')} 对 · {mode}"
    if record.get("kind") == "duel":
        text += " · 双人"
    return text


# 功能：GameListScene场景及其界面状态。
# 参数：session、tab。
# 返回：类实例。
class GameListScene:
    """对局列表：进行中的对局 + 最近 10 场回放（两个分页）。"""

    ROWS = 7

# 功能：初始化对象状态。
# 参数：session、tab。
# 返回：无。
    def __init__(self, session, tab="live"):
        self.session = session
        self.offset = 0
        self.message = ""
        self.tab = tab if tab in ("live", "replay") else "live"
        self.replays = load_replays()

# 功能：处理entries相关数据或界面。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _entries(self):
        if self.tab == "replay":
            return self.replays
        return self.session.active_games()

# 功能：计算面板rect相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _panel_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["games.panel_w"]),
                           ui.px(L["games.panel_h"]))
        rect.center = (ui.W // 2, ui.px(L["games.panel_y"]))
        return rect

# 功能：功能：顶部的两个分页按钮。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _tab_rects(self, screen):
        ui = metrics.for_screen(screen)
        width, height = ui.px(190), ui.px(42)
        y = ui.px(168)
        live = pygame.Rect(0, 0, width, height)
        live.center = (ui.W // 2 - ui.px(104), y)
        replay = pygame.Rect(0, 0, width, height)
        replay.center = (ui.W // 2 + ui.px(104), y)
        return {"live": live, "replay": replay}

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
        entries = self._entries()
        for entry in entries[self.offset:self.offset + self.ROWS]:
            rect = pygame.Rect(panel.centerx - width // 2, y, width, height)
            rows.append((entry, rect))
            y += ui.px(L["games.row_step"])
        return rows

# 功能：功能：某一行的“观看”按钮。
# 参数：screen、row。
# 返回：对应的矩形区域或区域映射。
    def _watch_rect(self, screen, row):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(110), ui.px(36))
        rect.center = (row.right - ui.px(70), row.centery)
        return rect

# 功能：返回rect相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _back_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["net.cancel_w"]),
                           ui.px(L["net.cancel_h"]))
        rect.center = (ui.W // 2, ui.H - ui.px(74))
        return rect

# 功能：更新update相关数据或界面。
# 参数：dt。
# 返回：无。
    def update(self, dt):
        self.session.poll()
        count = len(self._entries())
        self.offset = max(0, min(self.offset, max(0, count - self.ROWS)))

# 功能：处理event相关数据或界面。
# 参数：event。
# 返回：界面动作标识；无动作时为 None。
    def handle_event(self, event):
        screen = display_surface()
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "back"
        if event.type == pygame.MOUSEWHEEL:
            count = len(self._entries())
            self.offset = max(0, min(self.offset - event.y,
                                     max(0, count - self.ROWS)))
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        if self._back_rect(screen).collidepoint(event.pos):
            return "back"
        for tab, rect in self._tab_rects(screen).items():
            if rect.collidepoint(event.pos):
                self.tab = tab
                self.offset = 0
                if tab == "replay":
                    self.replays = load_replays()
                return None
        for entry, row in self._row_rects(screen):
            if self._watch_rect(screen, row).collidepoint(event.pos):
                key = "replay" if self.tab == "replay" else "watch"
                return (key, entry["id"])
        return None

# 功能：绘制draw相关数据或界面。
# 参数：screen。
# 返回：无。
    def draw(self, screen):
        ui = metrics.for_screen(screen)
        style.draw_intro_bg(screen, ui.W, ui.H)
        title = ui.font(metrics.LAYOUT['spectate.draw.font_48'], bold=True).render(
            "对局列表", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(ui.W // 2, ui.px(L["net.title_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_spectate.GameListScene.draw.155', ('net.title_y', 'spectate.draw.font_48'))
        tabs = self._tab_rects(screen)
        live_count = len(self.session.active_games())
        for tab, rect in tabs.items():
            label = (f"进行中 {live_count}" if tab == "live"
                     else f"回放 {len(self.replays)}")
            metrics.region(screen, rect, 'game.scene_spectate.GameListScene.draw.162', ('spectate.draw.button_font',))
            style.draw_button(screen, rect, label,
                              primary=(self.tab == tab),
                              text_size=ui.px(metrics.LAYOUT['spectate.draw.button_font']))
        panel = self._panel_rect(screen)
        metrics.region(screen, panel, 'game.scene_spectate.GameListScene.draw.166', ('games.panel_h', 'games.panel_w', 'games.panel_y'))
        style.draw_panel(screen, panel, radius=ui.px(18))
        rows = self._row_rects(screen)
        if not rows:
            if self.tab == "live":
                empty_text = "当前房间内无正在进行中的对局"
                hint_text = ("你可以在这里观战房间内其他玩家的对局")
            else:
                empty_text = "暂无最近回放"
                hint_text = "你最近进行的对局可在这里进行回放"
            empty = ui.font(metrics.LAYOUT['spectate.draw.font_24']).render(
                empty_text, True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(empty, empty.get_rect(center=panel.center))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.GameListScene.draw.177', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'spectate.draw.font_24'))
            hint = ui.font(metrics.LAYOUT['spectate.draw.font_16']).render(
                hint_text, True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(hint, hint.get_rect(
                center=(panel.centerx, panel.centery + ui.px(44))))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.GameListScene.draw.180', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'spectate.draw.font_16'))
        for entry, row in rows:
            plate = pygame.Surface(row.size, pygame.SRCALPHA)
            plate.fill((20, 12, 26, 190))
            _layout_rect = screen.blit(plate, row.topleft)
            metrics.region(screen, _layout_rect, 'game.scene_spectate.GameListScene.draw.185', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'games.row_start', 'games.row_step', 'games.row_w'))
            metrics.region(screen, row, 'game.scene_spectate.GameListScene.draw.186', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'games.row_start', 'games.row_step', 'games.row_w'))
            pygame.draw.rect(screen, (86, 54, 34), row, 1,
                             border_radius=ui.px(8))
            if self.tab == "replay":
                name_text = replay_title(entry)
                sub_text = replay_subtitle(entry)
                live = False
            else:
                name_text = game_title(entry)
                sub_text = game_subtitle(entry)
                live = entry.get("status") != "over"
            name = ui.font(metrics.LAYOUT['spectate.draw.font_22'], bold=True).render(
                name_text, True, style.C_TEXT)
            _layout_rect = screen.blit(name, name.get_rect(
                midleft=(row.left + ui.px(18), row.centery - ui.px(9))))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.GameListScene.draw.198', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'games.row_start', 'games.row_step', 'games.row_w', 'spectate.draw.font_22'))
            sub = ui.font(metrics.LAYOUT['spectate.draw.font_15']).render(
                sub_text, True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(sub, sub.get_rect(
                midleft=(row.left + ui.px(18), row.centery + ui.px(13))))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.GameListScene.draw.202', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'games.row_start', 'games.row_step', 'games.row_w', 'spectate.draw.font_15'))
            if self.tab == "live":
                state = ui.font(metrics.LAYOUT['spectate.draw.font_16'], bold=True).render(
                    "进行中" if live else "已结束", True,
                    style.C_SUCCESS if live else style.C_TEXT_DIM)
                _layout_rect = screen.blit(state, state.get_rect(
                    midright=(row.right - ui.px(140), row.centery)))
                metrics.region(screen, _layout_rect, 'game.scene_spectate.GameListScene.draw.208', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'games.row_start', 'games.row_step', 'games.row_w', 'spectate.draw.font_16'))
            metrics.region(screen, self._watch_rect(screen, row), 'game.scene_spectate.GameListScene.draw.210', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'games.row_start', 'games.row_step', 'games.row_w', 'spectate.draw.button_font'))
            style.draw_button(screen, self._watch_rect(screen, row), "观看",
                              primary=(self.tab == "live" and live),
                              text_size=ui.px(metrics.LAYOUT['spectate.draw.button_font']))
        count = len(self._entries())
        if count > self.ROWS:
            more = ui.font(metrics.LAYOUT['spectate.draw.font_15']).render(
                f"共 {count} 场 · 滚轮下滑", True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(more, more.get_rect(
                center=(panel.centerx, panel.bottom - ui.px(24))))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.GameListScene.draw.217', ('games.panel_h', 'games.panel_w', 'games.panel_y', 'spectate.draw.font_15'))
        metrics.region(screen, self._back_rect(screen), 'game.scene_spectate.GameListScene.draw.219', ('net.cancel_h', 'net.cancel_w', 'spectate.draw.button_font'))
        style.draw_button(screen, self._back_rect(screen), "返回房间",
                          text_size=ui.px(metrics.LAYOUT['spectate.draw.button_font']))


# 功能：SpectatorScene场景及其界面状态。
# 参数：session、game_id、role。
# 返回：类实例。
class SpectatorScene:
    """观战：按广播来的状态画牌桌，双人可切换玩家 / 魔女视角。"""

# 功能：初始化对象状态。
# 参数：session、game_id、role。
# 返回：无。
    def __init__(self, session, game_id, role=None):
        self.session = session
        self.game_id = game_id
        self.role = role
        self.cards = {}
        self.rects = {}
        self.message = ""
        self.transitioning = False
        self.transition_timer = 0.0
        self.transition_wait = 0.0
        self.transition_failed = False

# 功能：处理game相关数据或界面。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _game(self):
        return self.session.game(self.game_id)

# 功能：功能：当前视角（双人默认玩家视角；单人的 solo 状态）。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _view_role(self):
        game = self._game()
        if game is None:
            return self.role
        states = game.get("states") or {}
        if self.role in states:
            return self.role
        if self.role is None:
            if "solo" in states:
                self.role = "solo"
            elif "player" in states:
                self.role = "player"
            elif "witch" in states:
                self.role = "witch"
            return self.role
        return self.role

# 功能：获取状态state相关数据或界面。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _state(self):
        return self.session.game_state(self.game_id, self._view_role())

# 功能：功能：这一局有哪些视角可切。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _roles(self):
        game = self._game()
        if game is None:
            return []
        return [role for role in ("player", "witch")
                if role in (game.get("states") or {})]

# 功能：功能：当前是不是魔女视角（魔女模式 / 双人里的魔女侧）。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _witch_view(self):
        game = self._game()
        if game is None:
            return False
        kind = game.get("kind")
        role = self._view_role()
        if kind == "witch":
            return role in ("solo", "witch")
        if kind == "duel":
            return role == "witch"
        return False

# 功能：功能：双人第一回合结束后，找到同一场比赛的下一回合。
# 参数：game。
# 返回：计算结果；无显式结果的分支返回 None。
    def _next_duel_game(self, game):
        if game is None:
            return None
        current_round = int(game.get("round") or 0)
        players = set(game.get("players") or ())
        prefix = str(self.game_id).rsplit("-r", 1)[0]
        for game_id, record in self.session.games.items():
            if record.get("kind") != "duel":
                continue
            if int(record.get("round") or 0) <= current_round:
                continue
            if not str(game_id).startswith(prefix + "-r"):
                continue
            if players and set(record.get("players") or ()) != players:
                continue
            return game_id
        return None

# 功能：功能：切到下一回合的对局。
# 参数：game_id。
# 返回：无。
    def _switch_game(self, game_id):
        self.game_id = game_id
        self.cards.clear()
        self.rects = {}
        self.transitioning = False
        self.transition_timer = 0.0
        self.transition_wait = 0.0
        self.transition_failed = False
        self.message = ""

# 功能：切换rects相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _switch_rects(self, screen):
        ui = metrics.for_screen(screen)
        roles = self._roles()
        if len(roles) < 2:
            return {}
        width = ui.px(L["spec.switch_w"])
        height = ui.px(L["spec.switch_h"])
        gap = ui.px(8)
        out = {}
        x = ui.W - ui.px(20) - width
        for role in reversed(roles):
            out[role] = pygame.Rect(x, ui.px(L["spec.switch_y"]),
                                    width, height)
            x -= width + gap
        return out

# 功能：返回rect相关数据或界面。
# 参数：screen。
# 返回：对应的矩形区域或区域映射。
    def _back_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(170), ui.px(48))
        rect.center = (ui.W - ui.px(120), ui.H - ui.px(60))
        return rect

# 功能：更新update相关数据或界面。
# 参数：dt。
# 返回：无。
    def update(self, dt):
        self.session.poll()
        game = self._game()
        if game is None:
            self.message = "这局已经结束了"
            return
        if game.get("status") != "over":
            self.transitioning = False
            self.transition_timer = 0.0
            self.transition_failed = False
            self.message = ""
            return
        # 双人第一回合结束：先看“交换角色”的小转场，再自动进第二回合。
        if (game.get("kind") == "duel"
                and int(game.get("round") or 0) < 2):
            if not self.transitioning:
                if self.transition_failed:
                    return
                self.transitioning = True
                self.transition_timer = 1.5
                self.transition_wait = 0.0
            self.transition_timer = max(0.0, self.transition_timer - dt)
            self.message = ""
            if self.transition_timer <= 0.0:
                next_id = self._next_duel_game(game)
                if next_id is not None:
                    self._switch_game(next_id)
                else:
                    self.transition_wait += dt
                    if self.transition_wait > 4.0:
                        self.transitioning = False
                        self.transition_failed = True
                        self.message = "对局已结束"
            return
        self.message = "对局已结束"

# 功能：处理event相关数据或界面。
# 参数：event。
# 返回：界面动作标识；无动作时为 None。
    def handle_event(self, event):
        screen = display_surface()
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "back"
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        if self._back_rect(screen).collidepoint(event.pos):
            return "back"
        for role, rect in self._switch_rects(screen).items():
            if rect.collidepoint(event.pos):
                self.role = role
                return None
        return None

# 功能：绘制draw相关数据或界面。
# 参数：screen。
# 返回：无。
    def draw(self, screen):
        width, height = screen.get_size()
        surface = screen
        style.fill_bg(surface)
        style.draw_table(surface, width, height)
        ui = metrics.for_screen(screen)
        game = self._game()
        state = self._state() or {}
        n = int(state.get("n") or (game or {}).get("n") or 4)
        mode = state.get("mode") or (game or {}).get("mode") or "single"
        deck = int((game or {}).get("deck") or 0)
        self._draw_header(screen, ui, game, state, n, mode)
        self._draw_board(screen, ui, n, mode, state, deck)
        if self.transitioning:
            self._draw_transition(screen, ui, width, height)
        elif game is None:
            text = ui.font(metrics.LAYOUT['spectate.draw.font_26'], bold=True).render(
                "这局已经结束（或离开了房间）", True, style.C_DANGER)
            _layout_rect = screen.blit(text, text.get_rect(center=(width // 2, height // 2)))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene.draw.407', ('spectate.draw.font_22', 'spectate.draw.font_26'))
        elif game.get("status") == "over":
            text = ui.font(metrics.LAYOUT['spectate.draw.font_22'], bold=True).render(
                "对局已结束 · 画面停留在最后一帧", True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(text, text.get_rect(
                center=(width // 2, height - ui.px(96))))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene.draw.411', ('spectate.draw.font_22', 'spectate.draw.font_26'))
        metrics.region(screen, self._back_rect(screen), 'game.scene_spectate.SpectatorScene.draw.413', ('spectate.draw.button_font',))
        style.draw_button(screen, self._back_rect(screen), "返回房间",
                          text_size=ui.px(metrics.LAYOUT['spectate.draw.button_font']))

# 功能：功能：标题 / 状态 / 视角切换按钮。
# 参数：screen、ui、game、state、n、mode。
# 返回：无。
    def _draw_header(self, screen, ui, game, state, n, mode):
        if game is not None:
            title_text = game_title(game)
        else:
            title_text = "观战"
        title = ui.font(metrics.LAYOUT['spectate.header.font_30'], bold=True).render(
            title_text, True, style.C_ACCENT)
        _layout_rect = screen.blit(title, (ui.px(24), ui.px(L["spec.title_y"])))
        metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_header.424', ('spec.title_y', 'spectate.header.font_30'))
        parts = [f"{n} 对"]
        kind = (game or {}).get("kind") if game is not None else None
        if kind in ("race", "fate"):
            parts.append("联机")
        else:
            parts.append(MODE_LABELS.get(mode, "单次配对"))
        steps = state.get("steps")
        if isinstance(steps, int):
            parts.append(f"{steps} 步")
        elapsed = state.get("elapsed")
        if isinstance(elapsed, (int, float)) and elapsed > 0:
            parts.append(f"{elapsed:.1f} 秒")
        if game is not None and game.get("status") == "over":
            parts.append("已结束")
            score = state.get("score")
            if isinstance(score, (int, float)) and score > 0:
                parts.append(f"得分 {score:,.0f}")
        info = ui.font(metrics.LAYOUT['spectate.header.font_16']).render(
            " · ".join(parts), True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(info, (ui.px(26), ui.px(L["spec.info_y"])))
        metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_header.444', ('spec.info_y', 'spectate.header.font_16'))
        message = state.get("message")
        if message:
            text = ui.font(metrics.LAYOUT['spectate.header.font_18'], bold=True).render(
                message, True, style.C_TEXT)
            _layout_rect = screen.blit(text, (ui.px(26), ui.px(L["spec.info_y"]) + ui.px(26)))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_header.449', ('spec.info_y', 'spec.switch_h', 'spec.switch_w', 'spec.switch_y', 'spectate.header.font_16', 'spectate.header.font_18'))
        if len(self._roles()) >= 2:
            roles = self._game().get("roles") or {}
            for role, rect in self._switch_rects(screen).items():
                nick = roles.get(role, "玩家" if role == "player" else "魔女")
                label = ("玩家视角" if role == "player" else "魔女视角")
                metrics.region(screen, rect, 'game.scene_spectate.SpectatorScene._draw_header.455', ('spec.switch_h', 'spec.switch_w', 'spec.switch_y', 'spectate.header.button_font'))
                style.draw_button(
                    screen, rect, f"{label} · {nick}",
                    primary=(role == self._view_role()),
                    text_size=ui.px(metrics.LAYOUT['spectate.header.button_font']))
        else:
            role = self._view_role()
            kind = (game or {}).get("kind") if game is not None else None
            if kind in ("race", "fate"):
                label = "桌面视角"
            else:
                label = ("魔女视角" if role == "witch" or kind == "witch"
                         else "真人玩家视角")
            text = ui.font(metrics.LAYOUT['spectate.header.font_16'], bold=True).render(
                f"观战视角：{label}", True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(text, text.get_rect(
                topright=(ui.W - ui.px(24), ui.px(L["spec.switch_y"]))))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_header.469', ('spec.switch_h', 'spec.switch_w', 'spec.switch_y', 'spectate.header.font_16', 'spectate.header.font_18'))

# 功能：功能：画牌桌。
# 参数：screen、ui、n、mode、state、deck。
# 返回：无。
    def _draw_board(self, screen, ui, n, mode, state, deck):
        game = self._game() or {}
        kind = game.get("kind")
        if kind == "race":
            self._draw_pair_board(screen, ui, n, mode, state, deck)
            self._draw_race_info(screen, ui, state)
        elif kind == "fate":
            self._draw_fate_board(screen, ui, state)
        elif self._witch_view():
            self._draw_witch_board(screen, ui, n, mode, state, deck)
        else:
            self._draw_pair_board(screen, ui, n, mode, state, deck)

# 功能：功能：通用配对牌桌（玩家视角）。
# 参数：screen、ui、n、mode、state、deck。
# 返回：无。
    def _draw_pair_board(self, screen, ui, n, mode, state, deck):
        top = ui.px(L["game.grid_top"])
        slots = layout.card_rects(2 * n, screen.get_width(),
                                  screen.get_height(), top)
        self.rects = {index + 1: rect for index, rect in enumerate(slots)}
        values = state.get("values") or []
        first = state.get("first")
        second = state.get("second")
        for position, rect in self.rects.items():
            value = values[position] if position < len(values) else 0
            if value == -1:
                self._draw_placeholder(screen, rect)
                continue
            card = self.cards.get(position)
            if card is None:
                card = Card(position)
                self.cards[position] = card
            if value and value > 0:
                card.value = value
                card.flip = card.flip_target = 1.0
                card.vanish = 0.0
                card.num_alpha = 1.0
            else:
                card.value = 0
                card.flip = card.flip_target = 0.0
                card.vanish = 0.0
            metrics.region(screen, rect, 'game.scene_spectate.SpectatorScene._draw_pair_board.513' + ':' + str(position), ('game.grid_top', 'game.card_gap', 'game.card_bottom', 'game.card_margin', 'game.card_scale'))
            style.draw_card(screen, card, rect, deck=deck)
            if position == first or position == second:
                metrics.region(screen, rect, 'game.scene_spectate.SpectatorScene._draw_pair_board.515' + ':' + str(position), ('game.grid_top', 'game.card_gap', 'game.card_bottom', 'game.card_margin', 'game.card_scale'))
                pygame.draw.rect(screen, style.C_ACCENT, rect, 3,
                                 border_radius=ui.px(10))

# 功能：功能：魔女视角：牌背 + 幽灵数字；玩家点选后红框（选中）和黄框（候选）。
# 参数：screen、ui、n、mode、state、deck。
# 返回：无。
    def _draw_witch_board(self, screen, ui, n, mode, state, deck):
        top = ui.px(L["game.grid_top"])
        slots = layout.card_rects(2 * n, screen.get_width(),
                                  screen.get_height(), top)
        self.rects = {index + 1: rect for index, rect in enumerate(slots)}
        values = state.get("values") or []
        par = state.get("par") or []
        pending = state.get("pending")
        candidates = set(state.get("candidates") or ())
        revealed = set(state.get("revealed") or ())
        witch_phase = (state.get("phase") == "witch" and bool(candidates))
        for position, rect in self.rects.items():
            removed = (position < len(par) and par[position] == -1)
            if removed:
                self._draw_placeholder(screen, rect)
                continue
            value = values[position] if position < len(values) else 0
            if value == -1:
                self._draw_placeholder(screen, rect)
                continue
            card = self.cards.get(position)
            if card is None:
                card = Card(position)
                self.cards[position] = card
            face_up = position in revealed
            card.value = value if face_up else 0
            card.flip = card.flip_target = 1.0 if face_up else 0.0
            card.vanish = 0.0
            card.num_alpha = 1.0
            metrics.region(screen, rect, 'game.scene_spectate.SpectatorScene._draw_witch_board.548' + ':' + str(position), ('game.grid_top', 'game.card_gap', 'game.card_bottom', 'game.card_margin', 'game.card_scale'))
            style.draw_card(screen, card, rect, deck=deck)
            if not face_up and value > 0:
                self._draw_ghost_value(screen, ui, rect, value)
            if witch_phase and position not in candidates:
                veil = pygame.Surface(rect.size, pygame.SRCALPHA)
                veil.fill((6, 5, 9, 150))
                _layout_rect = screen.blit(veil, rect.topleft)
                metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_witch_board.554' + ':' + str(position), ('game.grid_top', 'game.card_gap', 'game.card_bottom', 'game.card_margin', 'game.card_scale'))
            if position in candidates:
                metrics.region(screen, rect, 'game.scene_spectate.SpectatorScene._draw_witch_board.556' + ':' + str(position), ('game.grid_top', 'game.card_gap', 'game.card_bottom', 'game.card_margin', 'game.card_scale'))
                pygame.draw.rect(screen, style.C_ACCENT, rect, 4,
                                 border_radius=ui.px(10))
            if position == pending:
                metrics.region(screen, rect, 'game.scene_spectate.SpectatorScene._draw_witch_board.559' + ':' + str(position), ('game.grid_top', 'game.card_gap', 'game.card_bottom', 'game.card_margin', 'game.card_scale'))
                pygame.draw.rect(screen, style.C_DANGER, rect, 5,
                                 border_radius=ui.px(10))

# 功能：功能：魔女看到的幽灵数字。
# 参数：screen、ui、rect、value。
# 返回：无。
    def _draw_ghost_value(self, screen, ui, rect, value):
        size = max(16, int(rect.width * 0.40 / max(0.01, ui.s)))
        font = ui.font(size, bold=True)
        text = font.render(str(value), True, (255, 240, 214))
        text.set_alpha(225)
        radius = max(16, int(rect.width * 0.20))
        plate = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        pygame.draw.circle(plate, (12, 9, 16, 200),
                           (radius, radius), radius)
        screen.blit(plate, (rect.centerx - radius, rect.centery - radius))
        screen.blit(text, text.get_rect(center=rect.center))

# 功能：功能：双人回合之间的转场。
# 参数：screen、ui、width、height。
# 返回：无。
    def _draw_transition(self, screen, ui, width, height):
        veil = pygame.Surface((width, height), pygame.SRCALPHA)
        veil.fill((4, 3, 7, 178))
        screen.blit(veil, (0, 0))
        title = ui.font(metrics.LAYOUT['spectate.transition.font_36'], bold=True).render(
            "正在交换双方角色", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(width // 2, height // 2 - ui.px(12))))
        metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_transition.582', ('spectate.transition.font_36',))
        sub = ui.font(metrics.LAYOUT['spectate.transition.font_18']).render(
            "下一回合即将开始…", True, style.C_TEXT_DIM)
        _layout_rect = screen.blit(sub, sub.get_rect(
            center=(width // 2, height // 2 + ui.px(34))))
        metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_transition.586', ('spectate.transition.font_18',))

# 功能：功能：竞速观战的比分与当前回合。
# 参数：screen、ui、state。
# 返回：无。
    def _draw_race_info(self, screen, ui, state):
        names = state.get("players") or []
        if not names:
            return
        scores = state.get("scores") or [0] * len(names)
        turn = int(state.get("turn") or 0)
        panel = pygame.Rect(ui.W - ui.px(372), ui.px(74),
                            ui.px(348), ui.px(96))
        style.draw_panel(screen, panel, radius=ui.px(12))
        pad = ui.px(14)
        score = "   ".join(
            f"{names[index]} {scores[index]}"
            for index in range(min(len(names), len(scores))))
        text = ui.font(metrics.LAYOUT['spectate.race_info.font_17'], bold=True).render(score, True, style.C_TEXT)
        _layout_rect = screen.blit(text, (panel.x + pad, panel.y + ui.px(10)))
        metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_race_info.604', ('spectate.race_info.font_17',))
        current = (names[turn] if 0 <= turn < len(names) else "—")
        line = ui.font(metrics.LAYOUT['spectate.race_info.font_14']).render(f"当前：{current}", True, style.C_ACCENT)
        _layout_rect = screen.blit(line, (panel.x + pad, panel.y + ui.px(38)))
        metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_race_info.607', ('spectate.race_info.font_14',))
        claimed = state.get("claimed") or []
        if claimed:
            took = " / ".join(str(len(values)) for values in claimed)
            info = ui.font(metrics.LAYOUT['spectate.race_info.font_13']).render(f"已收牌：{took}", True,
                                      style.C_TEXT_DIM)
            _layout_rect = screen.blit(info, (panel.x + pad, panel.y + ui.px(62)))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_race_info.613', ('spectate.race_info.font_13',))

# 功能：功能：命运对战观战：行动队列 + 每位玩家的 HP / 星辰 / 三个牌位。
# 参数：screen、ui、state。
# 返回：无。
    def _draw_fate_board(self, screen, ui, state):
        players = state.get("players") or []
        width, height = screen.get_size()
        panel_w = min(width - ui.px(120), ui.px(1120))
        panel = pygame.Rect(0, 0, panel_w, ui.px(600))
        panel.center = (width // 2, height // 2)
        style.draw_panel(screen, panel, radius=ui.px(16))
        pad = ui.px(24)
        title = ui.font(metrics.LAYOUT['spectate.fate_board.font_26'], bold=True).render(
            "命运对战 · 观战", True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(panel.centerx, panel.y + ui.px(28))))
        metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_fate_board.626', ('spectate.fate_board.font_26',))
        queue = list(state.get("queue") or [])
        current = int(state.get("current") or 0)
        order = [current] + [index for index in queue if index != current]
        names = [player.get("name", f"玩家{index + 1}")
                 for index, player in enumerate(players)]
        queue_text = "  →  ".join(
            f"[{names[index]}]" if index == current else names[index]
            for index in order if 0 <= index < len(names))
        label = ui.font(metrics.LAYOUT['spectate.fate_board.font_15']).render(f"行动：{queue_text}", True,
                                   style.C_TEXT_DIM)
        _layout_rect = screen.blit(label, label.get_rect(
            center=(panel.centerx, panel.y + ui.px(66))))
        metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_fate_board.638', ('spectate.fate_board.font_15',))
        if not players:
            wait = ui.font(metrics.LAYOUT['spectate.fate_board.font_20']).render("等待观战数据…", True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(wait, wait.get_rect(center=panel.center))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_fate_board.642', ('spectate.fate_board.font_20',))
            return
        count = len(players)
        col_w = (panel.w - pad * 2 - ui.px(16) * (count - 1)) // count
        top = panel.y + ui.px(96)
        for index, player in enumerate(players):
            x = panel.x + pad + index * (col_w + ui.px(16))
            active = index == current
            colour = style.C_ACCENT if active else style.C_TEXT
            name = ui.font(metrics.LAYOUT['spectate.fate_board.font_19'], bold=True).render(
                player.get("name", f"玩家{index + 1}"), True, colour)
            _layout_rect = screen.blit(name, (x, top))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_fate_board.653' + ':' + str(index), ('spectate.fate_board.font_19',))
            hp = int(player.get("hp", 0))
            max_hp = max(1, int(player.get("max_hp", 1)))
            hp_text = ui.font(metrics.LAYOUT['spectate.fate_board.font_13']).render(f"HP {hp}/{max_hp}", True,
                                         style.C_TEXT_DIM)
            _layout_rect = screen.blit(hp_text, (x, top + ui.px(30)))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_fate_board.658' + ':' + str(index), ('spectate.fate_board.font_13',))
            bar = pygame.Rect(x, top + ui.px(50), col_w, ui.px(10))
            pygame.draw.rect(screen, (34, 20, 24), bar,
                             border_radius=ui.px(4))
            if hp > 0:
                fill = bar.copy()
                fill.w = max(1, int(bar.w * hp / max_hp))
                pygame.draw.rect(screen, style.C_DANGER, fill,
                                 border_radius=ui.px(4))
            pygame.draw.rect(screen, (80, 44, 44), bar, 1,
                             border_radius=ui.px(4))
            dust = ui.font(metrics.LAYOUT['spectate.fate_board.font_13']).render(
                f"星辰 {int(player.get('dust', 0))} · "
                f"伤害+{int(player.get('damage_bonus', 0))}",
                True, style.C_TEXT_DIM)
            _layout_rect = screen.blit(dust, (x, top + ui.px(68)))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_fate_board.673' + ':' + str(index), ('spectate.fate_board.font_13',))
            slots = player.get("slots") or [None, None, None]
            slot_w = min(ui.px(58), (col_w - ui.px(16)) // 3)
            slot_h = int(slot_w * 1.45)
            for slot_index, slot in enumerate(slots[:3]):
                rect = pygame.Rect(
                    x + slot_index * (slot_w + ui.px(8)),
                    top + ui.px(96), slot_w, slot_h)
                pygame.draw.rect(screen, (18, 12, 22), rect,
                                 border_radius=ui.px(6))
                pygame.draw.rect(screen, (96, 66, 40), rect, 1,
                                 border_radius=ui.px(6))
                if slot:
                    value = slot.get("value", "?")
                    upright = bool(slot.get("upright"))
                    text = ui.font(metrics.LAYOUT['spectate.fate_board.font_22'], bold=True).render(
                        str(value), True, style.C_TEXT)
                    _layout_rect = screen.blit(text, text.get_rect(
                        center=(rect.centerx, rect.centery - ui.px(6))))
                    metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_fate_board.690' + ':' + str(index) + ':' + str(slot), ('spectate.fate_board.font_16', 'spectate.fate_board.font_22'))
                    mark = ui.font(metrics.LAYOUT['spectate.fate_board.font_12']).render(
                        "正" if upright else "逆", True,
                        style.C_SUCCESS if upright else style.C_DANGER)
                    _layout_rect = screen.blit(mark, mark.get_rect(
                        center=(rect.centerx, rect.bottom - ui.px(14))))
                    metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_fate_board.695' + ':' + str(index) + ':' + str(slot), ('spectate.fate_board.font_12',))
                else:
                    dash = ui.font(metrics.LAYOUT['spectate.fate_board.font_16']).render("—", True, style.C_TEXT_DIM)
                    _layout_rect = screen.blit(dash, dash.get_rect(center=rect.center))
                    metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_fate_board.699' + ':' + str(index) + ':' + str(slot), ('spectate.fate_board.font_16',))
        values = state.get("values") or []
        if len(values) > 1:
            count = len(values) - 1
            cols = min(10, max(4, int(count ** 0.5) + 1))
            rows = max(1, (count + cols - 1) // cols)
            area = pygame.Rect(
                panel.x + pad, panel.y + ui.px(330),
                panel.w - pad * 2, panel.h - ui.px(392))
            gap = ui.px(4)
            cell_w = min(ui.px(42),
                         (area.w - gap * (cols - 1)) // max(1, cols))
            cell_h = min(ui.px(58),
                         (area.h - gap * (rows - 1)) // max(1, rows))
            left = area.centerx - (cell_w * cols + gap * (cols - 1)) // 2
            top = area.y
            for index in range(count):
                value = values[index + 1] if index + 1 < len(values) else 0
                col = index % cols
                row = index // cols
                rect = pygame.Rect(left + col * (cell_w + gap),
                                   top + row * (cell_h + gap),
                                   cell_w, cell_h)
                if value == -1:
                    continue
                pygame.draw.rect(screen, (18, 12, 22), rect,
                                 border_radius=ui.px(4))
                pygame.draw.rect(screen, (86, 58, 38), rect, 1,
                                 border_radius=ui.px(4))
                if value > 0:
                    text = ui.font(max(12, cell_h // 2), bold=True).render(
                        str(value), True, style.C_ACCENT)
                    _layout_rect = screen.blit(text, text.get_rect(center=rect.center))
                    metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_fate_board.731' + ':' + str(index), ('spectate.fate_board.font_16', 'spectate.fate_board.font_22'))
                else:
                    pygame.draw.circle(screen, (72, 58, 74), rect.center,
                                       max(2, cell_w // 10))
        message = state.get("message")
        if message:
            text = ui.font(metrics.LAYOUT['spectate.fate_board.font_16']).render(message, True, style.C_TEXT)
            _layout_rect = screen.blit(text, text.get_rect(
                center=(panel.centerx, panel.bottom - ui.px(26))))
            metrics.region(screen, _layout_rect, 'game.scene_spectate.SpectatorScene._draw_fate_board.738', ('spectate.fate_board.font_16', 'spectate.fate_board.font_22'))

# 功能：功能：被收走的格子。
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
