"""主程序：窗口、场景状态机、主循环、界面调试、联机比赛流程。"""
import os
import random
import subprocess
import sys

import pygame

from game import assets, config, presentation
from game.chat_box import ChatBox
from game.confirm_dialog import ConfirmDialog
from modes.classic.judge.game import MainGame, WitchGame
from game.debug_editor import LayoutEditor
from game.paths import asset_path
from game.replay import ReplayRecorder, get_replay
from game.scene_intro import IntroScene
from game.scene_debug_options import DebugOptionsScene
from game.scene_net import LobbyScene, ResultScene, RoomScene, RpsScene
from game.scene_replay import (FateReplayScene, ReplayListScene,
                               ReplayScene)
from game.scene_spectate import GameListScene, SpectatorScene
from modes.classic.pygame.scene_setup import SetupScene
from modes.classic.pygame.scene_standard import StandardScene
from modes.classic.pygame.scene_stats import StatsScene
from game.scene_mode_setup import ModeSetupScene, DEFAULT_SETTINGS
from game.scene_settings import SettingsScene
from game.scene_tutorial import TutorialScene
from modes.classic.pygame.scene_witch import WitchScene
from modes.three_spread.pygame.scene import ThreeSpreadScene
from modes.fool_journey.pygame.scene import FoolJourneyScene
from modes.tarot_race.pygame.scene import TarotRaceScene
from modes.fate_battle.judge.game import MAX_PLAYERS as MAX_FATE_PLAYERS
from modes.fate_battle.pygame.scene import FateBattleScene
from net import (NetSession, RemotePlayerPort, RemoteWitchPort,
                 new_room_code)
from net.relay import LoopbackHub
from net.session import new_game_id

# 调试模式下的场景跳转：三个设置页各占一个键，联机页用 Ctrl+1/2。
DEBUG_JUMP_KEYS = {
    pygame.K_F1: "intro",
    pygame.K_F4: "setup_classic",
    pygame.K_F5: "setup_witch",
    pygame.K_F6: "setup_net",
    pygame.K_F7: "standard",
    pygame.K_F8: "witch",
    pygame.K_F9: "stats",
    pygame.K_F10: "tutorial",
    pygame.K_F11: "lobby",
    pygame.K_F12: "room",
}
DEBUG_CTRL_KEYS = {
    pygame.K_1: "rps",
    pygame.K_2: "result",
    pygame.K_3: "fool_journey",
    pygame.K_4: "setup_race",
    pygame.K_5: "setup_fate",
}

# 塔罗玩法：场景名 -> 设置页的模式 key（退出对局时回到自己的设置页）。
SCENE_MODES = {
    "tarot_race": "tarot_race",
    "fate_battle": "fate_battle",
}


# 功能：App场景及其界面状态。
# 参数：screen、settings、fullscreen。
# 返回：类实例。
class App:
    """开始页 -> 设置页 / 联机 -> 对局；另有统计、教程和调试面板。"""

    # 功能：初始化窗口与状态。
    # 参数：screen 可选的现成画面（测试/冒烟时用）；settings 可选的初始设置；
    #       fullscreen 是否直接全屏启动（也给 --fullscreen 用）。
    # 返回：实例。
    def __init__(self, screen=None, settings=None, fullscreen=False):
        self._owns_screen = screen is None
        self.fullscreen = False
        self._windowed_size = (config.DEFAULT_W, config.DEFAULT_H)
        self.window_size = self._windowed_size
        self.presentation = None
        self.settings_scene = None
        if screen is not None:
            presentation.deactivate()
            self.screen = screen
        else:
            # 真实窗口按实际尺寸创建；UI 固定画在 1440x900 的 canvas 上，
            # 背景由 draw_intro_bg / draw_table 拉伸画到整个窗口。
            self.window = pygame.display.set_mode(
                self._windowed_size, pygame.RESIZABLE)
            self.presentation = presentation.Presentation(self.window)
            presentation.activate(self.presentation)
            self.screen = self.presentation.canvas
            if fullscreen:
                self.set_fullscreen(True)
        pygame.display.set_caption("魔女的游戏 · The Witch's Game")
        icon = asset_path("images", "icon.png")
        if os.path.exists(icon):
            try:
                pygame.display.set_icon(pygame.image.load(icon))
            except Exception:
                pass
        self.clock = pygame.time.Clock()
        self.running = True
        self.config = {
            "n": 4, "obs_time": 2.0, "strict": False,
            "deck": 0, "difficulty": 4,
            "pairing": "single", "reaction": 3,
        }
        if settings:
            self.config.update(settings)
        self.scene = "intro"
        self.setup_mode = "classic"      # classic / witch / net
        self.setup_online = False        # 房间里的单人开局（经典 / 魔女）
        self.mode_settings = {mode: dict(values)
                              for mode, values in DEFAULT_SETTINGS.items()}
        self.mode_setup = None           # 塔罗玩法的设置页
        self.debug = False
        self.editor = LayoutEditor()
        self.intro = IntroScene()
        self.debug_options = None
        self.setup = None
        self.standard = None
        self.witch = None
        self.spread = None
        self.fool_journey = None
        self.tarot_race = None
        self.tarot_duel = None
        self.fate_battle = None
        self.stats = None
        self.tutorial = None
        self.lobby = None
        self.room = None
        self.rps = None
        self.result = None
        self.games_scene = None          # 进行中的对局列表
        self.game_list_tab = "live"
        self.spectator = None            # 观战页
        self.replays_scene = None        # 回放列表
        self.replay_scene = None         # 回放步进页
        self.replay_origin = "replays"
        self.net = None                  # NetSession
        self.net_join_code = None
        self.chat: ChatBox | None = None
        self._round_reported = False
        self.debug_hold = False          # 调试跳转时停在联机页，不自动进对局
        self.quit_dialog = ConfirmDialog(
            "是否退出游戏?", [], confirm_text="是", cancel_text="否")
        self.exit_dialog = ConfirmDialog(
            "退出对局？",
            ["退出后本局不会保存，也不会记入回放。",
             "对手会回到房间。"],
            confirm_text="退出对局", cancel_text="继续游戏")

# 功能：功能：开始页。
# 参数：无。
# 返回：无。
    def _show_intro(self):
        # 主菜单常驻，返回时保留分类、子项、焦点和滚轮位置。
        self.debug_options = None
        self.setup = None
        self.mode_setup = None
        self.standard = None
        self.witch = None
        self.spread = None
        self.tarot_race = None
        self.tarot_duel = None
        self.fate_battle = None
        self.stats = None
        self.tutorial = None
        self.lobby = None
        self.room = None
        self.rps = None
        self.result = None
        self.games_scene = None
        self.spectator = None
        self.replays_scene = None
        self.replay_scene = None
        self.scene = "intro"

# 功能：功能：设置页。
# 参数：mode、net、start_label、online。
# 返回：无。
    def _show_setup(self, mode, net=False, start_label=None, online=False):
        self.setup_mode = mode
        self.setup_online = online
        self.setup = SetupScene(mode, self.config, net=net,
                                start_label=start_label, online=online)
        self.standard = None
        self.witch = None
        self.scene = "setup"

# 功能：功能：统计页。
# 参数：无。
# 返回：无。
    def _show_stats(self):
        self.stats = StatsScene()
        self.scene = "stats"

# 功能：功能：教程占位页。
# 参数：topic。
# 返回：无。
    def _show_tutorial(self, topic=None):
        self.tutorial = TutorialScene(topic)
        self.scene = "tutorial"

# 功能：功能：三牌阵（经典完全配对 + 三个牌位）。没有设置页：固定 22 对 / 3 秒。
# 参数：无。
# 返回：无。
    def _show_fool_journey(self):
        self.fool_journey = FoolJourneyScene()
        self.mode_setup = None
        self.standard = None
        self.witch = None
        self.scene = "fool_journey"

# 功能：显示threespread相关数据或界面。
# 参数：n、obs_time、assist。
# 返回：无。
    def _show_three_spread(self, n=22, obs_time=3.0, assist=False):
        self.spread = ThreeSpreadScene(
            n=n, obs_time=obs_time, assist=assist,
            seed=random.randrange(1, 10 ** 6))
        self.mode_setup = None
        self.standard = None
        self.witch = None
        self.scene = "three_spread"

# 功能：功能：塔罗竞速（双人轮流 + 命运牌 + 边缘收牌）。
# 参数：config、seats、session、my_mid、game_id、bot_tiers、seed、agent_match。
# 返回：无。
    def _show_tarot_race(self, config=None, seats=None, session=None,
                         my_mid=None, game_id=None, bot_tiers=None,
                         seed=None, agent_match=False):
        config = config or self.mode_settings["tarot_race"]
        self.tarot_race = TarotRaceScene(
            n=config["n"], obs_time=config["obs_time"],
            assist=config.get("assist", False),
            bot_tier=config.get("player_bot", config.get("bot", 2)),
            bot_tiers=bot_tiers,
            seats=seats, session=session, my_mid=my_mid,
            game_id=game_id, agent_match=agent_match,
            seed=seed if seed else random.randrange(1, 10 ** 6))
        self.mode_setup = None
        self.standard = None
        self.witch = None
        self.scene = "tarot_race"

# 功能：功能：命运对战（多人轮流 + 三牌位 + 裁决）。
# 参数：config、names、human、bot_tiers、agent_match。
# 返回：无。
    def _show_fate_battle(self, config=None, names=None, human=True,
                          bot_tiers=None, agent_match=False):
        config = config or self.mode_settings["fate_battle"]
        players = len(names) if names else config["players"]
        self.fate_battle = FateBattleScene(
            n=config["n"], players=players, obs_time=config["obs_time"],
            names=names, assist=config.get("assist", False),
            bot_tier=config.get("bot", 2),
            bot_tiers=(bot_tiers if bot_tiers is not None
                       else config.get("bots")),
            human=human, agent_match=agent_match,
            seed=random.randrange(1, 10 ** 6))
        self.mode_setup = None
        self.standard = None
        self.witch = None
        self.scene = "fate_battle"

# 功能：启动agentbattle相关数据或界面。
# 参数：config。
# 返回：无。
    def _start_agent_battle(self, config=None):
        if self.mode_setup is None:
            return
        mode = self.mode_setup.mode
        config = dict(config or self.mode_setup.config)
        self.mode_settings[mode] = config
        if mode == "tarot_duel":
            self._start_local_tarot_duel(config, agent_match=True)
        elif mode == "tarot_race":
            self._show_tarot_race(config, agent_match=True)
        else:
            players = int(config["players"])
            tiers = [int(config.get("bot", 2))]
            tiers.extend(int(tier) for tier in config.get("bots", [])[:players - 1])
            self._show_fate_battle(config, bot_tiers=tiers,
                                   human=True, agent_match=True)

# 功能：功能：塔罗玩法的设置页（三牌阵 / 竞速 / 命运）。
# 参数：mode。
# 返回：无。
    def _show_mode_setup(self, mode):
        self.mode_setup = ModeSetupScene(
            mode, self.mode_settings.get(mode), debug=self.debug)
        self.standard = None
        self.witch = None
        self.spread = None
        self.tarot_race = None
        self.tarot_duel = None
        self.fate_battle = None
        self.scene = "mode_setup"

# 功能：功能：按设置页的选择开对应的塔罗玩法。
# 参数：无。
# 返回：无。
    def _start_mode(self):
        if self.mode_setup is None:
            self._show_intro()
            return
        mode = self.mode_setup.mode
        config = dict(self.mode_setup.config)
        self.mode_settings[mode] = config
        if mode == "tarot_duel":
            self._start_local_tarot_duel(config)
        elif mode == "tarot_race":
            self._show_tarot_race(config)
        else:
            self._show_fate_battle(config)

# 功能：功能：本地双人配对赛按固定玩家 / 魔女顺序完成两局。
# 参数：config、agent_match。
# 返回：无。
    def _start_local_tarot_duel(self, config=None, agent_match=False):
        config = dict(config or self.mode_settings["tarot_duel"])
        self.mode_settings["tarot_duel"] = dict(config)
        self.tarot_duel = {"config": config, "round": 1, "results": [],
                           "agent_match": bool(agent_match)}
        self.standard = StandardScene(
            config["n"], obs_time=config["obs_time"],
            difficulty=config["witch_bot"], seed=random.randrange(1, 10**6),
            deck=config.get("deck", assets.DECK_SIMPLE), mode=config["pairing"],
            reaction=config["reaction"], timed=True, record=False,
            assist=config.get("assist", False),
            agent_player_match=agent_match)
        self.standard.duel_label = "塔罗配对-双人 | 第 1 局 Player"
        self.witch = None
        self.scene = "standard"

# 功能：处理localtarotduel相关数据或界面。
# 参数：无。
# 返回：无。
    def _restart_local_tarot_duel(self):
        if self.tarot_duel is None:
            return
        self._start_local_tarot_duel(
            self.tarot_duel["config"],
            agent_match=self.tarot_duel.get("agent_match", False))

# 功能：推进localtarotduel相关数据或界面。
# 参数：scene。
# 返回：无。
    def _advance_local_tarot_duel(self, scene):
        duel = self.tarot_duel
        if (duel is None or not scene.game.over or scene.phase != "over"
                or duel.get("finished") or len(duel["results"]) >= duel["round"]):
            return
        game = scene.game
        duel["results"].append({"turns": game.step_count,
                                "time": float(getattr(scene, "elapsed", 0.0))})
        if duel["round"] == 1:
            if duel.get("agent_match"):
                self._begin_local_duel_round2()
            else:
                self.scene = "tarot_duel_round_result"
        else:
            from net.match import compare_results
            duel["winner"] = compare_results(*duel["results"])
            duel["finished"] = True
            self.scene = "tarot_duel_result"

# 功能：开始localduelround2相关数据或界面。
# 参数：无。
# 返回：无。
    def _begin_local_duel_round2(self):
        duel = self.tarot_duel
        config = duel["config"]
        duel["round"] = 2
        self.witch = WitchScene(
            config["n"], reaction=config["reaction"], obs_time=config["obs_time"],
            difficulty=config["player_bot"], seed=random.randrange(1, 10**6),
            deck=config.get("deck", assets.DECK_SIMPLE), mode=config["pairing"], record=False,
            assist=config.get("assist", False))
        self.witch.duel_label = "塔罗配对-双人 | 第 2 局 Witch"
        self.standard = None
        self.scene = "witch"

# 功能：处理resultbuttons相关数据或界面。
# 参数：无。
# 返回：对应的矩形区域或区域映射。
    def _duel_result_buttons(self):
        from game import metrics
        ui = metrics.for_screen(self.screen)
        y = ui.H // 2 + ui.px(120)
        return {
            "continue": pygame.Rect(ui.W // 2 - ui.px(180), y,
                                    ui.px(160), ui.px(54)),
            "restart": pygame.Rect(ui.W // 2 + ui.px(
                -80 if self.tarot_duel.get("finished") else 20), y,
                                   ui.px(160), ui.px(54)),
            "menu": pygame.Rect(ui.W // 2 - ui.px(80), y + ui.px(72),
                                ui.px(160), ui.px(48)),
        }

# 功能：绘制duelresult相关数据或界面。
# 参数：无。
# 返回：无。
    def _draw_duel_result(self):
        from game import metrics, style
        ui = metrics.for_screen(self.screen)
        width, height = self.screen.get_size()
        style.draw_intro_bg(self.screen, width, height)
        duel = self.tarot_duel
        round_one = duel["results"][0]
        round_two = duel["results"][1] if len(duel["results"]) > 1 else None
        title = ("第 1 局完成" if not duel.get("finished") else
                 "平局" if duel["winner"] == 0 else
                 "你获胜" if duel["winner"] > 0 else "对手获胜")
        heading = ui.font(32, bold=True).render("塔罗配对-双人对战", True, style.C_ACCENT)
        self.screen.blit(heading, heading.get_rect(center=(width // 2, ui.px(160))))
        lines = [title,
                 f"你（第 1 局 Player）：{round_one['turns']} 步 / {round_one['time']:.2f} 秒",
                 (f"对手（第 2 局 Player）：{round_two['turns']} 步 / {round_two['time']:.2f} 秒"
                  if round_two is not None else "第 2 局：你将作为 Witch"),
                 "步数少者胜；步数相同再比较用时。"]
        for index, line in enumerate(lines):
            font = ui.font(42 if index == 0 else 26, bold=index == 0)
            text = font.render(line, True, style.C_TEXT)
            self.screen.blit(text, text.get_rect(center=(width // 2,
                               ui.px(290 + index * 66))))
        labels = ({"continue": "继续第 2 局", "restart": "整场重开",
                   "menu": "返回设置"} if not duel.get("finished") else
                  {"restart": "整场重开", "menu": "返回设置"})
        for key, label in labels.items():
            style.draw_button(self.screen, self._duel_result_buttons()[key], label,
                              primary=key == ("restart" if duel.get("finished") else "continue"),
                              text_size=ui.px(22))

# 功能：功能：组队开局时把对局登记进大厅目录，供其他人观战。
# 参数：mode、info。
# 返回：无。
    def _announce_party_game(self, mode, info):
        session = self.net
        if session is None:
            return
        game_id = info.get("game_id")
        if not game_id or game_id in session.games:
            return
        host_mid = session.host_mid or session.my_mid
        host_name = session.nick_of(host_mid) or session.my_name()
        session.begin_game(
            game_id, kind=mode, owner=host_mid, owner_nick=host_name,
            players=list(info.get("roster") or []),
            roles={"solo": host_name},
            n=int(info.get("n", 22)), mode="full", deck=1)

# 功能：功能：多人房间里组队开一局塔罗玩法。
# 参数：mode、roster、seed、info。
# 返回：无。
    def _start_tarot_party(self, mode, roster, seed=None, info=None):
        info = dict(info or {})
        self._announce_party_game(mode, info)
        if mode == "race":
            config = dict(self.mode_settings["tarot_race"])
            config["n"] = int(info.get("n", config["n"]))
            config["obs_time"] = float(info.get("obs_time",
                                               config["obs_time"]))
            config["bot"] = int(info.get("bot", config.get("bot", 2)))
            config["assist"] = bool(info.get("assist",
                                             config.get("assist", False)))
            seats = info.get("seats")
            self._show_tarot_race(
                config, seats=seats, session=self.net,
                my_mid=self.net.my_mid if self.net else None,
                game_id=info.get("game_id"),
                bot_tiers=([int(seat.get("tier", 2)) for seat in seats]
                           if seats else None),
                seed=seed)
            return
        roster = list(roster)[:MAX_FATE_PLAYERS]
        if len(roster) < 2:
            if self.room is not None:
                self.room.message = "至少要有 2 个座位才能开局"
            return
        config = self.mode_settings["fate_battle"]
        seats = info.get("seats")
        bot_tiers = ([int(seat.get("tier", 2)) for seat in seats]
                     if seats else None)
        self.fate_battle = FateBattleScene(
            n=int(info.get("n", config["n"])),
            players=len(roster),
            obs_time=float(info.get("obs_time", config["obs_time"])),
            names=roster, online=True,
            assist=bool(info.get("assist", config.get("assist", False))),
            bot_tier=int(info.get("bot", config.get("bot", 2))),
            bot_tiers=bot_tiers,
            seats=seats, game_id=info.get("game_id"),
            session=self.net, my_mid=self.net.my_mid if self.net else None,
            seed=seed if seed else random.randrange(1, 10 ** 6))
        self.standard = None
        self.witch = None
        self.scene = "fate_battle"

# 功能：功能：联机大厅。
# 参数：mode。
# 返回：无。
    def _show_lobby(self, mode="create"):
        self.lobby = LobbyScene(mode)
        self.setup = None
        self.standard = None
        self.witch = None
        self.room = None
        self.rps = None
        self.result = None
        self.games_scene = None
        self.spectator = None
        self.replays_scene = None
        self.replay_scene = None
        self.scene = "lobby"

# 功能：功能：自己的默认偏好（取当前设置页的选项）。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _net_profile(self):
        config = self.config
        return {
            "n": config["n"],
            "mode": config["pairing"],
            "obs_time": config["obs_time"],
            "strict": config["strict"],
            "reaction": config["reaction"],
            "assist": bool(config.get("assist", False)),
        }

# 功能：功能：进设置页（房主点“前往设置”或收到对手的设置请求）。
# 参数：无。
# 返回：无。
    def _open_net_profile(self):
        session = self.net
        profile = session.profile if session is not None else \
            self._net_profile()
        self.config.update({
            "n": profile["n"],
            "pairing": profile["mode"],
            "obs_time": profile["obs_time"],
            "strict": profile["strict"],
            "reaction": profile["reaction"],
            "assist": bool(profile.get("assist", False)),
        })
        label = ("进入游戏" if session is not None and session.role == "host"
                 else "完成设置")
        self._show_setup("net", net=True, start_label=label)
        self._sync_net_setup()

# 功能：功能：刷新设置页按钮的可用状态和文字。
# 参数：无。
# 返回：无。
    def _sync_net_setup(self):
        if self.setup is None or self.net is None:
            return
        session = self.net
        if session.role == "host":
            ready = session.peer_profile is not None
            self.setup.start_label = "进入游戏"
            self.setup.start_enabled = ready
        else:
            submitted = session.profile_ready
            self.setup.start_label = ("等待房主开始…" if submitted
                                      else "完成设置")
            self.setup.start_enabled = not submitted

# 功能：功能：进入等待房间。
# 参数：无。
# 返回：无。
    def _show_room(self):
        if self.net is None:
            self._show_intro()
            return
        self.room = RoomScene(self.net, self.mode_settings)
        self.games_scene = None
        self.spectator = None
        self.replays_scene = None
        self.replay_scene = None
        self.scene = "room"

# 功能：功能：进行中的对局列表。
# 参数：tab。
# 返回：无。
    def _show_games(self, tab="live"):
        if self.net is None:
            self._show_room()
            return
        self.games_scene = GameListScene(self.net, tab=tab)
        self.game_list_tab = self.games_scene.tab
        self.spectator = None
        self.scene = "games"

# 功能：功能：观战某一局。
# 参数：game_id、role。
# 返回：无。
    def _show_spectator(self, game_id, role=None):
        if self.net is None:
            self._show_room()
            return
        self.spectator = SpectatorScene(self.net, game_id, role)
        self.scene = "spectator"

# 功能：功能：最近 10 场回放列表。
# 参数：无。
# 返回：无。
    def _show_replays(self):
        if self.chat is not None:
            self.chat.end()
        self.replays_scene = ReplayListScene()
        self.replay_scene = None
        self.scene = "replays"

    # 功能：步进查看一场回放。
    # 参数：replay_id 回放 id；origin 返回时回到哪里（replays / games）。
    # 返回：无。
    def _show_replay(self, replay_id, origin="replays"):
        replay = get_replay(replay_id)
        if replay is None:
            return
        if self.chat is not None:
            self.chat.end()
        if (replay.get("kind") == "fate"
                and any(event.get("type") == "state"
                        for event in replay.get("events") or [])):
            self.replay_scene = FateReplayScene(replay)
        else:
            self.replay_scene = ReplayScene(replay)
        self.replay_origin = origin
        self.scene = "replay"

# 功能：功能：划拳页。
# 参数：无。
# 返回：无。
    def _show_rps(self):
        self.rps = RpsScene(self.net)
        self.scene = "rps"

# 功能：功能：比赛结果页。
# 参数：无。
# 返回：无。
    def _show_net_result(self):
        self.result = ResultScene(self.net)
        self.scene = "result"

# 功能：功能：离开当前对局：联机回房间，单机回设置页。
# 参数：无。
# 返回：无。
    def _leave_game(self):
        if self.net is not None:
            # 双人比赛：中途退出 = 认负，对手直接获胜。
            if (self.net.match_peer is not None
                    and self.net.phase in ("settings", "rps", "round")):
                self.net.forfeit_match()
            else:
                # 组队局：通知同局其他真人；命运记为 HP 归零，竞速判对手胜。
                if self.scene == "fate_battle" and self.fate_battle is not None:
                    seat = self.fate_battle.my_seat
                    if seat is not None:
                        self.net.party_send_quit(seat)
                elif (self.scene == "tarot_race"
                      and self.tarot_race is not None):
                    seat = self.tarot_race.my_seat
                    if seat is not None:
                        self.net.party_send_quit(seat)
                scene = self._active_game() if self.scene in (
                    "standard", "witch") else None
                game = getattr(scene, "game", None) if scene is not None else None
                game_id = getattr(scene, "game_id", None) if scene else None
                # 房间里的单人局：中途退出从列表里删掉，也不会有回放。
                if game_id is not None and game is not None and not game.over:
                    self.net.abandon_game(game_id)
                if self.net.phase in ("rps", "round"):
                    self.net.abort_match()
            self._show_room()
            return
        if self.tarot_duel is not None:
            self.tarot_duel = None
            self._show_mode_setup("tarot_duel")
            return
        mode = SCENE_MODES.get(self.scene)
        if self.scene in ("three_spread", "fool_journey"):
            self._show_intro()
        elif mode is not None:
            self._show_mode_setup(mode)
        else:
            self._show_setup(self.setup_mode)

# 功能：功能：给当前会话挂上聊天框。
# 参数：无。
# 返回：无。
    def _attach_chat(self):
        self.chat = ChatBox(self.net) if self.net is not None else None

# 功能：功能：把自己的状态（空闲 / 游玩 / 观战）同步给房间。
# 参数：无。
# 返回：无。
    def _sync_net_status(self):
        if self.net is None:
            return
        status = "idle"
        if self.scene in ("standard", "witch"):
            game = self._active_game()
            if game is not None and (getattr(game, "net", False)
                                     or getattr(game, "online", False)):
                status = "playing"
        elif self.scene in SCENE_MODES and self.net is not None:
            status = "playing"
        elif self.scene == "spectator":
            status = "watching"
        self.net.set_status(status)

# 功能：功能：房间页用常驻聊天框，其它页面用 MC 浮动聊天。
# 参数：无。
# 返回：无。
    def _sync_chat_mode(self):
        if self.chat is not None:
            self.chat.pinned = (self.scene == "room")

# 功能：功能：关掉联机会话。
# 参数：无。
# 返回：无。
    def _close_net(self):
        if self.net is not None:
            self.net.close()
            self.net = None
        self.chat = None
        self.net_join_code = None

# 功能：功能：按设置页的选择开一局。
# 参数：无。
# 返回：无。
    def _start_game(self):
        self.config = dict(self.setup.config)
        seed = self.config["n"] * 100 + self.config["deck"]
        if self.setup_online and self.net is not None:
            self._start_room_game(seed)
            return
        if self.setup_mode == "witch":
            self.witch = WitchScene(
                self.config["n"], reaction=self.config["reaction"],
                difficulty=self.config["difficulty"], seed=seed,
                deck=0, mode=self.config["pairing"],
                assist=self.config.get("assist", False))
            self.standard = None
            self.scene = "witch"
            return
        self.standard = StandardScene(
            self.config["n"], obs_time=self.config["obs_time"],
            difficulty=self.config["difficulty"], seed=seed,
            deck=self.config["deck"], strict=self.config["strict"],
            mode=self.config["pairing"],
            assist=self.config.get("assist", False))
        self.standard.debug = self.debug
        self.witch = None
        self.scene = "standard"

# 功能：功能：房间里开一局经典 / 魔女（单人，其他人可实时观战）。
# 参数：seed。
# 返回：无。
    def _start_room_game(self, seed):
        session = self.net
        kind = "witch" if self.setup_mode == "witch" else "classic"
        game_id = new_game_id(session.my_mid)
        session.begin_game(
            game_id, kind=kind, owner=session.my_mid,
            owner_nick=session.my_name(), players=[session.my_name()],
            roles={"solo": session.my_name()},
            n=self.config["n"], mode=self.config["pairing"],
            deck=0 if kind == "witch" else self.config["deck"])
        if kind == "witch":
            self.witch = WitchScene(
                self.config["n"], reaction=self.config["reaction"],
                difficulty=self.config["difficulty"], seed=seed,
                deck=0, mode=self.config["pairing"], online=True,
                session=session, game_id=game_id,
                assist=self.config.get("assist", False))
            self.standard = None
            self.scene = "witch"
        else:
            self.standard = StandardScene(
                self.config["n"], obs_time=self.config["obs_time"],
                difficulty=self.config["difficulty"], seed=seed,
                deck=self.config["deck"], strict=self.config["strict"],
                mode=self.config["pairing"], online=True,
                session=session, game_id=game_id,
                assist=self.config.get("assist", False))
            self.standard.debug = self.debug
            self.witch = None
            self.scene = "standard"

# 功能：功能：开房（先进房，再去调参数）。
# 参数：无。
# 返回：无。
    def _create_net_room(self):
        try:
            nick = self.lobby.nick if self.lobby is not None else ""
            self.net = NetSession.host(self._net_profile(), new_room_code(),
                                       nick=nick)
            self._attach_chat()
        except Exception as error:
            if self.lobby is not None:
                self.lobby.message = f"开房失败：{error}"
            return
        self._show_room()

# 功能：功能：加入房间（先进房，再去调参数）。
# 参数：code。
# 返回：无。
    def _join_net_room(self, code):
        try:
            nick = self.lobby.nick if self.lobby is not None else ""
            self.net = NetSession.join(self._net_profile(), code, nick=nick)
            self._attach_chat()
        except Exception as error:
            if self.lobby is not None:
                self.lobby.message = f"加入失败：{error}"
            return
        self._show_room()

# 功能：功能：偏好页点按钮：房主“进入游戏”（同时提交），访客“完成设置”。
# 参数：无。
# 返回：无。
    def _confirm_net_profile(self):
        config = dict(self.setup.config)
        profile = {
            "n": config["n"],
            "mode": config["pairing"],
            "obs_time": config["obs_time"],
            "strict": config["strict"],
            "reaction": config["reaction"],
            "assist": bool(config.get("assist", False)),
        }
        self.config = config
        session = self.net
        if session is None:
            self._show_intro()
            return
        session.submit_profile(profile, start=session.role == "host")
        if session.phase == "rps":
            self._show_rps()
        else:
            self._sync_net_setup()

# 功能：功能：开一局联机回合（按当前回合我该当玩家还是魔女）。
# 参数：无。
# 返回：无。
    def _start_net_round(self):
        session = self.net
        if session is None:
            self._show_intro()
            return
        # 没分出胜负（比如漏收了对方的拳）绝不硬开：否则两边都会以为
        # 自己是魔女，一起等对方选牌。
        if session.rps_winner is None:
            return
        if session.settings is None:
            session._try_merge()
        if session.settings is None:
            return
        settings = session.settings
        n = int(settings.get("n", 4))
        mode = settings.get("mode", "single")
        size = 2 * n
        seed = 1000 + session.round * 37
        session.begin_round(session.round)
        session.request_round_start()
        obs_time = float(settings.get("obs_time", 2.0))
        reaction = float(settings.get("reaction", 3.0))
        strict = bool(settings.get("strict", False))
        assist = bool(settings.get("assist", False))
        self._round_reported = False
        side = session.my_side()
        game_id = f"{session.match_id}-r{session.round}"
        roles = {
            "player": session.my_name() if side == "player"
            else session.peer_name(),
            "witch": session.my_name() if side == "witch"
            else session.peer_name(),
        }
        session.begin_game(
            game_id, kind="duel", owner=session.my_mid,
            owner_nick=session.my_name(),
            players=[session.my_name(), session.peer_name()],
            roles=roles, n=n, mode=mode, deck=0,
            round=session.round)
        recorder = ReplayRecorder(
            "duel", n, mode, deck=0, difficulty=0,
            players=[session.my_name(), session.peer_name()],
            extra={"round": session.round, "online": True,
                   "human_side": side, "obs_time": obs_time})
        if side == "player":
            game = MainGame(n, difficulty=0, seed=seed, obs_time=obs_time,
                            strict=strict, mode=mode, deck=0,
                            witch=RemoteWitchPort(session, size, mode),
                            recorder=recorder)
            self.standard = StandardScene(
                n, obs_time=obs_time, difficulty=0, seed=seed, deck=0,
                strict=strict, mode=mode, game=game, net=True,
                session=session, reaction=reaction, online=True,
                game_id=game_id,
                assist=assist)
            self.standard.debug = self.debug
            self.witch = None
            self.scene = "standard"
        else:
            game = WitchGame(n, difficulty=0, seed=seed, mode=mode,
                             reaction=reaction,
                             player=RemotePlayerPort(session, size),
                             recorder=recorder)
            self.witch = WitchScene(n, reaction=reaction, difficulty=0,
                                    seed=seed, deck=0, mode=mode,
                                    game=game, net=True, session=session,
                                    online=True, game_id=game_id,
                                    assist=assist)
            self.standard = None
            self.scene = "witch"

# 功能：功能：房间页状态变了就切页面（设置 / 划拳）。
# 参数：无。
# 返回：无。
    def _sync_room_phase(self):
        if self.net is None:
            return
        if self.net.phase == "settings":
            if self.scene != "setup" or self.setup_mode != "net":
                self._open_net_profile()
        elif self.net.phase == "rps":
            if self.scene != "rps":
                self._show_rps()

# 功能：功能：比赛结束回房间（不退出）。
# 参数：无。
# 返回：无。
    def _back_to_room(self):
        if self.net is not None:
            self.net.reset_match()
        self._show_room()

# 功能：功能：一回合结束，进入下一回合或看结果。
# 参数：无。
# 返回：无。
    def _advance_round(self):
        session = self.net
        if session is None:
            self._show_intro()
            return
        if session.round < 2:
            session.begin_round(2)
            self._start_net_round()
        else:
            session.phase = "result"
            self._show_net_result()

# 功能：功能：调试：跳到某个场景（联机场景用回环假会话，不连网）。
# 参数：target。
# 返回：无。
    def _debug_jump(self, target):
        self.debug_hold = target in ("room", "rps", "result")
        if target == "intro":
            self._show_intro()
        elif target == "setup":
            mode = self.setup_mode if self.setup_mode != "net" else "classic"
            self._show_setup(mode)
        elif target == "setup_classic":
            self._show_setup("classic")
        elif target == "setup_witch":
            self._show_setup("witch")
        elif target == "setup_net":
            self._show_setup("net", net=True)
        elif target == "three_spread":
            self._show_three_spread()
        elif target == "fool_journey":
            self._show_fool_journey()
        elif target == "setup_race":
            self._show_mode_setup("tarot_race")
        elif target == "setup_fate":
            self._show_mode_setup("fate_battle")
        elif target == "standard":
            self.setup_mode = "classic"
            self.setup = SetupScene("classic", self.config)
            self._start_game()
        elif target == "witch":
            self.setup_mode = "witch"
            self.setup = SetupScene("witch", self.config)
            self._start_game()
        elif target == "stats":
            self._show_stats()
        elif target == "tutorial":
            self._show_tutorial()
        elif target == "lobby":
            self._show_lobby()
        elif target in ("room", "rps", "result"):
            self.net = self._debug_session(target)
            self._attach_chat()
            if target == "room":
                self._show_room()
            elif target == "rps":
                self._show_rps()
            else:
                self._show_net_result()

# 功能：功能：调试：回环上的假联机会话，走到指定阶段。
# 参数：phase。
# 返回：计算结果；无显式结果的分支返回 None。
    def _debug_session(self, phase):
        hub = LoopbackHub()
        profile = self._net_profile()
        host = NetSession.host(profile, "DEBUG", relay=hub.connect(),
                               nick="房主")
        guest = NetSession.join(profile, "DEBUG", relay=hub.connect(),
                                nick="访客")
        for _ in range(5):
            host.poll()
            guest.poll()
        if phase == "room":
            return host
        guest.set_ready(True)
        for _ in range(5):
            host.poll()
            guest.poll()
        host.open_settings()
        for _ in range(5):
            host.poll()
            guest.poll()
        guest.submit_profile(profile)
        for _ in range(5):
            host.poll()
            guest.poll()
        host.submit_profile(profile, start=True)
        for _ in range(5):
            host.poll()
            guest.poll()
        if phase == "rps":
            return host
        host.begin_round(1)
        host.finish_round(7, 20.0)
        guest.begin_round(1)
        guest.finish_round(7, None)
        host.begin_round(2)
        guest.begin_round(2)
        guest.finish_round(9, 25.0)
        host.finish_round(9, None)
        for _ in range(5):
            host.poll()
            guest.poll()
        return host

# 功能：功能：调试：把当前对局直接判成结束（看结算面板）。
# 参数：无。
# 返回：无。
    def _debug_force_over(self):
        scene = self._active_game()
        if scene is None:
            return
        scene.game.over = True
        scene.game.won = True
        if getattr(scene, "session", None) is not None:
            scene.session.phase = "done"
        scene.phase = "over"
        if hasattr(scene, "recorded"):
            scene.recorded = True

# 功能：功能：调试：划拳页自动替对手出拳（回环假会话用）。
# 参数：无。
# 返回：无。
    def _debug_peer_rps(self):
        session = self.net
        if session is None or session.phase != "rps":
            return
        if session.rps_commit and not session.peer_commit:
            session.peer_commit = True
            session.peer_rps = random.choice(("rock", "scissors", "paper"))
            session.poll()

# 功能：功能：打开 tkinter 调试窗口（源码运行时才能用，打包后没有 debug 包）。
# 参数：无。
# 返回：无。
    def _open_debug_window(self):
        if getattr(sys, "frozen", False):
            return
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        try:
            subprocess.Popen([sys.executable, "-m", "debug.window"],
                             cwd=root)
        except Exception:
            pass

# 功能：功能：按名字跳场景（调试面板的跳转按钮用）。
# 参数：name。
# 返回：无。
    def _goto(self, name):
        if name == "intro":
            self._show_intro()
        elif name == "lobby":
            self._show_lobby()
        elif name == "setup":
            self._show_setup(self.setup_mode)
        elif name == "stats":
            self._show_stats()
        elif name == "tutorial":
            self._show_tutorial()
        elif name == "standard":
            self.setup_mode = "classic"
            self.setup = SetupScene("classic", self.config)
            self._start_game()
        elif name == "witch":
            self.setup_mode = "witch"
            self.setup = SetupScene("witch", self.config)
            self._start_game()

# 功能：功能：跑起来。
# 参数：无。
# 返回：无。
    def run(self):
        while self.running:
            dt = min(self.clock.tick(config.FPS) / 1000.0, 0.1)
            self._process_events()
            self._update(dt)
            self._draw()
            pygame.display.flip()

# 功能：功能：当前这一局。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _active_game(self):
        return self.witch if self.scene == "witch" else self.standard

# 功能：功能：当前场景里带“卡牌标注”的那个对象（没有就返回 None）。
# 参数：无。
# 返回：计算结果；无显式结果的分支返回 None。
    def _annotation_scene(self):
        if self.scene in ("standard", "witch"):
            return self._active_game()
        return {"three_spread": self.spread,
                "fool_journey": self.fool_journey,
                "tarot_race": self.tarot_race,
                "fate_battle": self.fate_battle}.get(self.scene)

# 功能：功能：切换全屏 / 窗口（Alt+Enter、--fullscreen 或录制前手动调用）。
# 参数：value。
# 返回：计算结果；无显式结果的分支返回 None。
    def set_fullscreen(self, value):
        if not getattr(self, "_owns_screen", False):
            return False
        value = bool(value)
        if value == self.fullscreen:
            return True
        if value:
            self._windowed_size = self.window.get_size()
            try:
                self.window = pygame.display.set_mode(
                    (0, 0), pygame.FULLSCREEN)
            except pygame.error:
                return False
        else:
            try:
                self.window = pygame.display.set_mode(
                    self._windowed_size, pygame.RESIZABLE)
            except pygame.error:
                return False
        self.presentation.window = self.window
        self.presentation.update()
        self.screen = self.presentation.canvas
        self.fullscreen = value
        if not value:
            self.window_size = tuple(self._windowed_size)
        if getattr(self, "settings_scene", None) is not None:
            self.settings_scene.fullscreen = value
            self.settings_scene.window_size = tuple(self.window_size)
        return True

# 功能：功能：设置窗口大小（窗口模式下立即生效；全屏时先记住）。
# 参数：width、height。
# 返回：计算结果；无显式结果的分支返回 None。
    def set_window_size(self, width, height):
        self.window_size = (int(width), int(height))
        self._windowed_size = self.window_size
        if getattr(self, "settings_scene", None) is not None:
            self.settings_scene.window_size = self.window_size
        if not getattr(self, "_owns_screen", False) or self.fullscreen:
            return True
        try:
            self.window = pygame.display.set_mode(
                self.window_size, pygame.RESIZABLE)
        except pygame.error:
            return False
        self.presentation.window = self.window
        self.presentation.update()
        self.screen = self.presentation.canvas
        return True

# 功能：功能：打开设置页（窗口大小 / 全屏）。
# 参数：无。
# 返回：无。
    def _show_settings(self):
        self.settings_scene = SettingsScene(
            self.window_size, self.fullscreen,
            on_size=self.set_window_size,
            on_fullscreen=self.set_fullscreen)
        self.scene = "settings"

# 功能：功能：分发事件。
# 参数：无。
# 返回：无。
    def _process_events(self):
        self._sync_chat_mode()
        for event in pygame.event.get():
            if self.presentation is not None:
                event = self.presentation.transform_event(event)
            if event.type == pygame.QUIT:
                self.running = False
                return
            if (event.type == pygame.KEYDOWN and event.key == pygame.K_F2
                    and (self.debug or not (self.quit_dialog.active
                                           or self.exit_dialog.active))):
                self.editor.toggle()
                continue
            debug_shortcut = (
                event.type == pygame.KEYDOWN and self.editor.edit_key is None
                and not (self.quit_dialog.active or self.exit_dialog.active)
                and (event.key == pygame.K_F3
                     or (self.debug and event.key in DEBUG_JUMP_KEYS)
                     or (self.debug and getattr(event, "mod", 0) & pygame.KMOD_CTRL
                         and event.key in DEBUG_CTRL_KEYS)))
            if self.editor.active and not debug_shortcut:
                action = self.editor.handle_event(event, self.screen)
                if action and action.startswith("goto:"):
                    self.quit_dialog.close()
                    self.exit_dialog.close()
                    self._goto(action.split(":", 1)[1])
                continue
            if self.quit_dialog.active:
                action = self.quit_dialog.handle_event(event)
                if action == "confirm":
                    self.running = False
                    return
                continue
            if self.exit_dialog.active:
                action = self.exit_dialog.handle_event(event)
                if action == "confirm":
                    self._leave_game()
                continue
            if (event.type == pygame.KEYDOWN
                    and event.key == pygame.K_RETURN
                    and (getattr(event, "mod", 0) & pygame.KMOD_ALT)):
                self.set_fullscreen(not self.fullscreen)
                continue
            if (self.chat is not None
                    and self.scene not in ("replays", "replay")
                    and self.chat.handle_event(event)):
                continue
            if event.type == pygame.KEYDOWN and event.key == pygame.K_F3:
                self.debug = not self.debug
                if self.mode_setup is not None:
                    self.mode_setup.debug = self.debug
                if self.standard is not None:
                    self.standard.debug = self.debug
                continue
            if (self.debug and event.type == pygame.KEYDOWN
                    and event.key in DEBUG_JUMP_KEYS):
                self._debug_jump(DEBUG_JUMP_KEYS[event.key])
                continue
            if (self.debug and event.type == pygame.KEYDOWN
                    and getattr(event, 'mod', 0) & pygame.KMOD_CTRL
                    and event.key in DEBUG_CTRL_KEYS):
                self._debug_jump(DEBUG_CTRL_KEYS[event.key])
                continue
            if (self.debug and event.type == pygame.KEYDOWN
                    and event.key == pygame.K_o
                    and self.scene in ("standard", "witch")):
                self._debug_force_over()
                continue
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                ann = self._annotation_scene()
                if (ann is not None
                        and getattr(ann, "annotator", None) is not None
                        and ann.annotator.active):
                    ann.annotator.close()
                    continue
                if self.scene == "intro":
                    self.quit_dialog.open()
                elif self.scene == "debug_options":
                    if self.debug_options.handle_event(event) == "back":
                        self._show_intro()
                elif self.scene == "setup":
                    if self.net is not None and self.setup_mode == "net":
                        if self.net.match_peer is not None:
                            self.net.forfeit_match()
                        self._show_room()
                    else:
                        self._show_intro()
                elif self.scene in ("stats", "tutorial", "mode_setup",
                                    "settings"):
                    self._show_intro()
                elif self.scene == "lobby":
                    self._close_net()
                    self._show_intro()
                elif self.scene == "room":
                    self._close_net()
                    self._show_lobby()
                elif self.scene == "rps":
                    if self.net is not None:
                        if self.net.match_peer is not None:
                            self.net.forfeit_match()
                        else:
                            self.net.abort_match()
                    self._show_room()
                elif self.scene in ("games", "spectator", "replays"):
                    self._show_room()
                elif self.scene == "replay":
                    if self.replay_origin == "games":
                        self._show_games(self.game_list_tab)
                    else:
                        self._show_replays()
                elif self.scene in ("standard", "witch", "three_spread",
                                    "fool_journey", "tarot_race", "fate_battle"):
                    # 对局中 ESC 先确认，避免误触直接退出 / 中止比赛。
                    if (self.net is not None
                            and self.net.match_peer is not None):
                        self.exit_dialog.title = "退出并认负？"
                        self.exit_dialog.body = [
                            "退出后本局判负，对手直接获胜。",
                            "不会写入回放。"]
                    elif self.tarot_duel is not None:
                        self.exit_dialog.title = "退出对局？"
                        self.exit_dialog.body = [
                            "退出后本次双人配对不会保存，也不会记入回放。",
                            "将返回双人玩法设置。"]
                    elif self.scene in ("tarot_race", "fate_battle"):
                        self.exit_dialog.title = "退出并认负？"
                        self.exit_dialog.body = [
                            ("命运对战：你的 HP 会归零，视为自然淘汰。"
                             if self.scene == "fate_battle" else
                             "塔罗竞速：对手直接获胜。"),
                            "对局不会写入回放。"]
                    else:
                        self.exit_dialog.title = "退出对局？"
                        self.exit_dialog.body = [
                            "退出后本局不会保存，也不会记入回放。",
                            "对手会回到房间。"]
                    self.exit_dialog.open()
                else:
                    self._leave_game()
                continue
            if self.scene in ("tarot_duel_round_result", "tarot_duel_result"):
                buttons = self._duel_result_buttons()
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if (self.scene == "tarot_duel_round_result"
                            and buttons["continue"].collidepoint(event.pos)):
                        self._begin_local_duel_round2()
                    elif "restart" in buttons and buttons["restart"].collidepoint(event.pos):
                        self._restart_local_tarot_duel()
                    elif buttons["menu"].collidepoint(event.pos):
                        self._leave_game()
            elif self.scene == "settings":
                if self.settings_scene.handle_event(event) == "back":
                    self._show_intro()
            elif self.scene == "intro":
                action = self.intro.handle_event(event, self.debug)
                if action == "classic":
                    self._show_setup("classic")
                elif action == "witch":
                    self._show_setup("witch")
                elif action == "net_create":
                    self._show_lobby("create")
                elif action == "net_join":
                    self._show_lobby("join")
                elif action == "tarot_duel_setup":
                    self._show_mode_setup("tarot_duel")
                elif action == "three_spread":
                    self._show_three_spread()
                elif action == "fool_journey":
                    self._show_fool_journey()
                elif action == "tarot_race":
                    self._show_mode_setup("tarot_race")
                elif action == "fate_battle":
                    self._show_mode_setup("fate_battle")
                elif action == "net":
                    self._show_lobby()
                elif action == "replays":
                    self._show_replays()
                elif action == "stats":
                    self._show_stats()
                elif action == "settings":
                    self._show_settings()
                elif isinstance(action, str) and action.startswith("tutorial:"):
                    self._show_tutorial(action.split(":", 1)[1])
                elif action == "tutorial":
                    self._show_tutorial()
                elif action == "layout" and self.debug:
                    self.editor.toggle()
                elif action == "debug_window" and self.debug:
                    self._open_debug_window()
                elif action == "debug_battle" and self.debug:
                    self.debug_options = DebugOptionsScene(
                        page="battle", return_to_intro=True)
                    self.scene = "debug_options"
                elif action == "debug":
                    self.debug = not self.debug
                elif action == "quit":
                    self.quit_dialog.open()
            elif self.scene == "debug_options":
                action = self.debug_options.handle_event(event)
                if action == "back":
                    self._show_intro()
                elif action == "layout":
                    self.editor.toggle()
                elif action == "debug_window":
                    self._open_debug_window()
                elif isinstance(action, tuple) and action[0] == "battle_mode":
                    self._show_mode_setup(action[1])
            elif self.scene == "setup":
                action = self.setup.handle_event(event)
                if action == "start":
                    if self.setup_mode == "net":
                        self._confirm_net_profile()
                    else:
                        self._start_game()
                elif action == "back":
                    if self.net is not None:
                        if self.net.match_peer is not None:
                            self.net.forfeit_match()
                        self._show_room()
                    else:
                        self._show_intro()
            elif self.scene == "mode_setup":
                action = self.mode_setup.handle_event(event)
                if action == "start":
                    self._start_mode()
                elif action == "watch_agents" and self.debug:
                    self._start_agent_battle()
                elif action == "back":
                    self._show_intro()
            elif self.scene == "lobby":
                action = self.lobby.handle_event(event)
                if action == "back":
                    self._show_intro()
                elif action == "create":
                    self._create_net_room()
                elif isinstance(action, tuple) and action[0] == "join":
                    self._join_net_room(action[1])
            elif self.scene == "room":
                action = self.room.handle_event(event)
                if action == "cancel":
                    self._close_net()
                    self._show_lobby()
                elif action == "games":
                    self._show_games()
                elif isinstance(action, tuple) and action[0] == "tarot_start":
                    self._start_tarot_party(*action[1:])
            elif self.scene == "rps":
                if self.rps.handle_event(event) == "cancel":
                    if self.net is not None:
                        self.net.abort_match()
                    self._show_room()
            elif self.scene == "games":
                action = self.games_scene.handle_event(event)
                if action == "back":
                    self._show_room()
                elif isinstance(action, tuple) and action[0] == "watch":
                    self._show_spectator(action[1])
                elif isinstance(action, tuple) and action[0] == "replay":
                    self.game_list_tab = self.games_scene.tab
                    self._show_replay(action[1], origin="games")
            elif self.scene == "spectator":
                if self.spectator.handle_event(event) == "back":
                    self._show_room()
            elif self.scene == "replays":
                action = self.replays_scene.handle_event(event)
                if action == "back":
                    self._show_room()
                elif isinstance(action, tuple) and action[0] == "watch":
                    self._show_replay(action[1])
            elif self.scene == "replay":
                if self.replay_scene.handle_event(event) == "back":
                    if self.replay_origin == "games":
                        self._show_games(self.game_list_tab)
                    else:
                        self._show_replays()
            elif self.scene == "result":
                if self.result.handle_event(event) == "back":
                    self._back_to_room()
            elif self.scene == "stats":
                if self.stats.handle_event(event) == "back":
                    self._show_intro()
            elif self.scene == "tutorial":
                if self.tutorial.handle_event(event) == "back":
                    self._show_intro()
            elif self.scene == "three_spread":
                action = self.spread.handle_event(event)
                if action == "restart":
                    self.spread.restart()
                elif action == "menu":
                    self._show_intro()
            elif self.scene == "fool_journey":
                action = self.fool_journey.handle_event(event)
                if action == "restart":
                    self.fool_journey.reset()
                elif action == "menu":
                    self._show_intro()
            elif self.scene == "tarot_race":
                action = self.tarot_race.handle_event(event)
                if action == "restart":
                    self.tarot_race.restart()
                elif action == "room":
                    self._show_room()
                elif action == "menu":
                    self._show_intro()
            elif self.scene == "fate_battle":
                action = self.fate_battle.handle_event(event)
                if action == "restart":
                    self.fate_battle.restart()
                elif action == "room":
                    self._show_room()
                elif action == "menu":
                    self._show_intro()
            else:
                self._active_game().handle_event(event)

# 功能：功能：推进当前场景。
# 参数：dt。
# 返回：无。
    def _update(self, dt):
        self._sync_chat_mode()
        self.editor.update(dt)
        if self.net is not None:
            self.net.poll()
            self._sync_net_status()
            if (self.net.phase == "result"
                    and self.scene in ("setup", "rps", "standard", "witch")):
                self._show_net_result()
                return
        # 退出确认弹窗打开时暂停对局，别让计时器 / 超时继续跑。
        if self.exit_dialog.active or self.quit_dialog.active:
            return
        if self.scene == "intro":
            self.intro.update(dt)
        elif self.scene == "settings":
            self.settings_scene.update(dt)
        elif self.scene == "setup":
            self.setup.update(dt)
            if self.setup_mode == "net" and self.net is not None:
                self._sync_net_setup()
                if self.net.phase == "rps":
                    self._show_rps()
                elif self.net.phase == "room":
                    self._show_room()
        elif self.scene == "room":
            self.room.update(dt)
            if self.room.pending_start is not None:
                info = self.room.pending_start
                self.room.pending_start = None
                self._start_tarot_party(info["mode"], info["roster"],
                                        info.get("seed"), info)
            else:
                self._sync_room_phase()
        elif self.scene == "rps":
            self._debug_peer_rps()
            self.rps.update(dt)
            if self.net is not None and self.net.phase == "room":
                self._show_room()
            elif (not self.debug_hold
                  and self.net is not None
                  and self.net.rps_winner is not None
                  and (self.rps.finished
                       or (self.net.round_go == self.net.round
                           and self.net.round > 0))):
                self._start_net_round()
        elif self.scene == "result":
            if self.result.update(dt) == "back":
                self._back_to_room()
        elif self.scene == "games":
            self.games_scene.update(dt)
            if self.net is not None and self.net.phase == "settings":
                self._open_net_profile()
        elif self.scene == "spectator":
            self.spectator.update(dt)
            if self.net is None:
                self._show_intro()
        elif self.scene == "replays":
            self.replays_scene.update(dt)
        elif self.scene == "replay":
            self.replay_scene.update(dt)
        elif self.scene == "mode_setup":
            self.mode_setup.update(dt)
        elif self.scene == "three_spread":
            self.spread.update(dt)
        elif self.scene == "fool_journey":
            self.fool_journey.update(dt)
        elif self.scene == "tarot_race":
            self.tarot_race.update(dt)
        elif self.scene == "fate_battle":
            self.fate_battle.update(dt)
        elif self.scene in ("standard", "witch"):
            game = self._active_game()
            game.update(dt)
            if self.tarot_duel is not None and game.game.over:
                self._advance_local_tarot_duel(game)
            self._update_net_round(game)
            if getattr(game, "exit_to_room", False):
                game.exit_to_room = False
                self._show_room()
            elif (self.net is None
                  and getattr(game, "exit_to_menu", False)):
                self._leave_game()

# 功能：功能：联机回合的收尾（报成绩、回合切换）。
# 参数：scene。
# 返回：无。
    def _update_net_round(self, scene):
        session = self.net
        if session is None:
            return
        if session.phase == "result":
            self._show_net_result()
            return
        if session.phase == "room" and getattr(scene, "net", False):
            self._show_room()
            return
        if (session.phase == "round" and scene.game.over
                and not self._round_reported):
            self._round_reported = True
            elapsed = (getattr(scene, "elapsed", None)
                       if session.my_side() == "player" else None)
            session.finish_round(scene.game.step_count, elapsed)
        if getattr(scene, "advance", False) and session.round_ready():
            scene.advance = False
            self._advance_round()

# 功能：功能：画当前场景。
# 参数：无。
# 返回：无。
    def _draw(self):
        from game import metrics
        self._sync_chat_mode()
        self._layout_scene = self.scene
        if self.presentation is not None:
            self.screen = self.presentation.canvas
            self.screen.fill((0, 0, 0, 0))
            self.window.fill((0, 0, 0))
        metrics.begin_regions(self.screen, self.debug or self.editor.active)
        if self.scene == "settings":
            self.settings_scene.draw(self.screen)
        elif self.scene == "intro":
            self.intro.draw(self.screen, self.debug)
        elif self.scene == "debug_options":
            self.debug_options.draw(self.screen)
        elif self.scene == "setup":
            self.setup.draw(self.screen)
        elif self.scene == "lobby":
            self.lobby.draw(self.screen)
        elif self.scene == "room":
            self.room.draw(self.screen)
        elif self.scene == "games":
            self.games_scene.draw(self.screen)
        elif self.scene == "spectator":
            self.spectator.draw(self.screen)
        elif self.scene == "replays":
            self.replays_scene.draw(self.screen)
        elif self.scene == "replay":
            self.replay_scene.draw(self.screen)
        elif self.scene == "rps":
            self.rps.draw(self.screen)
        elif self.scene == "result":
            self.result.draw(self.screen)
        elif self.scene == "stats":
            self.stats.draw(self.screen)
        elif self.scene == "tutorial":
            self.tutorial.draw(self.screen)
        elif self.scene in ("tarot_duel_round_result", "tarot_duel_result"):
            self._draw_duel_result()
        elif self.scene == "mode_setup":
            self.mode_setup.draw(self.screen)
        elif self.scene == "three_spread":
            self.spread.draw(self.screen)
        elif self.scene == "fool_journey":
            self.fool_journey.draw(self.screen)
        elif self.scene == "tarot_race":
            self.tarot_race.draw(self.screen)
        elif self.scene == "fate_battle":
            self.fate_battle.draw(self.screen)
        else:
            self._active_game().draw(self.screen)
        if (self.chat is not None
                and self.scene not in ("replays", "replay")
                and not (self.scene == "room" and self.room is not None
                         and (self.room.picker or self.room.party_open))):
            self.chat.draw(self.screen)
        scene = self._annotation_scene()
        if (scene is not None
                and getattr(scene, "annotator", None) is not None
                and scene.annotator.active):
            scene.draw_annotator(self.screen)
        if self.exit_dialog.active or self.quit_dialog.active:
            metrics.begin_regions(self.screen, self.debug or self.editor.active)
        self.exit_dialog.draw(self.screen)
        self.quit_dialog.draw(self.screen)
        metrics.end_regions()
        if self.debug:
            self._draw_debug_hint()
        self.editor.draw(self.screen)
        if self.presentation is not None:
            self.presentation.present()

# 功能：功能：调试模式下在左下角显示场景跳转键位（两行，免得超宽）。
# 参数：无。
# 返回：无。
    def _draw_debug_hint(self):
        from game import metrics, style
        ui = metrics.for_screen(self.screen)
        lines = (
            "调试: F1 开始 F4 经典设置 F5 魔女设置 F6 双人设置 "
            "F7 经典对局 F8 魔女对局 F9 统计 F10 教程 F11 大厅 F12 房间",
            "Ctrl+1 划拳 Ctrl+2 结果 Ctrl+3/4/5 三牌阵 / 竞速 / 命运设置 "
            "· 命运设置页可启动 AI 观战 · O 结束本局",
        )
        for index, line in enumerate(lines):
            hint = ui.font(14).render(line, True, style.C_DEBUG)
            self.screen.blit(hint, (ui.px(10),
                                    ui.H - ui.px(70) + index * ui.px(18)))

