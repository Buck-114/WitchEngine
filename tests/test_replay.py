"""回放测试：控制器记录双方步骤 / 评测机 I/O、只留 10 场、步进查看。"""
import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from game import replay as replay_module  # noqa: E402
from modes.classic.pygame.controller import MainGame, WitchGame  # noqa: E402
from game.replay import (ReplayRecorder, build_frames, build_steps,  # noqa: E402
                         event_text, human_side, load_replays, save_replay)
from game.timeline import phase_duration  # noqa: E402
from game.scene_replay import ReplayListScene, ReplayScene  # noqa: E402

TEST_PATH = ROOT / "tests" / "_replay_test.json"


# 功能：把回放文件指到测试临时文件并清空。
def reset():
    replay_module.PATH = str(TEST_PATH)
    replay_module.ENABLED = True
    try:
        TEST_PATH.unlink()
    except OSError:
        pass


# 功能：从完整牌值里找一对。
def matching_pair(values):
    seen = {}
    for position in range(1, len(values)):
        value = values[position]
        if value < 0:
            continue
        if value in seen:
            return seen[value], position
        seen[value] = position
    return None


# 功能：经典模式一局：记下双方步骤和评测机 I/O。
def check_main_recording():
    reset()
    recorder = ReplayRecorder("classic", 3, "single", deck=0,
                              difficulty=0, players=["我", "魔女·休闲"])
    game = MainGame(3, difficulty=0, seed=2, mode="single",
                    recorder=recorder)
    pair = matching_pair(game.card_values())
    assert pair is not None
    for position in pair:
        assert game.pick(position) is not None
    assert game.phase == "settle"
    game.settle()
    assert game.over and recorder.saved

    replays = load_replays()
    assert len(replays) == 1
    replay = replays[0]
    assert replay["result"]["winner"] == "player"
    assert replay["steps"] == 1
    events = replay["events"]
    sides = {event.get("side") for event in events
             if event.get("type") == "move"}
    assert {"player", "witch"} <= sides, sides
    operations = {event.get("op") for event in events
                  if event.get("type") in ("judge_in", "judge_out")}
    assert {"submit", "pick", "value", "verdict", "board"} <= operations

    # 真人玩家视角：只有当前翻开的牌可见，其余实际值不露出来。
    assert human_side(replay) == "player"
    frames = build_frames(replay)
    pick = next(frame for frame in frames
                if frame["action"] == "pick"
                and frame["event"].get("type") == "move")
    position = pick["event"]["pos"]
    assert pick["values"][position] == pick["actual"][position] > 0
    hidden = [index for index in range(1, len(pick["actual"]))
              if pick["actual"][index] > 0 and index not in pick["face_up"]]
    assert hidden and all(pick["values"][index] == 0 for index in hidden)
    close = next(frame for frame in frames
                 if frame["action"] == "close")
    assert close["face_up"] == []
    assert close["fx"]

    # 回放页从第 0 回合（全牌背）开始；single 最后一回合停在第二张翻牌，
    # 不再多一步移除。
    steps = build_steps(replay)
    assert len(steps) == 3
    assert [step["phase"] for step in steps] == [
        "opening", "first", "second"]
    assert steps[0]["label"] == "第 0 回合 · 开局"
    assert steps[0]["face_up"] == []
    assert all(value == 0 for value in steps[0]["values"])
    assert "翻开第一张牌" in steps[1]["label"]
    assert "翻开第二张牌" in steps[2]["label"]
    assert not any(step["phase"] == "settle" for step in steps)


# 功能：魔女模式：AI 玩家选牌、人类换牌 / 翻开也进回放。
def check_witch_recording():
    reset()
    recorder = ReplayRecorder("witch", 3, "single", deck=0,
                              difficulty=0, players=["我", "玩家·休闲"])
    game = WitchGame(3, difficulty=0, seed=4, mode="single",
                     recorder=recorder)
    for _ in range(12):
        position = game.ai_pick()
        assert position is not None
        candidates = game.swap_candidates()
        if candidates:
            game.choose_swap(candidates[0])
        game.reveal()
        position = game.ai_pick()
        assert position is not None
        candidates = game.swap_candidates()
        if candidates:
            game.choose_swap(candidates[-1])
        game.reveal()
        game.settle()
        if game.over:
            break
        game.begin_turn()
    events = recorder.data["events"]
    actions = {event.get("action") for event in events
               if event.get("type") == "move"}
    assert {"pick", "reveal", "close"} <= actions, actions
    assert any(event.get("action") in ("swap", "keep") for event in events)
    if game.over:
        assert recorder.saved

    # 回放统一套用玩家视角：魔女模式记录也按玩家视角，只有翻开的牌显示数值。
    assert human_side(recorder.data) == "witch"      # 原始记录仍标记真人魔女
    steps = build_steps(recorder.data)
    assert steps
    assert all(not step["ghost"] for step in steps)
    first = steps[0]
    hidden = [index for index in range(1, len(first["actual"]))
              if first["actual"][index] > 0
              and index not in first["face_up"]]
    assert hidden
    assert all(first["values"][index] == 0 for index in hidden)
    swap_frame = next(
        (frame for frame in steps
         if frame["action"] == "pick"
         and frame["event"].get("type") == "move"), None)
    assert swap_frame is not None
    # 回放视图本身也强制玩家视角
    view = ReplayScene(recorder.data)
    assert view.human == "player"
    assert not any(view.frames[0]["ghost"])


# 功能：只保留最近 10 场（新的在前）。
def check_limit():
    reset()
    for index in range(12):
        save_replay({
            "version": 1,
            "id": f"replay-{index}",
            "created": f"2026-01-01T00:00:{index:02d}",
            "kind": "classic", "n": 4, "mode": "single", "deck": 0,
            "players": ["甲", "乙"], "events": [], "result": {},
            "steps": 0, "duration": 0.0,
        })
    replays = load_replays()
    assert len(replays) == 10
    assert replays[0]["id"] == "replay-11"
    assert replays[-1]["id"] == "replay-2"


# 功能：完全配对：每回合仍是三步，匹配的牌在第三步后消除。
def check_full_steps():
    reset()
    recorder = ReplayRecorder("classic", 2, "full", deck=0,
                              difficulty=0, players=["我", "魔女·休闲"],
                              extra={"human_side": "player"})
    game = MainGame(2, difficulty=0, seed=13, mode="full",
                    recorder=recorder)
    turns = 0
    while not game.over and turns < 10:
        pair = matching_pair(game.card_values())
        assert pair is not None
        for position in pair:
            game.pick(position)
        game.settle()
        turns += 1
    assert game.over
    steps = build_steps(load_replays()[0])
    assert len(steps) == 1 + 3 * turns
    assert steps[0]["phase"] == "opening"
    assert steps[0]["label"] == "第 0 回合 · 开局"
    assert [step["phase"] for step in steps[1::3]] == ["first"] * turns
    assert [step["phase"] for step in steps[3::3]] == ["settle"] * turns
    for step in steps[3::3]:
        for position in step["pair"]:
            assert step["after_values"][position] == -1

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    scene = ReplayScene(load_replays()[0])
    # 翻牌动画的缩放 / 倒放：vanish 阶段卡牌先缩小消失，appear 阶段放大回来。
    settle_index = next(
        index for index, step in enumerate(scene.frames)
        if step["phase"] == "settle" and step["matched"])
    first_settle = scene.frames[settle_index]
    scene.index = settle_index - 1
    scene.step(1)
    assert scene.settle_phase == "vanish"
    scene.update(phase_duration("vanish", scene.settle_scale) * 0.5)
    scene.draw(screen)
    for position in first_settle["pair"]:
        assert scene.cards[position].vanish > 0
    scene.update(phase_duration("vanish", scene.settle_scale))
    assert scene.settle_applied is True
    scene.draw(screen)
    for index in range(len(scene.frames)):
        scene.index = index
        scene.settle_applied = False
        scene._sync_cards(immediate=True)
        scene.draw(screen)
        scene.update(1.0)
        scene.draw(screen)


# 功能：回放列表 / 回放页：能画、能点、能步进。
def check_scenes():
    reset()
    recorder = ReplayRecorder("classic", 3, "single", deck=0,
                              difficulty=0, players=["我", "魔女·休闲"])
    game = MainGame(3, difficulty=0, seed=7, mode="single",
                    recorder=recorder)
    pair = matching_pair(game.card_values())
    for position in pair:
        game.pick(position)
    game.settle()
    replay = load_replays()[0]

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    listing = ReplayListScene()
    listing.draw(screen)
    rows = listing._row_rects(screen)
    assert len(rows) == 1
    action = listing.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1,
        pos=listing._watch_rect(screen, rows[0][1]).center))
    assert action == ("watch", replay["id"])

    scene = ReplayScene(replay)
    assert scene.human == "player"
    scene.draw(screen)
    assert scene.index == 0
    # 跳到一次玩家选牌的前一帧，步进后卡牌应该开始翻面
    pick_index = next(
        index for index, frame in enumerate(scene.frames)
        if index > 0 and frame["action"] == "pick"
        and frame["event"].get("type") == "move")
    scene.index = max(0, pick_index - 1)
    scene._sync_cards(immediate=True)
    scene.step(1)
    position = scene.frames[scene.index]["event"]["pos"]
    card = scene.cards[position]
    assert card.flip_target == 1.0
    scene.update(0.05)
    assert 0.0 < card.flip < 1.0
    scene.update(1.0)
    assert card.flip == 1.0
    scene.draw(screen)
    scene.step(1)
    assert scene.index == pick_index + 1
    values, _par = scene._board()
    assert len(values) == 2 * replay["n"] + 1
    for _ in range(100):
        scene.step(1)
        scene.update(1 / 60)
        scene.draw(screen)
    assert scene.index == len(scene.frames) - 1
    scene.draw(screen)
    assert event_text(scene.events[-1])

    # 回放里实时开关辅助记忆
    assert scene.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_m)) is None
    assert scene.assist is True
    scene.draw(screen)
    assert isinstance(scene._memory_marks(), dict)
    scene.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_m))
    assert scene.assist is False

    # 坏 / 空回放不能崩
    empty = ReplayScene({"n": 4, "mode": "single", "deck": 0,
                         "kind": "classic", "events": []})
    empty.draw(screen)
    empty.step(1)
    empty.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_RIGHT))
    empty.draw(screen)


# 功能：测试入口。
# 功能：所有模式的回放标题 / 结果标签。
def check_kind_labels():
    from game.scene_replay import replay_subtitle, replay_title

    assert replay_title({"kind": "race", "players": ["A", "B"]}) == \
        "塔罗竞速 · A vs B"
    assert replay_title({"kind": "fate", "players": ["A", "B"]}) == \
        "命运对决 · A vs B"
    assert replay_title({"kind": "three_spread", "players": ["A"]}) == \
        "塔罗三牌阵 · A"
    race = replay_subtitle({"kind": "race", "mode": "full", "n": 8,
                            "steps": 3, "created": "x",
                            "result": {"winner": "opponent"}})
    assert "对手胜" in race and "8 对" in race
    fate = replay_subtitle({"kind": "fate", "mode": "full", "n": 8,
                            "steps": 3, "created": "x",
                            "result": {"winner": "draw"}})
    assert "平局" in fate


# 功能：命运回放的状态快照、行动条 / Tab 状态。
def check_fate_states():
    import pygame

    from game.scene_replay import FateReplayScene
    from modes.fate_battle.judge.game import FateBattleGame

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    recorder = ReplayRecorder("fate", 12, "full", deck=2,
                              players=["A", "B", "C"])
    game = FateBattleGame(n=12, players=3, seed=3, human=False,
                          recorder=recorder)
    guard = 0
    while not game.over and guard < 3000:
        guard += 1
        if game.phase in ("first", "second"):
            game.auto_pick()
        elif game.phase == "settle":
            game.settle()
        elif game.phase == "placing":
            game.choose_slot(game.auto_slot())
        elif game.phase == "target":
            game.choose_target(game.auto_target())
        else:
            raise AssertionError(game.phase)
    assert game.over and recorder.saved
    states = [event for event in recorder.data["events"]
              if event.get("type") == "state"]
    assert states
    state = states[0]["data"]
    assert state["rows"] and state["players"]
    assert state["values"] and state["par"]
    assert state.get("perspective") is not None
    assert "memory" in state and "flipped" in state
    scene = FateReplayScene(recorder.data)
    assert len(scene.frames) == len(states)
    assert scene.view_label.startswith("玩家视角")
    scene.draw(screen)
    # 当前用户视角：只有当前翻开的牌正面朝上
    flipped = next((state["data"]["flipped"] for state in states
                    if state["data"].get("flipped")), [])
    if flipped:
        index = next(index for index, state in enumerate(states)
                     if state["data"].get("flipped"))
        scene.index = index
        scene._sync_cards(immediate=True)
        assert set(scene.frames[index]["face_up"]) == set(flipped)
    assert scene.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_m)) is None
    assert scene.assist is True
    scene.draw(screen)
    assert isinstance(scene._memory_marks(), dict)
    scene.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_m))
    assert scene.assist is False
    assert scene.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_TAB)) is None
    assert scene.tab_held
    scene.draw(screen)
    assert scene.handle_event(pygame.event.Event(
        pygame.KEYUP, key=pygame.K_TAB)) is None
    assert not scene.tab_held


def main():
    failed = 0
    for name, check in (("main_recording", check_main_recording),
                        ("witch_recording", check_witch_recording),
                        ("full_steps", check_full_steps),
                        ("limit", check_limit),
                        ("scenes", check_scenes),
                 ("kind_labels", check_kind_labels),
                 ("fate_states", check_fate_states)):
        try:
            check()
        except AssertionError as error:
            failed += 1
            print(f"FAIL {name}: {error}")
        else:
            print(f"OK   {name}")
    try:
        TEST_PATH.unlink()
    except OSError:
        pass
    print("all passed" if failed == 0 else f"{failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
