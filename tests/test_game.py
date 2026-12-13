"""pygame 前端测试：引擎接入（无窗口）+ 场景推进（dummy 驱动）。

运行前会把 SDL 视频驱动设成 dummy，所以不需要真实窗口。
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from game.config import N_CHOICES, OBS_TIMES  # noqa: E402
from modes.classic.pygame.controller import MainGame, WitchGame  # noqa: E402
from game import assets  # noqa: E402
from game.paths import asset_path  # noqa: E402
from game import replay as replay_module  # noqa: E402
from modes.classic.pygame.scene_standard import StandardScene  # noqa: E402
from modes.three_spread.pygame.scene import SLOTS, ThreeSpreadScene  # noqa: E402
from modes.tarot_race.judge.game import TarotRaceGame  # noqa: E402
from modes.tarot_race.pygame.scene import TarotRaceScene  # noqa: E402
from modes.fate_battle.judge.game import FateBattleGame  # noqa: E402
from modes.fate_battle.pygame.scene import FateBattleScene  # noqa: E402
from game.scene_mode_setup import ModeSetupScene, n_choices  # noqa: E402
from game.scene_intro import IntroScene  # noqa: E402

# 场景测试会反复开局，不要往用户目录写回放。
replay_module.ENABLED = False
replay_module.PATH = str(ROOT / "tests" / "_game_replay_test.json")
from modes.classic.pygame.scene_setup import SetupScene  # noqa: E402


# 功能：找一组能配成对的位置（测试用的“作弊”玩家）。
def _matching_pair(game, excluded=()):
    values = game.card_values()
    seen = {}
    for position in range(1, len(values)):
        if position in excluded or values[position] == -1:
            continue
        if values[position] in seen:
            return seen[values[position]], position
        seen[values[position]] = position
    return None


# 功能：引擎接入：作弊玩家一回合配成。
def check_controller_win():
    game = MainGame(4, difficulty=0, seed=0)
    assert game.phase == "first"
    assert game.step_count == 0
    assert game.remaining() == 8
    pair = _matching_pair(game)
    assert pair is not None
    first, second = pair
    value = game.pick(first)
    assert value == game.card_values()[first]
    assert game.phase == "second"
    assert game.is_playable(first) is False
    value = game.pick(second)
    assert value == game.card_values()[second]
    assert game.phase == "settle"
    verdict = game.settle()
    assert verdict == 1
    assert game.won is True
    assert game.over is True
    assert game.phase == "over"
    assert game.step_count == 1
    assert game.turn_pair() == (first, second)


# 功能：引擎接入：没有回合上限，翻多少步都行，配成一对才结束。
def check_controller_no_limit():
    for seed in range(5):
        game = MainGame(3, difficulty=0, seed=seed)
        assert not hasattr(game, "max_steps")
        game.pick(1)
        game.pick(2)
        game.settle()
        # 一直翻下去也不会自己结束（除非碰巧配上）。
        for _ in range(20):
            if game.over:
                break
            game.pick(3)
            game.pick(4)
            game.settle()
            if game.over:
                break
            game.pick(5)
            game.pick(6)
            game.settle()
        assert game.step_count >= 1
        if game.over:
            assert game.won is True


# 功能：引擎接入：难度档位映射到正确的魔女型号。
def check_controller_difficulties():
    from modes.classic.agent.greedy.witch import WITCH_DIFFICULTIES, WitchAgent
    from modes.classic.agent.greedy.witch.heuristic import HeuristicWitch

    for index, difficulty in enumerate(WITCH_DIFFICULTIES):
        game = MainGame(3, difficulty=index, seed=0)
        agent = game.witch.agent
        if difficulty.kind == "search":
            assert isinstance(agent, HeuristicWitch), index
            assert agent.blunder == difficulty.blunder, index
        else:
            assert isinstance(agent, WitchAgent), index
            assert agent.swap_probability == difficulty.swap_probability
        assert agent.mode == "single"


# 功能：场景推进：点击两张牌，翻牌动画走完，结算并进入下一回合。
def check_scene_flow():
    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    scene = StandardScene(3, obs_time=0.1, difficulty=0, seed=1)
    assert scene.phase == "idle"
    pair = _matching_pair(scene.game)
    scene._select_card(pair[0])
    assert scene.phase == "flip1"
    for _ in range(120):
        scene.update(1 / 60)
        if scene.phase == "waiting_j":
            break
    assert scene.phase == "waiting_j", scene.phase
    scene._select_card(pair[1])
    assert scene.phase == "flip2"
    for _ in range(600):
        scene.update(1 / 60)
        if scene.phase == "over":
            break
    assert scene.phase == "over", scene.phase
    assert scene.won is True
    scene.draw(screen)


# 功能：场景推进：没配成时走 观察 -> 施法 -> 放回 -> 回到可点击。
def check_scene_turn_cycle():
    pygame.init()
    screen = pygame.display.set_mode((1000, 700))
    scene = StandardScene(4, obs_time=0.1, difficulty=0, seed=2)
    pick = 1
    for _ in range(6):
        if scene.phase != "idle":
            break
        scene._select_card(pick)
        for _ in range(400):
            scene.update(1 / 60)
            if scene.phase == "waiting_j":
                break
        scene._select_card(pick + 1)
        for _ in range(600):
            scene.update(1 / 60)
            if scene.phase in ("idle", "over"):
                break
        scene.draw(screen)
        pick += 2
        if pick > 2 * 4:
            pick = 1
    assert scene.game.step_count >= 1


# 功能：设置页：行数、调整、开始按钮。
def check_setup_scene():
    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    setup = SetupScene("classic", {"n": 4})
    ui = __import__("game.metrics", fromlist=["Ui"]).Ui(1440, 900)
    rows = setup._rows(ui)
    assert [row["key"] for row in rows] == [
        "pairing", "n", "time", "strict", "deck", "diff", "assist"]
    assert setup.config["assist"] is False
    setup._adjust("assist", 1)
    assert setup.config["assist"] is True
    assert setup._rows(ui)[-1]["value"] == "开"
    setup._adjust("assist", -1)
    assert setup.config["assist"] is False
    setup._adjust("n", 1)
    assert setup.config["n"] == N_CHOICES[3]
    setup._adjust("n", -1)
    assert setup.config["n"] == N_CHOICES[2]
    setup._adjust("time", -1)
    assert setup.config["obs_time"] == OBS_TIMES[3]
    setup._adjust("strict", 1)
    assert setup.config["strict"] is True
    setup._adjust("diff", 1)
    assert setup.config["difficulty"] == 0
    setup._adjust("pairing", 1)
    assert setup.config["pairing"] == "full"
    assert setup._factors()["total"] > 0
    setup.draw(screen)


# 功能：魔女模式：人类当魔女，AI 玩家选位；换牌合法、回合能推进。
def check_witch_controller():
    game = WitchGame(3, difficulty=2, seed=0, mode="single", reaction=1)
    assert game.phase == "think"
    assert game.remaining() == 6
    position = game.ai_pick()
    candidates = game.swap_candidates()
    assert position in candidates
    try:
        game.choose_swap(99)
    except ValueError:
        pass
    else:
        raise AssertionError("非法位置也能换")
    game.choose_swap(position)                 # 不换，直接翻开
    value = game.reveal()
    assert value == game.values[position]
    assert game.first == position
    second = game.ai_pick()
    assert second != position
    candidates = game.swap_candidates()
    assert position not in candidates          # 第一张被冻结
    game.choose_swap(second)                   # 不换
    game.reveal()
    verdict = game.settle()
    assert verdict in (0, 1)
    assert game.step_count == 1
    assert game.first is None
    assert game.remaining() <= 6
    assert game.judge.board.par == game.par


# 功能：魔女模式：换牌后 AI 看到的确实是换过的值。
def check_witch_swap_effect():
    game = WitchGame(4, difficulty=0, seed=3, mode="single", reaction=1)
    position = game.ai_pick()
    target = [p for p in game.swap_candidates() if p != position][0]
    before = (game.values[position], game.values[target])
    game.choose_swap(target)
    assert (game.values[position], game.values[target]) == before[::-1]
    value = game.reveal()
    assert value == before[1]


# 功能：魔女模式：完全配对一直打到结束，牌会被收走。
def check_witch_full_mode():
    game = WitchGame(2, difficulty=2, seed=4, mode="full", reaction=1)
    assert not hasattr(game, "max_steps")
    turns = 0
    while not game.over and turns < 200:
        game.ai_pick()
        game.reveal()
        game.ai_pick()
        game.reveal()
        game.settle()
        turns += 1
        if not game.over:
            game.begin_turn()
    assert game.over, turns
    assert game.remaining() == 0


# 功能：魔女模式场景：AI 选位 -> 反应计时 -> 翻开 -> 推进到下一回合 -> 结束。
def check_witch_scene():
    from modes.classic.pygame.scene_witch import WitchScene

    pygame.init()
    screen = pygame.display.set_mode((1200, 800))
    scene = WitchScene(3, reaction=1, difficulty=2, seed=1)
    scene.draw(screen)
    clicked = 0
    for _ in range(3000):
        scene.update(1 / 60)
        if scene.phase == "witch" and scene.pending in scene.rects:
            scene.handle_event(pygame.event.Event(
                pygame.MOUSEBUTTONDOWN, button=1,
                pos=scene.rects[scene.pending].center))
            clicked += 1
        if scene.phase == "think" and scene.game.step_count == 1:
            break
    assert clicked >= 1
    assert scene.game.step_count == 1, scene.game.step_count
    assert scene.phase == "think", scene.phase

    for _ in range(20000):
        scene.update(1 / 60)
        if scene.phase == "witch" and scene.pending in scene.rects:
            scene.handle_event(pygame.event.Event(
                pygame.MOUSEBUTTONDOWN, button=1,
                pos=scene.rects[scene.pending].center))
        if scene.phase == "over":
            break
    assert scene.phase == "over", scene.phase
    scene.draw(screen)


# 功能：整个应用流程：开始页 -> 两个模式 -> 主游戏 -> 返回。
def check_app_flow():
    from game.app import App
    from modes.classic.pygame.scene_witch import WitchScene

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    app = App(screen=screen, settings={"reaction": 1})
    assert app.scene == "intro"

    def click(position):
        pygame.event.post(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=position))
        app._process_events()

    app._draw()
    app.intro.select_category("solo")
    click(app.intro._buttons(screen)["classic"].center)
    assert app.scene == "setup", app.scene
    assert app.setup_mode == "classic"

    app._draw()
    click(app.setup._start_rect(screen).center)
    assert app.scene == "standard", app.scene
    scene = app.standard
    assert scene.game.step_count == 0

    app._draw()
    positions = sorted(scene.rects)
    click(scene.rects[positions[0]].center)
    assert scene.phase == "flip1", scene.phase
    for _ in range(200):
        app._update(1 / 60)
        if scene.phase == "waiting_j":
            break
    app._draw()
    click(scene.rects[positions[1]].center)
    assert scene.phase == "flip2", scene.phase
    for _ in range(900):
        app._update(1 / 60)
        if scene.phase in ("idle", "over"):
            break
    app._draw()
    assert scene.game.step_count >= 1

    pygame.event.post(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_ESCAPE))
    app._process_events()
    assert app.exit_dialog.active is True
    pygame.event.post(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_RETURN))
    app._process_events()
    assert app.scene == "setup", app.scene
    assert app.setup_mode == "classic"

    app._draw()
    click(app.setup._back_rect(screen).center)
    assert app.scene == "intro", app.scene

    app._draw()
    app.intro.select_category("solo")
    click(app.intro._buttons(screen)["witch"].center)
    assert app.scene == "setup", app.scene
    assert app.setup_mode == "witch"
    app._draw()
    click(app.setup._start_rect(screen).center)
    assert app.scene == "witch", app.scene
    assert isinstance(app.witch, WitchScene)
    for _ in range(200):
        app._update(1 / 60)
        if app.witch.phase in ("witch", "flip"):
            break
    app._draw()
    assert app.witch.phase in ("witch", "flip"), app.witch.phase

    pygame.event.post(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_ESCAPE))
    app._process_events()
    assert app.exit_dialog.active is True
    pygame.event.post(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_RETURN))
    app._process_events()
    assert app.scene == "setup", app.scene
    assert app.setup_mode == "witch"


# 功能：设置页：经典 / 魔女两套行与调整。
def check_setup_modes():
    classic = SetupScene("classic", {"n": 4})
    witch = SetupScene("witch", {"n": 4, "reaction": 3})
    ui = __import__("game.metrics", fromlist=["Ui"]).Ui(1440, 900)
    assert [row["key"] for row in classic._rows(ui)] == [
        "pairing", "n", "time", "strict", "deck", "diff", "assist"]
    assert [row["key"] for row in witch._rows(ui)] == [
        "pairing", "n", "reaction", "diff", "assist"]
    witch._adjust("pairing", 1)
    assert witch.config["pairing"] == "full"
    witch._adjust("reaction", 1)
    assert witch.config["reaction"] == 5
    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    witch.draw(screen)
    classic.draw(screen)


# 功能：经典完全配对：配成一对后收走，清空整桌才结束。
def check_full_clear_scene():
    pygame.init()
    screen = pygame.display.set_mode((1200, 800))
    scene = StandardScene(2, obs_time=0.1, difficulty=0, seed=4,
                          mode="full")
    assert scene.mode == "full"
    pair = _matching_pair(scene.game)
    scene._select_card(pair[0])
    for _ in range(200):
        scene.update(1 / 60)
        if scene.phase == "waiting_j":
            break
    scene._select_card(pair[1])
    for _ in range(900):
        scene.update(1 / 60)
        if scene.phase in ("idle", "over"):
            break
    assert scene.game.cleared_pairs() == 1, scene.game.cleared_pairs()
    assert pair[0] in scene.removed
    scene.draw(screen)
    if scene.phase != "over":
        # 再把剩下的一对配掉
        pair = _matching_pair(scene.game)
        scene._select_card(pair[0])
        for _ in range(200):
            scene.update(1 / 60)
            if scene.phase == "waiting_j":
                break
        scene._select_card(pair[1])
        for _ in range(900):
            scene.update(1 / 60)
            if scene.phase == "over":
                break
    assert scene.phase == "over", scene.phase
    assert scene.game.cleared_pairs() == 2
    scene.draw(screen)


# 功能：教程占位页与统计页能画、能返回。
def check_extra_scenes():
    from modes.classic.pygame.scene_stats import StatsScene
    from game.scene_tutorial import TutorialScene
    from scoring import records

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    records.PATH = Path(__file__).with_name("_records_test.json")
    records.PATH.unlink(missing_ok=True)
    try:
        assert records.best("single") is None
        assert records.record("single", {"score": 100, "n": 4,
                                         "t": 2.0, "diff": 2,
                                         "diff_name": "普通", "steps": 9})
        assert records.best("single")["score"] == 100
        assert not records.record("single", {"score": 50, "n": 4,
                                             "t": 2.0, "diff": 2,
                                             "diff_name": "普通",
                                             "steps": 9})
        stats = StatsScene()
        assert stats.entries["single"]["score"] == 100
        stats.draw(screen)
        tutorial = TutorialScene()
        tutorial.draw(screen)
    finally:
        records.PATH.unlink(missing_ok=True)
        records.PATH = None


# 功能：界面调试：所有 LAYOUT 键都能出现在面板里，调整/恢复生效。
def check_editor():
    from game import metrics
    from game.debug_editor import LayoutEditor

    pages = metrics.editor_pages()
    keys = [key for _title, page_keys in pages for key in page_keys]
    assert set(keys) == set(metrics.LAYOUT), (
        set(metrics.LAYOUT) - set(keys))
    assert len(pages) >= 14
    assert len(keys) == len(set(keys)), "layout parameters must appear once"

    key = "game.grid_top"
    before = metrics.LAYOUT[key]
    metrics.adjust(key, metrics.param_step(key))
    assert metrics.LAYOUT[key] == before + metrics.param_step(key)
    metrics.reset_page("经典对局")
    assert metrics.LAYOUT[key] == before

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    editor = LayoutEditor()
    assert not editor.active
    editor.toggle()
    assert editor.active
    screen_rect = screen.get_rect()
    plus = None
    for index, row_key in enumerate(metrics.editor_pages()[0][1]):
        if row_key == "intro.btn_w":
            panel = editor._panel(screen_rect.w, screen_rect.h)
            _y, _minus, plus = editor._row_buttons(panel, index)
            break
    assert plus is not None
    value = metrics.LAYOUT["intro.btn_w"]
    editor.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=plus.center), screen)
    assert metrics.LAYOUT["intro.btn_w"] == value + metrics.param_step(
        "intro.btn_w")
    editor.draw(screen)
    editor.toggle()
    assert not editor.active
    metrics.reset_all()


# 功能：开始页的统计 / 教程入口、F2 调试面板、F3 调试信息。
def check_app_extras():
    from game.app import App

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    app = App(screen=screen)

    def click(position):
        pygame.event.post(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=position))
        app._process_events()

    def key(code):
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=code))
        app._process_events()

    app._draw()
    app.intro.select_category("archive")
    app._draw()
    click(app.intro._buttons(screen)["stats"].center)
    assert app.scene == "stats", app.scene
    app._draw()
    click(app.stats._back_rect(screen).center)
    assert app.scene == "intro", app.scene

    app._draw()
    app.intro.select_category("tutorial")
    app._draw()
    click(app.intro._buttons(screen)["pair"].center)
    assert app.scene == "tutorial", app.scene
    app._draw()
    click(app.tutorial._back_rect(screen).center)
    assert app.scene == "intro", app.scene

    # 开始页的“对局回放”
    app._draw()
    app.intro.select_category("archive")
    app._draw()
    click(app.intro._buttons(screen)["replays"].center)
    assert app.scene == "replays", app.scene
    app._draw()
    pygame.event.post(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_ESCAPE))
    app._process_events()
    assert app.scene == "intro", app.scene

    app._draw()
    app.intro.select_category("online")
    app._draw()
    click(app.intro._buttons(screen)["create"].center)
    assert app.scene == "lobby", app.scene
    assert app.lobby.mode == "create"
    app._draw()
    pygame.event.post(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_ESCAPE))
    app._process_events()
    assert app.scene == "intro", app.scene

    # 塔罗玩法 → 三牌阵没有设置页：直接开局（22 对 / 观察 3 秒）。
    app._draw()
    app.intro.select_category("solo")
    app._draw()
    click(app.intro._buttons(screen)["fool"].center)
    assert app.scene == "fool_journey", app.scene
    assert app.fool_journey is not None
    app._draw()
    key(pygame.K_ESCAPE)
    assert app.exit_dialog.active is True
    key(pygame.K_RETURN)
    assert app.scene == "intro", app.scene

    # 竞速 / 命运：先设置页，再对局；ESC 确认后回设置页。
    for item, scene_name, mode in (("race", "tarot_race", "tarot_race"),
                                   ("fate", "fate_battle", "fate_battle")):
        app._draw()
        app.intro.select_category("multi")
        app._draw()
        click(app.intro._buttons(screen)[item].center)
        assert app.scene == "mode_setup", app.scene
        assert app.mode_setup.mode == mode
        app._draw()
        click(app.mode_setup._start_rect(screen).center)
        assert app.scene == scene_name, app.scene
        app._draw()
        key(pygame.K_ESCAPE)
        assert app.exit_dialog.active is True
        key(pygame.K_RETURN)
        assert app.scene == "mode_setup", app.scene
        key(pygame.K_ESCAPE)
        assert app.scene == "intro", app.scene

    # 设置页：窗口大小 / 全屏 / 返回
    app._draw()
    app.intro.select_category("system")
    app._draw()
    click(app.intro._buttons(screen)["settings"].center)
    assert app.scene == "settings", app.scene
    app._draw()
    click(app.settings_scene._back_rect(screen).center)
    assert app.scene == "intro", app.scene

    # 对局中 ESC 要先确认；取消留在对局，确认才退出。
    app._show_setup("classic")
    app._start_game()
    assert app.scene == "standard"
    key(pygame.K_ESCAPE)
    assert app.exit_dialog.active is True
    assert app.scene == "standard"
    app._draw()
    key(pygame.K_ESCAPE)
    assert app.exit_dialog.active is False
    assert app.scene == "standard"
    key(pygame.K_ESCAPE)
    assert app.exit_dialog.active is True
    click(app.exit_dialog._buttons(screen)["confirm"].center)
    assert app.exit_dialog.active is False
    assert app.scene == "setup"
    app._show_intro()

    key(pygame.K_F3)
    assert app.debug is True
    app._draw()
    app.intro.select_category("debug_options")
    app._draw()
    assert app.intro._buttons(screen).keys() == {
        "layout", "debug_window", "battle"}
    click(app.intro._buttons(screen)["layout"].center)
    assert app.editor.active is True
    app._draw()
    key(pygame.K_F2)
    assert app.editor.active is False
    click(app.intro._buttons(screen)["battle"].center)
    assert app.scene == "debug_options"
    assert app.debug_options.page == "battle"
    app._draw()
    click(app.debug_options._rects["tarot_race"].center)
    assert app.scene == "mode_setup"
    assert app.mode_setup.mode == "tarot_race"
    app._show_intro()

    key(pygame.K_F2)
    assert app.editor.active
    app._draw()
    panel = app.editor._panel(*screen.get_size())
    for rect, label, scene in app.editor._scene_rects(panel):
        if label == "魔女":
            click(rect.center)
            break
    assert app.scene == "witch", app.scene
    key(pygame.K_F2)
    assert not app.editor.active


# 功能：调试密码：输错报错、输对才开；已开时再点直接关。
def check_password():
    from game.password import verify_password
    from game.scene_intro import IntroScene

    assert verify_password("") is False
    assert verify_password("not-the-password") is False

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    intro = IntroScene()
    intro.password.verify = lambda text: text == "open-sesame"
    intro.select_category("system")

    def click(debug):
        return intro.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1,
            pos=intro._debug_rect(screen).center), debug)

    def type_text(text):
        for char in text:
            intro.handle_event(pygame.event.Event(
                pygame.KEYDOWN, key=pygame.K_a, unicode=char), screen)

    def press_enter():
        return intro.handle_event(pygame.event.Event(
            pygame.KEYDOWN, key=pygame.K_RETURN), screen)

    assert click(False) is None
    assert intro.password.active
    type_text("wrong")
    assert press_enter() is None          # 密码框吃掉这次事件，不往外传
    assert intro.password.error == "密码错误"
    assert intro.password.text == ""

    type_text("open-sesame")
    assert press_enter() == "debug"
    assert not intro.password.active

    assert click(True) == "debug"


# 功能：调试模式下的场景跳转键（F1/F4..F12 + O 结束本局）。
def check_debug_jumps():
    from game.app import App

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    app = App(screen=screen)
    assert app.scene == "intro"
    app.debug = True

    def jump(key):
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key))
        app._process_events()

    for key, expected in ((pygame.K_F7, "standard"),
                          (pygame.K_F8, "witch"),
                          (pygame.K_F9, "stats"),
                          (pygame.K_F10, "tutorial"),
                          (pygame.K_F11, "lobby"),
                          (pygame.K_F12, "room"),
                          (pygame.K_F1, "intro"),
                          (pygame.K_F4, "setup")):
        jump(key)
        assert app.scene == expected, (key, app.scene, expected)
    # 三个设置页各一个键
    for key, mode in ((pygame.K_F4, "classic"),
                      (pygame.K_F5, "witch"),
                      (pygame.K_F6, "net")):
        jump(key)
        assert app.scene == "setup", (key, app.scene)
        assert app.setup_mode == mode, (key, app.setup_mode)
    # 联机页用 Ctrl+1 / Ctrl+2
    for key, expected in ((pygame.K_1, "rps"), (pygame.K_2, "result")):
        pygame.event.post(pygame.event.Event(
            pygame.KEYDOWN, key=key, mod=pygame.KMOD_CTRL))
        app._process_events()
        assert app.scene == expected, (key, app.scene, expected)
    jump(pygame.K_1)
    assert app.scene in ("rps", "result")

    # 塔罗玩法：Ctrl+3 直接进三牌阵（没有设置页），Ctrl+4/5 进竞速 / 命运设置页
    pygame.event.post(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_3, mod=pygame.KMOD_CTRL))
    app._process_events()
    assert app.scene == "fool_journey", app.scene
    for key, mode in ((pygame.K_4, "tarot_race"),
                      (pygame.K_5, "fate_battle")):
        pygame.event.post(pygame.event.Event(
            pygame.KEYDOWN, key=key, mod=pygame.KMOD_CTRL))
        app._process_events()
        assert app.scene == "mode_setup", (key, app.scene)
        assert app.mode_setup.mode == mode, (key, app.mode_setup.mode)

    # 没开调试模式时这些键不生效
    jump(pygame.K_F1)
    assert app.scene == "intro"
    app.debug = False
    jump(pygame.K_F7)
    assert app.scene == "intro"

    # 调试模式下 O 直接结束本局，看结算面板
    app.debug = True
    jump(pygame.K_F7)
    assert app.scene == "standard"
    jump(pygame.K_o)
    assert app.standard.phase == "over"
    assert app.standard.game.over is True
    app._draw()

    # 回环假会话：房间 / 划拳 / 结果都能画
    jump(pygame.K_F12)
    app._draw()
    assert app.scene == "room"
    pygame.event.post(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_1, mod=pygame.KMOD_CTRL))
    app._process_events()
    app._draw()
    pygame.event.post(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_2, mod=pygame.KMOD_CTRL))
    app._process_events()
    app._draw()
    assert app.scene == "result"


# 功能：测试入口。
# 功能：牌面 / 牌背分目录：两套牌面都有正面和空白面，牌背只有简化牌背。
def check_deck_assets():
    pygame.init()
    size = (230, 405)
    assert len(assets.DECK_LABELS) == 2
    assert assets.BACK_LABELS == ("简化牌背",)
    for deck in (assets.DECK_SIMPLE, assets.DECK_TAROT):
        for value in range(1, 23):
            front = assets.get_front_surface(deck, value, size)
            assert front is not None, (deck, value)
            assert front.get_size() == size
        blank = assets.get_blank_surface(deck, 1, size)
        assert blank is not None and blank.get_size() == size
    for back_kind, back_name in ((assets.BACK_SIMPLE, "simple.png"),):
        back = assets.get_back_surface(back_kind, size)
        assert back is not None and back.get_size() == size
        back_file = Path(asset_path("cards", "backs", back_name))
        assert back_file.exists()
    # 牌面目录不再混放牌背
    for folder in ("simple", "tarot"):
        assert not Path(asset_path("cards", "faces", folder,
                                   "back.png")).exists()
    # 牌背和牌面类型相互独立：同一牌背可配任意牌面
    for deck in (assets.DECK_SIMPLE, assets.DECK_TAROT, assets.DECK_TAROT,
                 assets.DECK_TAROT, assets.DECK_TAROT):
        assert assets.get_front_surface(deck, 1, size) is not None
        assert assets.get_back_surface(assets.BACK_SIMPLE, size) is not None


# 功能：主菜单：分类滚轮、左右栏切换、Enter 和占位条目。
def check_intro_menu():
    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    intro = IntroScene()
    intro.draw(screen)
    categories = intro._categories()
    assert [category["key"] for category in categories] == [
        "tutorial", "solo", "multi", "online",
        "collection", "archive", "system"]
    assert [category["name"] for category in categories] == [
        "新手教程", "单人玩法", "多人玩法", "联机大厅",
        "收藏与装扮", "回放与统计", "系统"]
    assert [item["key"] for item in categories[0]["items"]] == [
        "pair", "fool", "race", "fate"]
    assert [item["name"] for item in categories[0]["items"]] == [
        "塔罗配对", "愚者之旅", "塔罗竞速", "命运对决"]
    assert [item["name"] for item in categories[1]["items"]] == [
        "塔罗配对-标准", "塔罗配对-魔女", "愚者之旅"]
    assert [item["name"] for item in categories[2]["items"]] == [
        "塔罗配对-双人", "塔罗竞速", "命运对决"]
    assert [item["name"] for item in categories[3]["items"]] == [
        "创建房间", "加入房间"]
    assert categories[6]["items"][0]["action"] == "settings"

    def key(code):
        return intro.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=code), False)

    # 左栏上下滚轮；右栏上下选子项；左右切换。
    assert intro.col == 0
    key(pygame.K_DOWN)
    assert intro.category == 1
    key(pygame.K_UP)
    assert intro.category == 0
    intro.select_category("solo")
    key(pygame.K_RIGHT)
    assert intro.col == 1 and intro.sub == 0
    assert key(pygame.K_RETURN) == "classic"
    key(pygame.K_LEFT)
    assert intro.col == 0
    key(pygame.K_RIGHT)
    key(pygame.K_DOWN)
    assert intro.sub == 1
    assert key(pygame.K_RETURN) == "witch"
    key(pygame.K_LEFT)
    assert intro.col == 0

    # 左侧循环：第一个再往上会滚到最后一个。
    intro.select_category("tutorial")
    intro.update(1.0)
    key(pygame.K_UP)
    assert intro.category == len(categories) - 1
    intro.update(1.0)

    # 占位条目不会返回动作，只显示提示。
    intro.select_category("collection")
    intro.update(1.0)
    key(pygame.K_RIGHT)
    assert key(pygame.K_RETURN) is None
    assert "牌背" in intro.notice

    # 调试菜单直接显示三个选项，人机对战打开模式选择页。
    intro.draw(screen, debug=True)
    categories = intro._categories()
    assert categories[-1]["key"] == "debug_options"
    assert categories[-1]["name"] == "调试选项"
    intro.select_category("debug_options")
    assert set(intro._buttons(screen)) == {"layout", "debug_window", "battle"}
    from game.scene_debug_options import DebugOptionsScene
    debug_options = DebugOptionsScene(page="battle", return_to_intro=True)
    assert [key for key, _ in debug_options._items()] == [
        "tarot_duel", "tarot_race", "fate_battle", "back"]
    assert debug_options._activate("tarot_duel") == (
        "battle_mode", "tarot_duel")
    assert debug_options._activate("back") == "back"


# 功能：塔罗玩法设置页（竞速 / 命运）：可调项、档位过滤、开始 / 返回、接到 App。
def check_mode_setup():
    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    from game import metrics

    ui = metrics.for_screen(screen)
    scene = ModeSetupScene("tarot_race")
    assert scene.config == {"n": 12, "obs_time": 2.0, "players": 2,
                            "player_bot": 2,
                            "assist": False}
    assert n_choices("tarot_race")[0] == 8
    assert [row["key"] for row in scene._rows(ui)] == [
        "n", "time", "player_bot", "assist"]
    assert scene._rows(ui)[2]["value"] == "困难"
    scene._adjust("player_bot", 1)
    assert scene.config["player_bot"] == 3
    scene._adjust("player_bot", -1)
    assert scene.config["player_bot"] == 2
    assert "witch_bot" not in scene.config
    scene._adjust("assist", 1)
    assert scene.config["assist"] is True
    scene._adjust("assist", -1)
    scene.draw(screen)

    for _ in range(20):
        scene._adjust("n", 1)
    assert scene.config["n"] == n_choices("tarot_race")[-1]
    for _ in range(20):
        scene._adjust("n", -1)
    assert scene.config["n"] == n_choices("tarot_race")[0]
    for _ in range(20):
        scene._adjust("time", 1)
    assert scene.config["obs_time"] == max(OBS_TIMES)
    scene.draw(screen)

    start = scene._start_rect(screen)
    assert scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=start.center)) == "start"
    back = scene._back_rect(screen)
    assert scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=back.center)) == "back"
    assert scene.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_ESCAPE)) == "back"

    # 命运：玩家数量（2-4）+ 人机难度 + 辅助记忆开关。
    fate = ModeSetupScene(
        "fate_battle", {"n": 15, "obs_time": 3.0, "players": 3})
    assert fate.config == {"n": 15, "obs_time": 3.0, "players": 3,
                           "bot": 2, "bots": [2, 2, 2], "assist": False}
    legacy_race = ModeSetupScene("tarot_race", {"bot": 1})
    assert legacy_race.config["player_bot"] == 1
    assert "witch_bot" not in legacy_race.config
    rows = fate._rows(ui)
    assert [row["key"] for row in rows] == [
        "n", "time", "players", "bot0", "bot1", "assist"]
    assert rows[3]["value"] == "困难"
    assert rows[4]["value"] == "困难"
    assert rows[5]["value"] == "关"
    fate._adjust("bot0", 1)
    assert fate.config["bots"] == [3, 2, 2]
    assert fate._rows(ui)[3]["value"] == "地狱"
    fate._adjust("bot0", -1)
    assert fate.config["bots"] == [2, 2, 2]
    fate._adjust("players", 1)
    assert fate.config["players"] == 4
    assert [row["key"] for row in fate._rows(ui)] == [
        "n", "time", "players", "bot0", "bot1", "bot2", "assist"]
    fate._adjust("players", 1)
    assert fate.config["players"] == 4
    fate._adjust("assist", 1)
    assert fate.config["assist"] is True
    assert fate._rows(ui)[6]["value"] == "开"
    fate._adjust("assist", -1)
    assert fate.config["assist"] is False
    fate.draw(screen)

    # 三牌阵没有设置页：App 里也不该再有它的配置。
    from game.scene_mode_setup import DEFAULT_SETTINGS
    assert "three_spread" not in DEFAULT_SETTINGS
    try:
        ModeSetupScene("three_spread")
    except ValueError:
        pass
    else:
        raise AssertionError("三牌阵不该还有设置页")

    # App：设置页 -> 对局，配置记回 mode_settings。
    from game.app import App
    app = App(screen=screen)
    app._show_mode_setup("fate_battle")
    app.mode_setup.config.update({"n": 12, "players": 3, "assist": True})
    app._draw()
    app._start_mode()
    assert app.scene == "fate_battle", app.scene
    assert len(app.fate_battle.game.players) == 3
    assert app.fate_battle.assist is True
    assert app.mode_settings["fate_battle"]["players"] == 3
    assert app.mode_settings["fate_battle"]["n"] == 12
    assert app.mode_settings["fate_battle"]["assist"] is True
    app._draw()

    # 调试设置页可以启动多座位 AI 自对弈并观察牌桌动作。
    app.debug = True
    app._show_mode_setup("fate_battle")
    app.mode_setup.config.update({
        "n": 8, "players": 3, "bot": 1,
        "bots": [0, 3, 2], "assist": False,
    })
    assert [row["label"] for row in app.mode_setup._rows(ui)
            if row["key"].startswith("bot") or row["key"] == "bot"] == [
                "Agent 1 难度", "Agent 2 难度", "Agent 3 难度"]
    app._draw()
    watch = app.mode_setup._watch_rect(screen)
    pygame.event.post(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=watch.center))
    app._process_events()
    battle = app.fate_battle
    assert app.scene == "fate_battle"
    assert battle.agent_match is True
    assert [player.human for player in battle.game.players] == [
        True, False, False]
    assert battle.game.agent_controlled_human is True
    assert battle.game.bot_tiers == [1, 0, 3]
    assert battle.game.players[0].port.agent.__class__.__name__ == "FateBot"
    for _ in range(400):
        battle.update(0.1)
        if battle.game.step_count:
            break
    assert battle.game.step_count > 0
    battle.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_SPACE))
    frozen_steps = battle.game.step_count
    battle.update(1.0)
    assert battle.game.step_count == frozen_steps
    battle.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_2))
    assert battle.playback_speed == 2
    battle.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_SPACE))
    assert battle.agent_paused is False
    app._draw()

    # Agent观战保留玩家座位，由 Agent 自动提交玩家动作。
    app._show_mode_setup("tarot_race")
    assert app.mode_setup._agent_watch_available
    app.mode_setup.config.update({"n": 8, "obs_time": 0.5,
                                  "player_bot": 1})
    app._start_agent_battle()
    race_agents = app.tarot_race
    assert race_agents.agent_match is True
    assert race_agents.game.human_seats == [True, False]
    assert race_agents.game.agent_controlled_human is True
    assert race_agents.game.current_is_human()
    for _ in range(200):
        race_agents.update(0.1)
        if race_agents.game.step_count:
            break
    assert race_agents.game.step_count > 0

    # 配对赛保留 ManualPlayer 端口；Agent 只生成输入牌位。
    app._show_mode_setup("tarot_duel")
    assert app.mode_setup._agent_watch_available
    app.mode_setup.config.update({"n": 4, "obs_time": 0.5,
                                  "reaction": 1.0})
    app._start_agent_battle()
    assert app.tarot_duel["agent_match"] is True
    assert app.standard.timed is True
    duel_game = app.standard.game
    assert duel_game.player.agent.__class__.__name__ == "ManualPlayer"
    assert duel_game.input_agent is not None
    for _ in range(150):
        app.standard.update(0.1)
        app._advance_local_tarot_duel(app.standard)
        if app.tarot_duel["round"] == 2:
            break
    assert duel_game.step_count > 0 or app.tarot_duel["round"] == 2

    # 竞速只调整 Player，过期 Witch 设置不能覆盖固定 D1。
    app.mode_settings["tarot_race"].update({"witch_bot": 4, "bot": 3})
    app._show_mode_setup("tarot_race")
    assert "witch_bot" not in app.mode_setup.config
    app.mode_setup.config.update({
        "n": 8, "obs_time": 0.5, "player_bot": 1})
    app._start_mode()
    race = app.tarot_race
    assert app.scene == "tarot_race"
    assert race.n == 8 and race.obs_time == 0.5
    assert race.game.turn == 0 and race.game.current_is_human()
    assert race.game.human_seats == [True, False]
    assert race.bot_tier == 1 and race.witch_tier == 1
    assert race.game.bot_tiers == [1, 1]
    assert race.game.difficulty == 1
    assert app.mode_settings["tarot_race"]["n"] == 8
    assert app.mode_settings["tarot_race"]["obs_time"] == 0.5
    assert "witch_bot" not in app.mode_settings["tarot_race"]
    race.restart()
    assert race.game.difficulty == 1
    assert race.game.bot_tiers == [1, 1]
    assert race.game.turn == 0 and race.game.current_is_human()


# 功能：三牌阵：设置项、三个牌位、逆位倒放、结果页占位。
def check_three_spread():
    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    scene = ThreeSpreadScene(n=12, obs_time=1.0, seed=3)
    assert scene.n == 12
    assert scene.obs_time == 1.0
    assert scene.game.mode == "full"
    assert scene.deck == assets.DECK_TAROT
    assert scene.difficulty == 1
    assert scene.slots == [None, None, None]
    scene.slots = [{"value": 1, "upright": True}, None, None]
    assert scene.game.slots is scene.slots
    scene.slots = [None, None, None]
    scene.placements = [0]
    assert scene.game.placements is scene.placements
    scene.placements = []
    scene.turn_count = 4
    assert scene.game.step_count == 4
    scene.turn_count = 0
    scene.draw(screen)
    scene.update(1 / 60)
    scene.draw(screen)

    # 实际走三次配对 + 放牌，确认第三次后进入等待，再延迟 3 秒结束。
    for turn in range(3):
        values = scene.game.card_values()
        seen = {}
        pair = None
        for position in range(1, len(values)):
            value = values[position]
            if value < 0:
                continue
            if value in seen:
                pair = (seen[value], position)
                break
            seen[value] = position
        assert pair is not None
        scene._select_card(pair[0])
        for _ in range(200):
            scene.update(1 / 60)
            if scene.phase == "waiting_j":
                break
        scene._select_card(pair[1])
        for _ in range(200):
            scene.update(1 / 60)
            if scene.phase in ("placing", "observing", "over"):
                break
        assert scene.phase == "placing", scene.phase
        value = scene.matched_value
        empty = [index for index, slot in enumerate(scene.slots)
                 if slot is None]
        # 第一对故意放进区间外的牌位：验证“逆位倒着放”。
        if turn == 0:
            bad = [index for index in empty
                   if not SLOTS[index][1] <= value <= SLOTS[index][2]]
            index = bad[0] if bad else empty[0]
        else:
            good = [index for index in empty
                    if SLOTS[index][1] <= value <= SLOTS[index][2]]
            index = good[0] if good else empty[0]
        rect = scene._placement_rects(*screen.get_size())[index]
        scene.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
        assert scene.slots[index] is not None
        assert scene.slots[index]["upright"] == (
            SLOTS[index][1] <= value <= SLOTS[index][2])
        if turn == 0:
            assert scene.slots[index]["upright"] is False
        scene.draw(screen)
    assert scene.phase == "finish_wait"
    assert len(scene.placements) == 3
    assert any(not slot["upright"] for slot in scene.slots)
    scene.update(2.9)
    assert scene.phase == "finish_wait"
    scene.update(0.2)
    assert scene.phase == "over"
    scene.draw(screen)
    buttons = scene._result_buttons(*screen.get_size())
    assert buttons["restart"].width > 0 and buttons["menu"].width > 0
    scene.restart()
    assert scene.slots == [None, None, None]
    assert scene.phase == "idle"
    assert scene.n == 12 and scene.obs_time == 1.0


# 功能：塔罗竞速：n>=8、命运牌、双方分数、轮流、随机对手和结算。
def check_tarot_race():
    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    for legacy_difficulty in (0, 2, 4, 99, "obsolete"):
        fixed = TarotRaceGame(n=8, seed=1, difficulty=legacy_difficulty)
        assert fixed.difficulty == 1
        assert fixed.witch.agent.swap_probability == 0.5
    for legacy_tier in (0, 4, 99, "obsolete"):
        fixed = TarotRaceScene(n=8, seed=1, witch_tier=legacy_tier)
        assert fixed.witch_tier == fixed.difficulty == fixed.game.difficulty == 1
        assert fixed.game.witch.agent.swap_probability == 0.5
        assert fixed.game.recorder.data["difficulty"] == 1
        fixed.witch_tier = 4  # A stale scene value cannot leak into a restart.
        fixed.difficulty = 4
        fixed.restart()
        assert fixed.witch_tier == fixed.difficulty == fixed.game.difficulty == 1
        assert fixed.game.witch.agent.swap_probability == 0.5
        assert fixed.game.recorder.data["difficulty"] == 1
    game = TarotRaceGame(n=8, seed=1)
    assert game.n == 8
    assert 1 <= game.fate_value <= 8
    assert game.scores == [0, 0]
    assert game.difficulty == 1
    for _ in range(30):
        if game.over:
            break
        if game.current_is_human():
            values = game.card_values()
            seen = {}
            pair = None
            for position in range(1, len(values)):
                value = values[position]
                if value < 0:
                    continue
                if value in seen:
                    pair = (seen[value], position)
                    break
                seen[value] = position
            assert pair is not None
            game.pick(pair[0])
            game.pick(pair[1])
        else:
            assert game.auto_pick() is not None
            assert game.auto_pick() is not None
        # 第二次 submit 后评测机内部可能已经收牌，但牌面数组必须保留原值，
        # 否则场景会把刚翻开的牌同步成 -1 / 另一张脸。
        assert game.card_values()[game.first] == game.first_value
        assert game.card_values()[game.second] == game.second_value
        game.settle()
    assert game.over
    assert max(game.scores) >= 4
    assert len(game.claimed[0]) + len(game.claimed[1]) > 0
    result = game.result()
    assert result["winner"] in (0, 1)
    assert result["scores"] == game.scores
    try:
        TarotRaceGame(n=7)
    except ValueError:
        pass
    else:
        raise AssertionError("n < 8 应该报错")

    scene = TarotRaceScene(n=8, obs_time=1.5, seed=2)
    assert scene.phase == "fate"
    assert scene.obs_time == 1.5
    assert scene.game.fate_value in range(1, 9)
    scene.draw(screen)
    scene.update(3.1)
    assert scene.phase == "idle"
    scene.draw(screen)
    scene.phase = "over"
    scene.game.scores = [4, 2]
    scene.game.winner = 0
    scene.game.step_count = 9
    scene.draw(screen)
    buttons = scene._result_buttons(*screen.get_size())
    assert buttons["restart"].width > 0
    scene.restart()
    assert scene.phase == "fate"
    assert scene.game.scores == [0, 0]


# 功能：卡牌标注（所有模式）：右键 -> 选数字 -> Enter -> 幽灵数字；收牌清空。
def check_annotation():
    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    from game.annotate import number_range
    from game.app import App

    # 牌面数字范围：简化牌组 1..n，塔罗牌组 0..n-1
    assert number_range(6, assets.DECK_SIMPLE) == (1, 6)
    assert number_range(6, assets.DECK_TAROT) == (0, 5)
    assert number_range(6, assets.DECK_TAROT) == (0, 5)
    assert number_range(22, assets.DECK_TAROT) == (0, 21)

    scene = StandardScene(6, obs_time=1.0, seed=1)
    scene.draw(screen)
    assert scene.rects
    position = 3
    scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=3,
        pos=scene.rects[position].center))
    assert scene.annotator.active
    assert scene.annotator.position == position
    _ui, _panel, cells, ok, cancel = scene.annotator._metrics(screen)
    for value in (1, 4):
        scene.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=cells[value].center))
    assert scene.annotator.selected == {1, 4}
    scene.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_RETURN))
    assert scene.annotator.active is False
    assert scene.marks.get(position) == (1, 4)
    scene.draw(screen)

    # 面板上的“确定 / 取消”按钮
    scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=3, pos=scene.rects[6].center))
    scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=cells[5].center))
    scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=ok.center))
    assert scene.marks.get(6) == (5,)
    scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=3, pos=scene.rects[8].center))
    scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=cells[2].center))
    scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=cancel.center))
    assert scene.marks.get(8) == ()
    scene.draw(screen)

    # 收走牌时自动清掉标注；重开一局也清空
    scene.marks.set(2, (5,))
    scene.removed.add(2)
    scene.draw(screen)
    assert scene.marks.get(2) == ()
    scene.marks.set(4, (3,))
    scene.restart()
    assert scene.marks.get(4) == ()

    # 塔罗牌面的场景：数字从 0 开始
    tarot_scene = StandardScene(6, deck=assets.DECK_TAROT, obs_time=1.0,
                                seed=1)
    tarot_scene.draw(screen)
    tarot_scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=3,
        pos=tarot_scene.rects[1].center))
    assert tarot_scene.annotator.low == 0
    assert tarot_scene.annotator.high == 5
    _ui, _panel, tarot_cells, _ok, _cancel = \
        tarot_scene.annotator._metrics(screen)
    assert 0 in tarot_cells and 5 in tarot_cells
    tarot_scene.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_ESCAPE))

    # 三牌阵 / 竞速 / 命运也能右键标注
    for factory in (
            lambda: ThreeSpreadScene(n=8, seed=2),
            lambda: TarotRaceScene(n=8, seed=2),
            lambda: FateBattleScene(n=8, players=2, seed=2)):
        other = factory()
        other.draw(screen)
        assert other.rects
        other.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=3,
            pos=other.rects[1].center))
        assert other.annotator.active, type(other).__name__
        other.handle_event(pygame.event.Event(
            pygame.KEYDOWN, key=pygame.K_ESCAPE))
        assert other.annotator.active is False

    # 魔女模式（人类当魔女）也能标注
    from modes.classic.pygame.scene_witch import WitchScene
    witch = WitchScene(6, reaction=1, difficulty=2, seed=2)
    witch.draw(screen)
    assert witch.rects
    witch.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=3, pos=witch.rects[2].center))
    assert witch.annotator.active
    _ui, _panel, cells, ok, cancel = witch.annotator._metrics(screen)
    witch.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=cells[3].center))
    witch.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_RETURN))
    assert witch.marks.get(2) == (3,)
    witch.draw(screen)

    # App 把数字面板画在当前场景之上
    app = App(screen=screen)
    app._show_three_spread()
    app._draw()
    assert app._annotation_scene() is app.spread
    low, high = number_range(app.spread.n, app.spread.deck)
    app.spread.annotator.open(1, low, high)
    app._draw()
    # Esc 先关标注面板，不弹退出确认
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    app._process_events()
    assert app.spread.annotator.active is False
    assert app.exit_dialog.active is False
    app._show_fate_battle({"n": 8, "obs_time": 1.0, "players": 2,
                           "assist": True})
    app._draw()
    assert app._annotation_scene() is app.fate_battle
    assert app.fate_battle.assist is True


# 功能：所有模式的辅助记忆：设置项、自动标注、M 键开关。
def check_assist():
    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    from game.annotate import to_display
    from modes.classic.pygame.scene_witch import WitchScene

    # 经典单人：翻牌进记忆；没配上的两张记成 P；收走清掉
    scene = StandardScene(4, obs_time=0.1, seed=3, assist=True)
    scene.draw(screen)
    assert scene.assist is True
    scene._select_card(1)
    assert scene.memory.status(1) == "D"
    for _ in range(200):
        scene.update(1 / 60)
        if scene.phase == "waiting_j":
            break
    assert scene.phase == "waiting_j", scene.phase
    values = scene.game.card_values()
    first_value = scene.first_val
    other = next(position for position in range(2, 2 * scene.n + 1)
                 if scene.game.is_playable(position)
                 and values[position] != first_value)
    scene._select_card(other)
    for _ in range(200):
        scene.update(1 / 60)
        if scene.phase in ("observing", "over"):
            break
    assert scene.memory.status(1) == "P"
    assert scene.memory.status(other) == "P"
    # 魔女可能在中途换牌，所以用场景实际拿到的第二张牌值。
    assert scene.memory.possible(1) == tuple(sorted(
        (first_value, scene.second_val)))
    scene.draw(screen)
    assert scene.memory_marks.marks[1] == scene.memory.possible(1)
    # M 键开关辅助记忆
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_m))
    scene.draw(screen)
    assert scene.assist is False and scene.memory_marks.marks == {}

    # 竞速 / 三牌阵 / 魔女都接同一套
    for factory in (lambda: TarotRaceScene(n=8, seed=1, assist=True),
                    lambda: ThreeSpreadScene(n=8, obs_time=1.0, seed=1,
                                             assist=True),
                    lambda: WitchScene(4, reaction=1, difficulty=1, seed=1,
                                       assist=True)):
        other_scene = factory()
        other_scene.draw(screen)
        assert other_scene.assist is True, type(other_scene).__name__
        other_scene.handle_event(pygame.event.Event(
            pygame.KEYDOWN, key=pygame.K_m))
        assert other_scene.assist is False

    # 魔女的辅助记忆仍按 AI 玩家侧信息：未翻开的牌不泄露牌值。
    witch = WitchScene(4, reaction=1, difficulty=1, seed=1,
                       deck=assets.DECK_TAROT, assist=True)
    witch.draw(screen)
    assert witch.memory_marks.marks == {}
    witch._ai_pick()
    observed_position = witch.pending
    witch._reveal()
    witch.draw(screen)
    assert set(witch.memory_marks.marks) == {observed_position}
    assert witch.memory_marks.marks[observed_position] == (
        to_display(witch.shown[1], witch.deck),)

    # App：设置页的辅助记忆传进对局
    from game.app import App
    app = App(screen=screen)
    app._show_setup("classic")
    app.setup.config["assist"] = True
    app._start_game()
    assert app.scene == "standard"
    assert app.standard.assist is True
    app._draw()


# 功能：辅助记忆的自动补全（只剩 1 / 2 张未知牌时按整套牌推出来）。
def check_memory_complete():
    from game.card_memory import CardMemory

    # 2 张未知：剩下的两张正好是同一对
    memory = CardMemory()
    for position, value in ((1, 1), (2, 1), (3, 2), (4, 2), (5, 3), (6, 3)):
        memory.observe(position, value)
    result = memory.complete([7, 8], 4)
    assert memory.status(7) == "D" and memory.value(7) == 4
    assert memory.status(8) == "D" and memory.value(8) == 4
    assert result[7] == frozenset([4]) and result[8] == frozenset([4])

    # 1 张未知：剩下的一张是对子的另一张
    memory = CardMemory()
    for position, value in ((1, 1), (2, 1), (3, 2), (4, 2), (5, 3), (6, 3),
                            (7, 4)):
        memory.observe(position, value)
    memory.complete([8], 4)
    assert memory.status(8) == "D" and memory.value(8) == 4

    # 已收走的值也算“不可用”
    memory = CardMemory()
    memory.observe(1, 1)
    memory.observe(2, 1)
    memory.prune({1, 2})
    for position, value in ((3, 2), (4, 2), (5, 3), (6, 3)):
        memory.observe(position, value)
    memory.complete([7, 8], 4)
    assert memory.value(7) == 4 and memory.value(8) == 4

    # 中间局面（未知牌 > 2）不补
    empty = CardMemory()
    assert empty.complete([1, 2, 3], 4) == {}


# 功能：命运人机：困难顺序找 case、第二张跟注、回合不够先换 1 回合。
def check_fate_bot():
    from game.card_memory import CardMemory
    from modes.fate_battle.agent.bot import CASE_ORDER, FateBot
    from modes.fate_battle.judge.game import FateBattleGame

    # XX：两张确定且同值，1 回合
    memory = CardMemory()
    memory.observe(1, 3)
    memory.observe(5, 3)
    bot = FateBot(memory, seed=1)
    cases = bot.find_cases({1, 2, 3, 5})
    assert cases[0][0] == "XX" and cases[0][1] == 1
    bot.plan_case = (cases[0][0], cases[0][2])
    assert bot.choose_first({1, 2, 3, 5}, 0) == 1
    assert bot.choose_second({1, 2, 5}, 1, 3) == 5

    # 翻未知牌
    empty = CardMemory()
    explorer = FateBot(empty, seed=2)
    assert explorer.find_cases({1, 2, 3}) == []
    assert explorer.choose_first({1, 2, 3}, 0) in (1, 2, 3)

    # XYXY：第二张去另一组赌同一个值
    groups = CardMemory()
    groups.pair(2, 7, 4, 9)
    groups.pair(3, 8, 4, 9)
    risky = FateBot(groups, seed=3)
    cases = risky.find_cases({2, 3, 7, 8})
    assert cases[0][0] == "XYXY" and cases[0][1] == 2
    risky.plan_case = (cases[0][0], cases[0][2])
    first = risky.choose_first({2, 3, 7, 8}, 0)
    assert first in (2, 7)
    assert risky.choose_second({2, 3, 7, 8}, first, 4) in (3, 8)

    # 困难顺序：XXY 排在 XYXZ 前面
    shared = CardMemory()
    shared.observe(5, 4)
    shared.pair(1, 6, 4, 7)
    shared.pair(2, 9, 4, 11)
    hunter = FateBot(shared, seed=4)
    cases = hunter.find_cases({1, 2, 5, 6, 9})
    assert [case for case, _needed, _data in cases] == ["XXY", "XYXZ"]
    assert cases[0][1] == 2 and cases[1][1] == 3
    assert CASE_ORDER == ("XX", "XYXY", "XXY", "XYXZ")
    # XYXZ 第二张去另一组赌 X（没有确定 X 可配时）
    pair_only = CardMemory()
    pair_only.pair(1, 6, 4, 7)
    pair_only.pair(2, 9, 4, 11)
    hunter2 = FateBot(pair_only, seed=4)
    cases = hunter2.find_cases({1, 2, 6, 9})
    assert cases[0][0] == "XYXZ"
    hunter2.plan_case = (cases[0][0], cases[0][2])
    first = hunter2.choose_first({1, 2, 6, 9}, 0)
    assert first in (1, 6)
    assert hunter2.choose_second({1, 2, 6, 9}, first, 4) in (2, 9)

    # 难度档：简单只 XX；普通 XX / XYXY / XXY；困难 / 地狱全开
    both = CardMemory()
    both.observe(5, 4)
    both.pair(1, 6, 4, 7)
    both.pair(2, 9, 4, 11)
    assert FateBot(both, seed=6, tier=0).find_cases({1, 2, 5, 6, 9}) == []
    assert [case for case, _n, _d in
            FateBot(both, seed=6, tier=1).find_cases({1, 2, 5, 6, 9})] == ["XXY"]
    assert [case for case, _n, _d in
            FateBot(both, seed=6, tier=2).find_cases({1, 2, 5, 6, 9})] == [
                "XXY", "XYXZ"]
    assert [case for case, _n, _d in
            FateBot(both, seed=6, tier=3).find_cases({1, 2, 5, 6, 9})] == [
                "XXY", "XYXZ"]
    xx = CardMemory()
    xx.observe(1, 3)
    xx.observe(5, 3)
    assert FateBot(xx, seed=6, tier=0).find_cases({1, 5})[0][0] == "XX"
    only_groups = CardMemory()
    only_groups.pair(2, 7, 4, 9)
    only_groups.pair(3, 8, 4, 9)
    assert [case for case, _n, _d in
            FateBot(only_groups, seed=6, tier=1).find_cases({2, 3, 7, 8})] == [
                "XYXY"]
    assert FateBot(only_groups, seed=6, tier=0).find_cases({2, 3, 7, 8}) == []

    # 逐个人机难度：设置页的 [0, 1, 3] 落到 1/2/3 号位
    tiered = FateBattleGame(n=8, players=4, bot_tiers=[0, 1, 3], human=False)
    assert [getattr(tiered.players[index].port.agent, "tier", None)
            for index in (1, 2, 3)] == [0, 1, 3]

    # 对局：1 回合、3 星辰、场上 XYXZ（最多 3 回合）→ 先换 1 回合
    game = FateBattleGame(n=12, players=3, seed=5)
    game.current = 1
    game.phase = "first"
    game.queue.clear()
    player = game.players[1]
    assert isinstance(player.port.agent, FateBot)
    player.memory.clear()
    player.memory.pair(1, 6, 4, 7)
    player.memory.pair(2, 9, 4, 11)
    player.dust = 3
    game._ai_turn_head()
    assert player.port.agent.plan_case[0] == "XYXZ"
    assert player.dust == 2                     # 只换 1 回合
    assert game.queue[0] == 1
    # 用掉推出来的这次行动，再看局面：还差 3 回合就再换 1 次
    game.queue.popleft()
    game._ai_turn_head()
    assert player.dust == 1
    assert game.queue[0] == 1
    # 局面变好（X 已确定 → XX 只要 1 回合）就不再换
    player.memory.clear()
    player.memory.observe(1, 5)
    player.memory.observe(6, 5)
    game._ai_turn_head()
    assert player.port.agent.plan_case[0] == "XX"
    assert player.dust == 1

    # 还有 2 回合、场上 XXY（最多 2 回合）→ 直接打，不换
    game2 = FateBattleGame(n=12, players=3, seed=5)
    game2.current = 1
    game2.phase = "first"
    player2 = game2.players[1]
    game2.queue.clear()
    game2.queue.append(1)                       # 本轮还剩 2 次行动
    player2.memory.clear()
    player2.memory.observe(5, 4)
    player2.memory.pair(1, 6, 4, 7)
    player2.dust = 3
    game2._ai_turn_head()
    assert player2.port.agent.plan_case[0] == "XXY"
    assert player2.dust == 3
    assert list(game2.queue) == [1]

    # 付不起的 case 不做：1 回合、0 星辰、XYXZ（3 回合）
    game3 = FateBattleGame(n=12, players=3, seed=5)
    game3.current = 1
    game3.phase = "first"
    player3 = game3.players[1]
    game3.queue.clear()
    player3.memory.clear()
    player3.memory.pair(1, 6, 4, 7)
    player3.memory.pair(2, 9, 4, 11)
    player3.dust = 0
    game3._ai_turn_head()
    assert player3.port.agent.plan_case[0] == "EXPLORE"
    assert player3.port.agent.adventurous is False


# 功能：设置页：窗口大小 / 全屏 两行，键盘和鼠标都能调。
def check_settings():
    import pygame

    from game import metrics
    from game.app import App
    from game.scene_settings import SettingsScene, WINDOW_SIZES

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    calls = []
    scene = SettingsScene(
        (1440, 900), False,
        on_size=lambda w, h: calls.append(("size", w, h)),
        on_fullscreen=lambda value: calls.append(("fs", value)))
    scene.draw(screen)
    ui = metrics.for_screen(screen)
    cx = ui.W // 2
    rows = scene._rows(ui)
    hit = scene._arrow_hit(cx, rows[0], "plus", ui)
    scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=hit.center))
    assert scene.window_size == WINDOW_SIZES[3]
    assert calls[-1] == ("size",) + WINDOW_SIZES[3]
    hit = scene._arrow_hit(cx, rows[1], "plus", ui)
    scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=hit.center))
    assert scene.fullscreen is True
    assert calls[-1] == ("fs", True)
    assert scene.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_ESCAPE)) == "back"

    app = App(screen=screen)
    app._show_settings()
    assert app.scene == "settings"
    app._draw()
    settings = app.settings_scene
    pygame.event.post(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_UP))
    pygame.event.post(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_RIGHT))
    app._process_events()
    assert app.window_size == (1600, 1000)
    assert settings.window_size == (1600, 1000)
    pygame.event.post(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_ESCAPE))
    app._process_events()
    assert app.scene == "intro"


# 功能：1440×900 UI 画布 + 背景拉伸合成层的缩放/坐标换算。
def check_presentation():
    import pygame

    from game.app import App
    from game.presentation import (Presentation, activate, deactivate,
                                   display_surface)

    pygame.init()
    pygame.display.set_mode((1440, 900))
    window = pygame.Surface((1920, 1080))
    pres = Presentation(window)
    assert abs(pres.scale - 1.2) < 1e-9
    assert pres.content == (1728, 1080)
    assert pres.offset == (96, 0)
    assert pres.to_canvas(96, 0) == (0, 0)
    assert pres.to_canvas(1824, 1080) == (1440, 900)
    assert pres.to_canvas(960, 540) == (720, 450)
    pres.canvas.fill((255, 0, 0, 255))
    pres.present()
    assert window.get_at((0, 0))[:3] == (0, 0, 0)
    assert window.get_at((96, 0))[:3] == (255, 0, 0)

    window2 = pygame.Surface((1440, 900))
    pres2 = Presentation(window2)
    assert pres2.content == (1440, 900) and pres2.offset == (0, 0)
    pres2.canvas.fill((0, 255, 0, 255))
    pres2.present()
    assert window2.get_at((0, 0))[:3] == (0, 255, 0)

    activate(pres)
    try:
        assert display_surface() is pres.canvas
    finally:
        deactivate()
    assert display_surface() is pygame.display.get_surface()

    # 注入画面的 App 不接管窗口
    app = App(screen=window2)
    assert app.set_fullscreen(True) is False


# 功能：命运特殊卡牌正位效果 + 特殊三牌阵组合。
def check_fate_traits():
    from modes.fate_battle.judge.traits import apply_trait

    game = FateBattleGame(n=22, players=3, seed=21)
    assert _advance_to_human(game)
    player = game.players[0]

    # 愚者：星辰+1 / 星辰+2 / HP+1 / HP+2
    original_choice = game.rng.choice
    for choice, dust_delta, hp_delta in (
            ("mp1", 1, 0), ("mp2", 2, 0), ("hp1", 0, 1), ("hp2", 0, 2)):
        player.dust = 0
        player.hp = 5
        game.rng.choice = lambda options, c=choice: c
        desc = apply_trait(game, player, 1)
        assert desc and "愚者" in desc
        assert player.dust == dust_delta and player.hp == 5 + hp_delta
    game.rng.choice = original_choice

    # 女祭司：获得两张随机牌的值（记入记忆）
    player.memory.clear()
    desc = apply_trait(game, player, 3)
    assert desc and "女祭司" in desc
    marked = [position for position in range(1, game.size + 1)
              if player.memory.status(position) == "D"]
    assert 1 <= len(marked) <= 2, marked

    # 星星：星辰+1
    dust = player.dust
    assert "星星" in (apply_trait(game, player, 18) or "")
    assert player.dust == dust + 1

    # 月亮：随机 HP+1 或 星辰+1
    for choice, hp_delta, dust_delta in (("hp", 1, 0), ("mp", 0, 1)):
        player.hp = 5
        player.dust = 0
        game.rng.choice = lambda options, c=choice: c
        desc = apply_trait(game, player, 19)
        assert desc and "月亮" in desc
        assert player.hp == 5 + hp_delta and player.dust == dust_delta
    game.rng.choice = original_choice

    # 太阳：HP+1
    player.hp = 5
    assert "太阳" in (apply_trait(game, player, 20) or "")
    assert player.hp == 6

    # 死神：对其他人各 1 点（不吃伤害加成）
    for other in game.players[1:]:
        other.hp = 5
    player.damage_bonus = 5
    assert "死神" in (apply_trait(game, player, 14) or "")
    assert all(other.hp == 4 for other in game.players[1:])
    assert player.damage_bonus == 5
    player.damage_bonus = 0

    # 塔：随机一名其他玩家 2 点
    for other in game.players[1:]:
        other.hp = 5
    total_before = sum(other.hp for other in game.players[1:])
    assert "塔" in (apply_trait(game, player, 17) or "")
    total_after = sum(other.hp for other in game.players[1:])
    assert total_before - total_after == 2

    # 命运之轮：随机触发过去 / 现在 / 未来正位效果之一
    for choice, hp_delta, bonus_delta, free_delta in (
            ("past", 2, 0, 0), ("present", 0, 1, 0),
            ("future", 0, 0, 1)):
        player.hp = 5
        player.dust = 0
        player.damage_bonus = 0
        player.free_peeks = 0
        game.rng.choice = lambda options, c=choice: c
        desc = apply_trait(game, player, 11)
        assert desc and "命运之轮" in desc
        assert (player.hp == 5 + hp_delta
                and player.damage_bonus == bonus_delta
                and player.free_peeks == free_delta)
    game.rng.choice = original_choice

    # 审判：打“向自己造成伤害最多”的敌人 2 点；没有就无伤害
    player.slots = [None, None, None]
    player.damage_taken = {1: 3, 2: 1}
    game.players[1].hp = 10
    game.players[2].hp = 10
    desc = apply_trait(game, player, 21)
    assert desc and "审判" in desc and "2点伤害" in desc
    assert game.players[1].hp == 8 and game.players[2].hp == 10
    player.damage_taken = {}
    game.players[1].hp = 10
    assert "没有伤害过你的敌人" in (apply_trait(game, player, 21) or "")
    assert game.players[1].hp == 10

    # 世界：随机获得另一个特殊牌效果
    desc = apply_trait(game, player, 22)
    assert desc and desc.startswith("世界：随机获得")

    # 特殊三牌阵（内部值 1..22 = 阿卡纳 0..21）
    assert game._special_combo([1, 2, 3], 3) == ("愚者的旅程", 2)
    assert game._special_combo([20, 21, 22], 3) == ("终末三重", 3)
    assert game._special_combo([14, 17, 5], 2) == ("死神与塔", 2)
    assert game._special_combo([19, 20, 5], 2) == ("日月同辉", 2)
    assert game._special_combo([5, 6, 7], 3) == ("命运三连", 1)
    assert game._special_combo([11, 5, 9], 2) == ("命运之轮", 1)
    assert game._special_combo([5, 9, 16], 3) == (None, 0)

    # 裁判：1/2/3 三张正位 -> 2 + 3 + 2 = 7，只打别人
    player.slots = [{"value": 1, "upright": True},
                    {"value": 2, "upright": True},
                    {"value": 3, "upright": True}]
    player.damage_bonus = 0
    for other in game.players[1:]:
        other.hp = 15
    before = {other.index: other.hp for other in game.players[1:]}
    game._judgment(player)
    judgment = game.last_judgment
    assert judgment["combo"] == "愚者的旅程"
    assert judgment["combo_bonus"] == 2
    assert judgment["damage"] == 7
    for other in game.players[1:]:
        assert other.hp == before[other.index] - 7
    assert player.slots == [None, None, None]

    # 放牌时真的会执行特性并写进事件：愚者（内部值 1，阿卡纳 0）
    board = FateBattleGame(n=22, players=3, seed=31)
    assert _advance_to_human(board)
    actor = board.players[0]
    pair, value = _fate_pair(board, 1, 1)
    assert pair is not None and value == 1
    board.pick(pair[0])
    board.pick(pair[1])
    assert board.settle() == 1
    actor.hp = 10
    dust = actor.dust
    board.choose_slot(0)
    assert actor.hp >= 12                       # 过去 +2
    assert actor.dust - dust in (0, 1, 2)       # 愚者的星辰选项
    texts = [entry["text"] for entry in board.events]
    assert any("触发0号牌正位效果" in text and "愚者" in text
               for text in texts), texts


# 功能：命运对战：行动条、星辰技能、三牌位、命运裁判、淘汰、事件提示和画面。
def check_fate_battle():
    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    from collections import deque

    # ---------- 全人机打完一局 ----------
    game = FateBattleGame(n=12, players=3, seed=3, human=False)
    assert len(game.players) == 3
    assert sorted(game.shuffle_order) == [0, 1, 2]
    assert sorted(list(game.queue) + [game.current]) == [0, 1, 2]
    assert all(player.hp == 20 and player.dust == 0
               for player in game.players)
    guard = 0
    while not game.over and guard < 3000:
        guard += 1
        if game.phase in ("first", "second"):
            assert game.auto_pick() is not None
        elif game.phase == "settle":
            game.settle()
        elif game.phase == "placing":
            game.choose_slot(game.auto_slot())
        elif game.phase == "target":
            game.choose_target(game.auto_target())
        else:
            raise AssertionError(f"未知阶段 {game.phase}")
    assert game.over and game.winner is not None
    assert game.log

    # ---------- 配对：正位放置左 push 自己 / 下一次伤害加成 ----------
    from modes.fate_battle.judge.traits import CARD_TRAITS
    avoid_traits = set(CARD_TRAITS)

    game = FateBattleGame(n=22, players=3, seed=7)
    assert _advance_to_human(game)
    player = game.players[0]
    queue_before = list(game.queue)

    # 第一对：牌值 1-7，放进“过去”是正位 -> +2 HP
    pair, value = _fate_pair(game, 1, 7, avoid=avoid_traits)
    assert pair is not None
    past_value = value
    game.pick(pair[0])
    game.pick(pair[1])
    assert game.settle() == 1
    assert game.phase == "placing"
    assert list(game.queue) == queue_before   # 放置前不追加
    assert game.pending_placement["value"] == value
    player.hp = 10
    game.choose_slot(0)
    assert player.slots[0]["upright"] is True
    assert game.queue[0] == 0            # 正位放置 -> 左 push 自己一次
    assert list(game.queue) == [0] + queue_before
    assert player.hp == 12
    assert game.phase == "target"
    target = game.auto_target()
    before = game.players[target].hp
    game.choose_target(target)
    assert game.players[target].hp == before - 1
    assert game.current == 0 and game.phase == "first"

    # 第二对：牌值 8-15，放进“现在”是正位 -> 下一次伤害 +1
    pair, value = _fate_pair(game, 8, 15, avoid=avoid_traits)
    assert pair is not None
    game.pick(pair[0])
    game.pick(pair[1])
    assert game.settle() == 1
    game.choose_slot(1)
    assert player.slots[1]["upright"] is True
    assert player.damage_bonus == 1
    target = 1 if game.players[1].alive else 2
    before = game.players[target].hp
    game.choose_target(target)
    assert game.players[target].hp == before - 2
    assert player.damage_bonus == 0

    # 第三对：牌值 16-22，放进“未来”是正位 -> 获得一次免费窥视；
    # 三个牌位满 -> 命运裁判 2 + 3 张正位（加成已经在上一击用掉了）
    pair, value = _fate_pair(game, 16, 22, avoid=avoid_traits)
    assert pair is not None
    game.pick(pair[0])
    game.pick(pair[1])
    assert game.settle() == 1
    dust_before = player.dust
    free_before = player.free_peeks
    hp_before = {other.index: other.hp for other in game.players}
    game.choose_slot(2)
    assert player.free_peeks == free_before + 1
    assert player.dust == dust_before
    judgment = game.last_judgment
    assert judgment is not None
    assert judgment["upright"] == 3
    assert value in judgment["values"]
    assert judgment["bonus"] == 0        # 加成已经在上一击用掉了
    assert judgment["damage"] == 5
    # 命运裁判只扣别人，自己不吃自己的裁判（否则会出现无人获胜）。
    assert 0 not in judgment["targets"]
    assert player.hp == hp_before[0]
    for other in game.players[1:]:
        assert other.hp == hp_before[other.index] - 5, (
            other.name, hp_before[other.index], other.hp)
    assert all(slot is None for slot in player.slots)
    assert game.phase == "target"
    game.choose_target(1)

    # 所有操作都有文案：裁判 / 正位效果 / 伤害
    texts = [entry["text"] for entry in game.events]
    assert f"{player.name}触发命运裁判，对其他人造成5点伤害" in texts, texts
    assert f"{player.name}触发过去正位效果，HP+2" in texts, texts
    assert any("造成了" in text and "点伤害" in text for text in texts), texts
    assert f"{player.name}配对成功，把{past_value - 1}号牌放入过去（正位）" \
        in texts, texts

    # ---------- 行为 1：费用与回合头限制 ----------
    game = FateBattleGame(n=12, players=3, seed=11)
    assert _advance_to_human(game)
    player = game.players[0]
    player.dust = 20
    player.hp = 10
    queue_len = len(game.queue)
    assert game.skill_push()
    assert player.dust == 19 and len(game.queue) == queue_len + 1
    assert game.queue[0] == 0
    probe = next(position for position in range(1, 2 * game.n + 1)
                 if game.is_playable(position))
    assert game.skill_peek(probe) == game.card_values()[probe]
    assert player.dust == 18
    assert game.skill_heal()
    assert player.hp == 12 and player.dust == 15
    values = sorted(game.card_values()[1:])
    assert game.skill_shuffle()
    assert player.dust == 10
    assert sorted(game.card_values()[1:]) == values
    assert game.effect_log
    position = next(position for position in range(1, 2 * game.n + 1)
                    if game.is_playable(position))
    game.pick(position)
    assert game.phase == "second"
    assert all(not enabled for enabled in game.usable_skills().values())
    assert not game.skill_push()

    # 推自己：每轮次内每用 2 次费用 +1；轮次刷新回到 1
    push_game = FateBattleGame(n=12, players=3, seed=11)
    assert _advance_to_human(push_game)
    pusher = push_game.players[0]
    pusher.dust = 20
    assert push_game.skill_cost("push") == 1
    assert push_game.skill_push()
    assert push_game.skill_cost("push") == 1
    assert push_game.skill_push()
    assert push_game.skill_cost("push") == 2
    assert push_game.skill_push()
    assert pusher.dust == 20 - 1 - 1 - 2
    push_game.queue.clear()
    push_game._refill_queue()
    assert push_game.skill_cost("push") == 1

    # 人机选目标：在其他人里随机，不会只盯着玩家
    target_game = FateBattleGame(n=12, players=3, seed=4)
    target_game.current = 0
    target_game.phase = "target"
    picks = {target_game.auto_target() for _ in range(40)}
    assert picks == {1, 2}, picks

    # ---------- 玩家侧记忆：U / P / D ----------
    from modes.fate_battle.judge.memory import FateMemory
    memory = FateMemory()
    assert memory.status(1) == "U"
    memory.observe(1, 3)
    assert memory.status(1) == "D" and memory.value(1) == 3
    memory.pair(2, 5, 4, 9)
    assert memory.status(2) == memory.status(5) == "P"
    assert memory.possible(2) == (4, 9)
    # 窥视 P 组中的一张：整组推成 D（另一张就是另一个值）
    memory.peek(2, 9)
    assert memory.value(2) == 9 and memory.value(5) == 4
    # 窥视 D 不变；窥视 U 变 D
    memory.peek(2, 9)
    assert memory.value(2) == 9
    memory.peek(7, 6)
    assert memory.value(7) == 6
    # 收走任意一张，整组 P 清掉
    memory.pair(8, 9, 2, 7)
    memory.prune({8})
    assert memory.status(8) == "U" and memory.status(9) == "U"
    memory.clear()
    assert memory.status(1) == "U"

    # 对局里：没配上的两张记成 P；配成的一对记忆被清掉；洗牌全部忘掉
    mem_game = FateBattleGame(n=8, players=3, seed=17)
    assert _advance_to_human(mem_game)
    mem = mem_game.players[0].memory
    values = mem_game.card_values()
    first = second = None
    for pos in range(1, 2 * mem_game.n + 1):
        if not mem_game.is_playable(pos):
            continue
        for other in range(pos + 1, 2 * mem_game.n + 1):
            if (mem_game.is_playable(other)
                    and values[other] != values[pos]):
                first, second = pos, other
                break
        if first is not None:
            break
    assert first is not None
    pair_values = tuple(sorted((values[first], values[second])))
    mem_game.pick(first)
    mem_game.pick(second)
    assert mem_game.settle() == 0
    assert mem.status(first) == "P" and mem.status(second) == "P"
    assert mem.possible(first) == pair_values

    # 下一次 0 号位回合：窥视一张 U -> D
    assert _advance_to_human(mem_game)
    player0 = mem_game.players[0]
    player0.dust = 3
    probe = next(pos for pos in range(1, 2 * mem_game.n + 1)
                 if mem_game.is_playable(pos))
    seen = mem_game.skill_peek(probe)
    assert seen == mem_game.card_values()[probe]
    assert player0.memory.value(probe) == seen

    # 配对成功：两张被收走，记忆跟着清掉
    pair, _value = _fate_pair(mem_game)
    assert pair is not None
    mem_game.pick(pair[0])
    mem_game.pick(pair[1])
    assert mem_game.settle() == 1
    assert mem.status(pair[0]) == "U" and mem.status(pair[1]) == "U"
    slot = mem_game.auto_slot()
    mem_game.choose_slot(slot)
    if mem_game.phase == "target":
        mem_game.choose_target(mem_game.auto_target())

    # 洗牌：所有人的记忆作废
    player0.dust = 5
    assert mem_game.skill_shuffle()
    assert all(mem.status(pos) == "U"
               for pos in range(1, 2 * mem_game.n + 1))
    for other in mem_game.players[1:]:
        assert all(other.memory.status(pos) == "U"
                   for pos in range(1, 2 * mem_game.n + 1))

    # ---------- 淘汰：轮到就跳过；队列空时全体 +1 星辰 ----------
    game = FateBattleGame(n=12, players=3, seed=13)
    game.players[1].hp = 0
    assert game._check_winner() is False
    game.judge.cancel_turn()
    game.current = 2
    game.queue = deque([1, 0])
    game._advance_queue()
    assert game.current == 0
    for other in game.players:
        other.dust = 0
    game.judge.cancel_turn()
    game.current = 2
    game.queue = deque([1])
    game._advance_queue()
    assert game.current in (0, 2)
    assert game.players[0].dust == 1 and game.players[2].dust == 1
    assert game.players[1].dust == 0
    game.players[2].hp = 0
    assert game._check_winner() is True
    assert game.over and game.winner == 0

    # 玩家数量只能 2..4，卡牌对数至少 8
    for bad in (1, 5):
        try:
            FateBattleGame(n=12, players=bad)
        except ValueError:
            pass
        else:
            raise AssertionError("玩家数量越界应该报错")
    try:
        FateBattleGame(n=7)
    except ValueError:
        pass
    else:
        raise AssertionError("n < 8 应该报错")

    # ---------- 场景：行动条 / 技能 / 放牌 / 选目标 ----------
    scene = FateBattleScene(n=12, players=3, seed=5)
    from game import metrics as metrics_module
    assert scene.grid_top == metrics_module.LAYOUT["game.grid_top"]
    scene.draw(screen)
    assert len(scene.game.status_rows()) == 3
    assert scene.game.queue_rows()[0]["current"] is True
    assert len(scene._action_rows()) == len(scene.game.queue_rows())

    # 轮到人类时把行为 1 都点一遍
    for _ in range(600):
        scene.update(0.1)
        if (scene.game.current == 0 and scene.phase == "idle"
                and scene.game.phase == "first" and scene.toast_timer <= 0
                and not scene.toasts
                and scene._event_seq == scene.game.event_seq):
            break
    assert scene.game.current == 0, "人机应该把回合交回给 0 号位"
    player = scene.game.players[0]
    player.dust = 20
    width, height = screen.get_size()
    buttons = scene._skill_rects(width, height)
    poke = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                              pos=buttons["peek"].center)
    assert scene.handle_event(poke) is None
    assert scene.skill_mode == "peek"
    scene.draw(screen)
    probe = next(position for position in range(1, 2 * scene.n + 1)
                 if scene.game.is_playable(position))
    scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1,
        pos=scene.rects[probe].center))
    assert scene.peek == (probe, scene.game.card_values()[probe])
    scene.draw(screen)
    for skill in ("heal", "shuffle", "push"):
        scene._poll_events(0)
        while scene.toast_timer > 0 or scene.toasts:
            scene._poll_events(10)
        scene.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=buttons[skill].center))
    assert player.dust < 20
    scene.draw(screen)

    # 技能也会产生事件提示，测试里直接跳过排队（不真等 2 秒）
    scene._event_seq = scene.game.event_seq
    scene.toasts.clear()
    scene.toast = ""
    scene.toast_timer = 0.0

    # 走一次配对 -> 放牌 -> 选目标
    pair, value = _fate_pair(scene.game)
    assert pair is not None
    scene._select_card(pair[0])
    for _ in range(200):
        scene.update(1 / 60)
        if scene.phase == "waiting_j":
            break
    scene._select_card(pair[1])
    for _ in range(200):
        scene.update(1 / 60)
        if scene.phase in ("placing", "over"):
            break
    assert scene.phase == "placing", scene.phase
    scene.draw(screen)
    slot = next(index for index in range(3)
                if player.slots[index] is None)
    rect = scene._placement_rects(width, height)[slot]
    scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    if not scene.game.over:
        assert scene.phase in ("target", "idle")
        if scene.phase == "target":
            scene.draw(screen)
            target_player, target_rect = scene._target_rects(width, height)[0]
            scene.handle_event(pygame.event.Event(
                pygame.MOUSEBUTTONDOWN, button=1, pos=target_rect.center))
    scene.draw(screen)

    scene.phase = "over"
    scene.game.winner = 0
    scene.draw(screen)
    buttons = scene._result_buttons(*screen.get_size())
    assert buttons["restart"].width > 0
    scene.restart()
    assert scene.phase == "idle"
    assert len(scene.game.players) == 3

    # 事件提示：一条一条排队，每条停留 2 秒
    scene.toast = ""
    scene.toast_timer = 0.0
    scene.toasts = []
    scene._event_seq = scene.game.event_seq
    scene.game._log("事件A", kind="skill")
    scene.game._log("事件B", kind="skill")
    scene._poll_events(0.0)
    assert scene.toast == "事件A"
    assert [event["text"] for event in scene.toasts] == ["事件B"]
    assert scene.toast_timer == 2.0
    scene._poll_events(2.1)
    assert scene.toast == "事件B"
    scene._poll_events(2.1)
    assert scene.toast == ""

    # 事件提示期间整局停留：计时 / 动画不走，提示走完才继续
    scene.run_started = True
    scene.elapsed = 0.0
    scene.toast = "停留中"
    scene.toast_timer = 1.0
    scene.update(0.5)
    assert scene.elapsed == 0.0
    assert abs(scene.toast_timer - 0.5) < 1e-6
    scene.toast_timer = 0.0
    scene.toast = ""
    scene.update(0.5)
    assert scene.elapsed > 0.0

    # 辅助记忆：自动把 D / P 记到牌上（塔罗牌面用 0..n-1）
    assist_scene = FateBattleScene(n=8, players=2, seed=3, assist=True)
    assist_scene.draw(screen)
    memory = assist_scene.game.players[0].memory
    memory.observe(1, 3)
    memory.pair(2, 6, 4, 9)
    assist_scene.draw(screen)
    assert assist_scene.memory_marks.marks[1] == (2,)
    assert assist_scene.memory_marks.marks[2] == (3, 8)
    assert assist_scene.memory_marks.marks[6] == (3, 8)
    assist_scene.assist = False
    assist_scene.draw(screen)
    assert assist_scene.memory_marks.marks == {}


# 功能：把回合推进到 0 号位（真人）手里。
def _advance_to_human(game, limit=200):
    for _ in range(limit):
        if game.over:
            return False
        if game.current_player().human:
            return True
        if game.phase in ("first", "second"):
            game.auto_pick()
        elif game.phase == "settle":
            game.settle()
        elif game.phase == "placing":
            game.choose_slot(game.auto_slot())
        elif game.phase == "target":
            game.choose_target(game.auto_target())
    return False


# 功能：找一对牌值在 [low, high] 的配对；返回 ((位置, 位置), 牌值)。
def _fate_pair(game, low=1, high=22, avoid=()):
    values = game.card_values()
    avoid = set(avoid)
    seen = {}
    for position in range(1, len(values)):
        value = values[position]
        if value == -1 or not low <= value <= high:
            continue
        if value in avoid:
            continue
        if not game.is_playable(position):
            continue
        if value in seen:
            return (seen[value], position), value
        seen[value] = position
    return None, None


def main():
    failed = 0
    for name, check in (("controller_win", check_controller_win),
                        ("controller_no_limit", check_controller_no_limit),
                        ("controller_difficulties",
                         check_controller_difficulties),
                        ("scene_flow", check_scene_flow),
                        ("scene_turn_cycle", check_scene_turn_cycle),
                        ("setup_scene", check_setup_scene),
                        ("setup_modes", check_setup_modes),
                        ("full_clear_scene", check_full_clear_scene),
                        ("extra_scenes", check_extra_scenes),
                        ("editor", check_editor),
                        ("password", check_password),
                        ("intro_menu", check_intro_menu),
                        ("mode_setup", check_mode_setup),
                        ("annotation", check_annotation),
                        ("assist", check_assist),
                        ("fate_bot", check_fate_bot),
                        ("memory_complete", check_memory_complete),
                        ("three_spread", check_three_spread),
                        ("tarot_race", check_tarot_race),
                        ("presentation", check_presentation),
                        ("settings", check_settings),
                        ("fate_traits", check_fate_traits),
                        ("fate_battle", check_fate_battle),
                        ("deck_assets", check_deck_assets),
                        ("app_extras", check_app_extras),
                        ("debug_jumps", check_debug_jumps),
                        ("witch_controller", check_witch_controller),
                        ("witch_swap_effect", check_witch_swap_effect),
                        ("witch_full_mode", check_witch_full_mode),
                        ("witch_scene", check_witch_scene),
                        ("app_flow", check_app_flow)):
        try:
            check()
        except AssertionError as error:
            failed += 1
            print(f"FAIL {name}: {error}")
        else:
            print(f"OK   {name}")
    pygame.quit()
    print("all passed" if failed == 0 else f"{failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())


