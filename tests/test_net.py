"""联机测试：中继、偏好合并、房间 / 准备 / 设置 / 划拳承诺揭示、两回合比赛。"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modes.classic.pygame.controller import MainGame, WitchGame  # noqa: E402
from game import replay as replay_module  # noqa: E402
from net import (NetSession, RemotePlayerPort, RemoteWitchPort,  # noqa: E402
                 clean_profile, compare_results, merge_profiles,
                 new_room_code, normalize_code, rps_result)
from net.relay import LoopbackHub  # noqa: E402

# 联机测试里也有完整对局，不要往用户目录写回放。
replay_module.ENABLED = False
replay_module.PATH = str(ROOT / "tests" / "_net_replay_test.json")
try:
    Path(replay_module.PATH).unlink()
except OSError:
    pass

PROFILE_A = {"n": 4, "mode": "single", "obs_time": 1.0, "strict": False,
             "reaction": 2.0}
PROFILE_B = {"n": 16, "mode": "full", "obs_time": 4.0, "strict": True,
             "reaction": 8.0}


# 功能：消息通道：按类型取消息、忽略自己发的、房间码规范化。
def check_relay():
    hub = LoopbackHub()
    first = hub.connect()
    second = hub.connect()
    first.send(t="pick", pos=3)
    first.send(t="arrays", values=[0, 1], par=[0, 0])
    assert second.take(("pick",))["pos"] == 3
    assert second.take(("pick",)) is None
    assert second.take(("arrays",))["values"] == [0, 1]
    assert first.take(("pick",)) is None          # 自己的消息收不到
    assert len(new_room_code()) == 6
    assert set(new_room_code()) <= set(
        "ABCDEFGHJKLMNPQRSTUVWXYZ23456789")
    assert normalize_code("ab-c2 34") == "ABC234"


# 功能：偏好合并 / 划拳 / 成绩比较。
def check_rules():
    merged = merge_profiles(PROFILE_A, PROFILE_B, "first")
    assert merged["n"] == 9                      # 10 吸附到最近的 9 对
    assert abs(merged["obs_time"] - 2.0) < 1e-6  # 1 * 4 开根号
    assert abs(merged["reaction"] - 4.0) < 1e-6  # 2 * 8 开根号
    assert merged["mode"] == "single"            # 胜者（first）的
    assert merged["strict"] is False
    merged = merge_profiles(PROFILE_A, PROFILE_B, "second")
    assert merged["mode"] == "full"
    assert merged["strict"] is True

    # 平均值吸附到已有档位；一样接近时选难度低的（n 更小 / 时间更长）。
    snapped = merge_profiles(
        {"n": 4, "obs_time": 1.0, "reaction": 2.0},
        {"n": 5, "obs_time": 2.25, "reaction": 4.5}, "first")
    assert snapped["n"] == 4
    assert snapped["obs_time"] == 2.0
    assert snapped["reaction"] == 4.0
    assert snapped["n"] in (2, 3, 4, 5, 6, 7, 8, 9, 12, 15, 18, 20, 22)
    assert snapped["obs_time"] in (0.1, 0.3, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0)

    assert rps_result("rock", "scissors") == "first"
    assert rps_result("scissors", "rock") == "second"
    assert rps_result("paper", "paper") == "draw"
    assert rps_result("paper", "rock") == "first"
    assert rps_result("rock", "paper") == "second"

    fast = {"turns": 7, "time": 20.0}
    slow = {"turns": 9, "time": 10.0}
    assert compare_results(fast, slow) == 1      # 回合优先
    assert compare_results(slow, fast) == -1
    same_turns = {"turns": 7, "time": 19.0}
    assert compare_results(same_turns, fast) == 1  # 回合一样比用时
    assert compare_results(fast, fast) == 0

    cleaned = clean_profile({"n": 999, "obs_time": -1, "mode": "x"})
    assert cleaned["n"] <= 22
    assert cleaned["obs_time"] >= 0.1
    assert cleaned["mode"] in ("single", "full")
    # 联机的反应时间上限翻倍到 60 秒
    assert clean_profile({"reaction": 999})["reaction"] == 60.0


def setup_pair():
    """建一对回环会话并走到划拳前（访客准备、房主开设置、双方提交）。"""
    hub = LoopbackHub()
    host = NetSession.host(PROFILE_A, "LOOP", relay=hub.connect(),
                           nick="小魔女")
    guest = NetSession.join(PROFILE_B, "LOOP", relay=hub.connect(),
                            nick="猎人")
    for _ in range(50):
        host.poll()
        guest.poll()
    assert host.peer_present and guest.peer_present
    assert host.peer_name() == "猎人"
    assert guest.peer_name() == "小魔女"
    assert host.phase == "room" and guest.phase == "room"
    guest.set_ready(True)
    for _ in range(20):
        host.poll()
        guest.poll()
    assert host.peer_ready is True
    assert host.open_settings() is True
    for _ in range(20):
        host.poll()
        guest.poll()
    assert host.phase == "settings"
    assert guest.phase == "settings"
    guest.submit_profile(PROFILE_B)
    for _ in range(20):
        host.poll()
        guest.poll()
    assert host.peer_profile is not None
    host.submit_profile(PROFILE_A, start=True)
    for _ in range(20):
        host.poll()
        guest.poll()
    assert host.phase == "rps"
    assert guest.phase == "rps"
    return host, guest


# 功能：房间 → 准备 → 设置 → 划拳：状态和合并参数都对。
def check_handshake():
    host, guest = setup_pair()
    assert host.settings["n"] == guest.settings["n"] == 9
    assert host.settings["obs_time"] == guest.settings["obs_time"] == 2.0
    assert guest.peer_profile["n"] == 4
    # 没准备时房主打不开设置
    hub = LoopbackHub()
    host2 = NetSession.host(PROFILE_A, "LOOP", relay=hub.connect())
    NetSession.join(PROFILE_B, "LOOP", relay=hub.connect())
    host2.poll()
    assert host2.peer_present is True
    assert host2.peer_ready is False
    assert host2.open_settings() is False


# 功能：划拳承诺 / 揭示：平局重来，分出胜负后第一回合先后手正确。
def check_rps():
    host, guest = setup_pair()
    host.choose_rps("rock")
    guest.choose_rps("rock")
    for _ in range(20):
        host.poll()
        guest.poll()
    assert host.rps_winner is None                # 平局
    assert host.rps_commit is False
    assert host.rps_draw is True
    assert host.last_draw == ("rock", "rock")
    host.rps_draw = False
    guest.rps_draw = False
    host.choose_rps("paper")
    guest.choose_rps("rock")
    for _ in range(20):
        host.poll()
        guest.poll()
    assert host.rps_winner == "me"
    assert guest.rps_winner == "peer"
    assert host.settings["mode"] == "single"      # 胜者（host）的配对方式
    assert host.side_for(1) == "player"
    assert guest.side_for(1) == "witch"
    assert host.side_for(2) == "witch"
    assert guest.side_for(2) == "player"
    # 一方到点后广播“回合开始”，另一方即使计时器慢也会被拉进对局
    host.request_round_start()
    guest.poll()
    assert guest.round_go == 1
    guest.request_round_start()
    host.poll()
    assert host.round_go == 1


# 功能：承诺阶段不泄露拳（对方只看到“已锁定”）。
def check_rps_commit():
    host, guest = setup_pair()
    host.choose_rps("scissors")
    guest.poll()
    guest.poll()
    assert guest.peer_commit is True
    assert guest.peer_rps is None                 # 还没揭示
    assert guest.rps_choice is None
    guest.choose_rps("rock")
    for _ in range(20):
        host.poll()
        guest.poll()
    assert guest.peer_rps == "scissors"
    assert guest.rps_winner == "me"               # 石头赢剪刀


# 功能：一整场两回合比赛：换边、报成绩、算输赢。
def check_full_match():
    def matching_pair(values, game):
        seen = {}
        for position in range(1, len(values)):
            value = values[position]
            if value < 0 or not game.is_playable(position):
                continue
            if value in seen:
                return seen[value], position
            seen[value] = position
        return None

    def drain(game, value, tries=300):
        for _ in range(tries):
            if value is not None:
                return value
            value = game.resume()
        raise AssertionError("等待对手超时")

    def play_round(player_session, witch_session, settings):
        n = int(settings["n"])
        mode = settings["mode"]
        size = 2 * n
        witch = WitchGame(n, difficulty=0, seed=1, mode=mode,
                          player=RemotePlayerPort(witch_session.relay, size))
        player = MainGame(n, difficulty=0, seed=1,
                          obs_time=float(settings["obs_time"]),
                          strict=bool(settings["strict"]), mode=mode,
                          witch=RemoteWitchPort(player_session.relay,
                                                size, mode))
        turns = 0
        while not player.over and turns < 40:
            pair = matching_pair(witch.card_values(), player)
            assert pair is not None, turns
            for position in pair:
                assert player.pick(position) is None
                slot = None
                for _ in range(300):
                    slot = witch.ai_pick()
                    if slot is not None:
                        break
                assert slot == position
                if witch.swap_candidates():
                    witch.choose_swap(witch.swap_candidates()[0])
                witch.reveal()
                drain(player, None)
            verdict = player.settle()
            assert witch.settle() == verdict
            if player.over:
                break
            witch.begin_turn()
            for _ in range(300):
                if player.resume_head():
                    break
            turns += 1
        assert player.over
        player_session.finish_round(player.step_count, 12.5)
        witch_session.finish_round(player.step_count, None)
        for _ in range(50):
            player_session.poll()
            witch_session.poll()
            if (player_session.round_ready()
                    and witch_session.round_ready()):
                break
        return player_session.results[player_session.round]

    host, guest = setup_pair()
    host.choose_rps("paper")
    guest.choose_rps("rock")
    for _ in range(20):
        host.poll()
        guest.poll()
    assert host.rps_winner == "me"
    settings = host.settings

    first = play_round(host, guest, settings)
    assert first["turns"] > 0 and first["time"] == 12.5
    host.begin_round(2)
    guest.begin_round(2)
    second = play_round(guest, host, settings)
    assert second["turns"] > 0

    for _ in range(50):
        host.poll()
        guest.poll()
    host_verdict = host.verdict()
    guest_verdict = guest.verdict()
    assert host_verdict is not None and guest_verdict is not None
    assert host_verdict["winner"] == {
        "me": "peer", "peer": "me", "draw": "draw"}[
            guest_verdict["winner"]]
    assert host_verdict["mine"] in (first, second)
    assert host_verdict["theirs"] in (first, second)

    # 结束后回房间：准备 / 参数 / 比分都清空
    host.reset_match()
    guest.reset_match()
    assert host.phase == "room"
    assert host.results == {}
    assert host.rps_winner is None
    assert host.peer_ready is False
    assert host.profile_ready is False
    assert host.peer_profile is None


# 功能：远程端口：对手没回应时返回 None，回应后用 resume 收尾。
def check_remote_waiting():
    hub = LoopbackHub()
    player_relay = hub.connect()
    witch_relay = hub.connect()
    witch_port = RemotePlayerPort(witch_relay, 8)
    player = MainGame(4, difficulty=0, seed=0, mode="full",
                      witch=RemoteWitchPort(player_relay, 8, "full"))
    assert player.phase == "head"
    assert player.resume() is None
    assert player.is_playable(1) is False

    values = [0, 1, 1, 2, 2, 3, 3, 4, 4]
    witch_port.push_arrays(values, [0] * 9)
    assert player.resume_head()
    assert player.phase == "first"
    assert player.is_playable(1)

    assert player.pick(1) is None
    assert witch_port.first() == 1
    witch_port.push_arrays(values, [0] * 9)
    assert player.resume() == 1
    assert player.phase == "second"

    assert player.pick(2) is None
    assert witch_port.second() == 2
    witch_port.push_arrays(values, [0] * 9)
    assert player.resume() == 1
    assert player.phase == "settle"
    assert player.settle() == 1


# 功能：联机玩家端开局数组还没到就画场景（完全配对）不能崩。
def check_head_draw():
    import pygame

    from modes.classic.pygame.scene_standard import StandardScene

    hub = LoopbackHub()
    relay = hub.connect()
    game = MainGame(4, difficulty=0, seed=0, mode="full",
                    witch=RemoteWitchPort(relay, 8, "full"))
    assert game.phase == "head"
    assert game.judge.board is None
    assert game.cleared_pairs() == 0
    assert game.removed_positions() == set()

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    scene = StandardScene(4, obs_time=2.0, difficulty=0, seed=0,
                          mode="full", game=game, net=True)
    assert scene.phase == "idle"
    scene.draw(screen)
    scene.update(1 / 60)
    scene.draw(screen)


# 功能：玩家超时：反应时间一到就随机选一张还能点的牌。
def check_timeout_pick():
    import os

    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame

    from modes.classic.pygame.scene_standard import StandardScene

    pygame.init()
    pygame.display.set_mode((1440, 900))
    scene = StandardScene(3, obs_time=0.1, difficulty=0, seed=1,
                          net=True, reaction=0.4)
    assert scene.phase == "idle"
    scene.update(1 / 60)
    assert scene.phase == "idle"
    for _ in range(40):
        scene.update(1 / 60)
    assert scene.phase in ("flip1", "waiting_j", "flip2"), scene.phase
    assert scene.first_pos is not None


# 功能：房间 / 划拳 / 结果页：能画、能点、计时推进。
def check_scenes():
    import pygame

    from game.scene_net import LobbyScene, ResultScene, RoomScene, RpsScene

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    lobby = LobbyScene()
    lobby.draw(screen)
    buttons = lobby._buttons(screen)
    # 昵称框右边和下面按钮右边对齐
    assert lobby._nick_rect(screen).right == buttons["create"].right
    # “返回”不依赖昵称
    assert lobby.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1,
        pos=buttons["back"].center)) == "back"
    # 先输昵称，否则不让开房 / 加入
    assert lobby.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1,
        pos=buttons["join"].center)) is None
    assert lobby.dialog is False
    assert "昵称" in lobby.message
    # 点一下昵称框、松手后仍要保持编辑（以前的 bug 是松手就退出）
    nick_rect = lobby._nick_rect(screen)
    lobby.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=nick_rect.center))
    lobby.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONUP, button=1, pos=nick_rect.center))
    assert lobby.editing_nick is True
    # 中文走 TEXTINPUT（输入法上屏）
    lobby.handle_event(pygame.event.Event(
        pygame.TEXTINPUT, text="小魔女"))
    assert lobby.nick == "小魔女"
    assert lobby.editing_nick is True
    lobby.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_BACKSPACE))
    assert lobby.nick == "小魔"
    lobby.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_RETURN))
    assert lobby.editing_nick is False
    lobby.nick = "hunter"
    buttons = lobby._buttons(screen)
    assert lobby.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1,
        pos=buttons["join"].center)) is None
    assert lobby.dialog is True
    lobby.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="k7m3pd"))
    assert lobby.code == "K7M3PD"
    assert lobby.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_RETURN)) == ("join", "K7M3PD")
    lobby.draw(screen)

    hub = LoopbackHub()
    host = NetSession.host(PROFILE_A, "LOOP", relay=hub.connect(),
                           nick="小魔女")
    guest = NetSession.join(PROFILE_B, "LOOP", relay=hub.connect(),
                            nick="猎人")
    for _ in range(20):
        host.poll()
        guest.poll()
    room = RoomScene(host)
    room.update(1 / 60)
    room.draw(screen)
    assert len(host.member_list()) == 2
    buttons = room._button_rects(screen)
    assert set(buttons) == {"duel", "race", "fate", "games", "cancel"}
    # 联机大厅只保留多人模式：单人经典 / 魔女入口已删去
    assert "classic" not in buttons and "witch" not in buttons
    # 房间只有一名对手时，点“双人对战”直接发出邀请。
    assert room.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1,
        pos=buttons["duel"].center)) is None
    assert room.picker is False
    assert host.outgoing_invite is not None
    assert "猎人" in room._status_text()
    # 访客收到邀请：房间页能画、点“接受”
    for _ in range(20):
        host.poll()
        guest.poll()
    assert len(guest.incoming_invites) == 1
    guest_room = RoomScene(guest)
    guest_room.update(1 / 60)
    guest_room.draw(screen)
    accept = guest_room._invite_buttons(screen)["accept"]
    assert guest_room.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=accept.center)) is None
    assert guest.phase == "settings"
    for _ in range(20):
        host.poll()
        guest.poll()
    assert host.phase == "settings"
    assert host.match_peer == guest.my_mid
    assert guest.match_peer == host.my_mid

    # 走完设置：访客提交、房主提交并开始
    guest.submit_profile(PROFILE_B)
    for _ in range(20):
        host.poll()
        guest.poll()
    host.submit_profile(PROFILE_A, start=True)
    for _ in range(20):
        host.poll()
        guest.poll()
    assert host.phase == "rps", host.phase

    rps = RpsScene(host)
    for _ in range(20):
        host.poll()
        guest.poll()
    rps.update(1 / 60)
    rps.draw(screen)
    rect = rps._buttons(screen)["rock"]
    rps.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    assert host.rps_commit is True
    guest.choose_rps("scissors")
    for _ in range(20):
        host.poll()
        guest.poll()
        rps.update(1 / 60)
    assert host.rps_winner == "me"
    assert rps.stage == "result"
    rps.draw(screen)
    for _ in range(600):
        rps.update(1 / 60)                        # 3 秒结果 + 5 秒参数
    assert rps.finished is True

    host.begin_round(1)
    host.finish_round(7, 9.5)
    guest.begin_round(1)
    guest.finish_round(7, None)
    host.begin_round(2)
    guest.begin_round(2)
    guest.finish_round(9, 20.0)
    host.finish_round(9, None)
    for _ in range(20):
        host.poll()
        guest.poll()
    result = ResultScene(host)
    assert result.verdict["winner"] in ("me", "peer", "draw")
    result.draw(screen)
    action = None
    for _ in range(400):
        action = result.update(1 / 60)
        if action == "back":
            break
    assert action == "back"


# 功能：划拳丢包兜底：漏收 rps_choice 时用 rps_result / round_go 补出胜负，
#      绝不能两个人都以为自己是魔女。
def check_rps_loss():
    # 场景一：只漏收 choice，靠 rps_result 补
    host, guest = setup_pair()
    host.choose_rps("rock")
    guest.choose_rps("scissors")
    host.poll()          # 收 guest 的 commit，把自己的 choice 发出去
    guest.poll()         # 收齐后判定，发 choice + rps_result
    assert guest.rps_winner == "peer"       # guest 视角：对方赢
    assert host.relay.take(("rps_choice",)) is not None
    host.poll()
    assert host.rps_winner == "me"
    assert host.side_for(1) == "player"
    assert guest.side_for(1) == "witch"

    # 场景二：choice 和 rps_result 都漏，靠 round_go 里的 winner 补
    host, guest = setup_pair()
    host.choose_rps("rock")
    guest.choose_rps("scissors")
    host.poll()
    guest.poll()
    host.relay.take(("rps_choice",))
    host.relay.take(("rps_result",))
    host.poll()
    assert host.rps_winner is None
    guest.request_round_start()
    host.poll()
    assert host.round_go == 1
    assert host.rps_winner == "me"
    assert host.side_for(1) == "player"
    assert guest.side_for(1) == "witch"

    # 场景三：choice 和第一条 result 都丢了，靠定时重发的 rps_result 补
    host, guest = setup_pair()
    host.choose_rps("rock")
    guest.choose_rps("scissors")
    host.poll()
    guest.poll()
    host.relay.take(("rps_choice",))
    host.relay.take(("rps_result",))
    assert host.rps_winner is None
    for _ in range(40):
        host.poll()
        guest.poll()
        if host.rps_winner is not None:
            break
        time.sleep(0.05)
    assert host.rps_winner == "me"
    assert guest.side_for(1) == "witch"


# 功能：划拳平局：先显示平局结算页，再退回选择，直到分出胜负。
def check_rps_draw_scene():
    import pygame

    from game.scene_net import RpsScene

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    host, guest = setup_pair()
    host.choose_rps("rock")
    guest.choose_rps("rock")
    for _ in range(20):
        host.poll()
        guest.poll()
    assert host.rps_draw and guest.rps_draw
    scene = RpsScene(host)
    scene.update(1 / 60)
    assert scene.stage == "draw", scene.stage
    scene.draw(screen)
    for _ in range(300):
        scene.update(1 / 60)
    assert scene.stage == "choose"
    assert host.rps_draw is False
    host.choose_rps("paper")
    guest.choose_rps("rock")
    for _ in range(20):
        host.poll()
        guest.poll()
        scene.update(1 / 60)
    assert host.rps_winner == "me"
    assert scene.stage == "result"
    scene.draw(screen)


# 功能：对手心跳超时先等重连，不能一次网络抖动就单方面掉回房间。
def check_member_grace():
    host, guest = setup_pair()
    host.reset_match()
    guest.reset_match()
    for _ in range(5):
        host.poll()
        guest.poll()
    host.invite(guest.my_mid)
    for _ in range(5):
        host.poll()
        guest.poll()
    guest.accept_invite(guest.incoming_invites[0]["id"])
    for _ in range(5):
        host.poll()
        guest.poll()
    assert host.phase == "settings"
    # 模拟对手心跳停了很久
    host.members[guest.my_mid]["seen"] -= 30
    host.poll()
    assert guest.my_mid not in host.members
    assert host.phase == "settings"          # 对局没有立刻取消
    assert host.match_peer == guest.my_mid
    assert host.match_peer_lost_at is not None
    # 对手重新发心跳：重新加回成员表，对局继续
    guest.relay.send(t="presence", mid=guest.my_mid, nick=guest.my_nick,
                    host=False)
    host.poll()
    assert guest.my_mid in host.members
    assert host.match_peer_lost_at is None
    assert host.phase == "settings"
    # 真正离开（leave）= 认负：对手直接进入结算
    guest.close()
    host.poll()
    assert host.phase == "result"
    assert host.verdict()["winner"] == "me"


# 功能：多人房间：成员表、广播聊天、定向邀请、对局目录、观战视角、房主接手。
def check_room_multi():
    import pygame

    from game.scene_net import RoomScene
    from game.scene_spectate import GameListScene, SpectatorScene

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    hub = LoopbackHub()
    host = NetSession.host(PROFILE_A, "LOOP", relay=hub.connect(),
                           nick="小魔女")
    first = NetSession.join(PROFILE_A, "LOOP", relay=hub.connect(),
                            nick="甲")
    second = NetSession.join(PROFILE_A, "LOOP", relay=hub.connect(),
                             nick="乙")
    for _ in range(40):
        for session in (host, first, second):
            session.poll()

    # 三个人都看到三个成员，房主唯一
    for session in (host, first, second):
        assert len(session.member_list()) == 3, session.my_nick
        assert session.host_name() == "小魔女"
    assert host.is_host() and not first.is_host() and not second.is_host()
    assert host.host_mid == second.host_mid == first.host_mid

    # 玩家状态 / 排序：自己第一，其余房主优先、再按昵称字典序
    first.set_status("playing")
    second.set_status("watching")
    for _ in range(5):
        for session in (host, first, second):
            session.poll()
    assert host.members[first.my_mid]["status"] == "playing"
    assert host.members[second.my_mid]["status"] == "watching"
    room = RoomScene(host)
    room.draw(screen)
    order = room._ordered_members()
    assert order[0]["mid"] == host.my_mid
    assert order[0].get("host") is True
    first_room = RoomScene(first)
    first_room.draw(screen)
    first_order = first_room._ordered_members()
    assert first_order[0]["mid"] == first.my_mid
    assert first_order[1]["nick"] == "小魔女"
    first.set_status("idle")
    second.set_status("idle")
    for _ in range(5):
        for session in (host, first, second):
            session.poll()

    # 聊天广播给所有人（含发送者自己的记录）
    assert host.send_chat("大家好")
    assert first.send_chat("你好")
    for _ in range(5):
        for session in (host, first, second):
            session.poll()
    assert ("小魔女", "大家好") in second.chat
    assert ("甲", "你好") in host.chat
    assert ("甲", "你好") in second.chat

    # 邀请只发给目标，其他人收不到
    first_mid = first.my_mid
    second_mid = second.my_mid
    assert host.invite(first_mid)
    for _ in range(5):
        for session in (host, first, second):
            session.poll()
    assert len(first.incoming_invites) == 1
    assert second.incoming_invites == []
    first.decline_invite(first.incoming_invites[0]["id"])
    for _ in range(5):
        for session in (host, first, second):
            session.poll()
    assert host.outgoing_invite is None
    assert "拒绝" in host.notice

    # 换个人邀请并接受：只有这两个人进设置页
    assert host.invite(second_mid)
    for _ in range(5):
        for session in (host, first, second):
            session.poll()
    invite_id = second.incoming_invites[0]["id"]
    assert second.accept_invite(invite_id)
    for _ in range(5):
        for session in (host, first, second):
            session.poll()
    assert host.phase == second.phase == "settings"
    assert first.phase == "room"
    assert host.match_id == second.match_id == invite_id

    # 双人消息不会串到第三人
    second.submit_profile(PROFILE_B)
    for _ in range(5):
        for session in (host, first, second):
            session.poll()
    host.submit_profile(PROFILE_A, start=True)
    for _ in range(5):
        for session in (host, first, second):
            session.poll()
    assert host.phase == second.phase == "rps"
    assert first.phase == "room"
    second.abort_match()
    for _ in range(5):
        for session in (host, first, second):
            session.poll()
    assert host.phase == second.phase == "room"

    # 对局目录：单人 + 双人，第三人能实时看到
    solo_id = host.begin_game("solo-1", kind="classic",
                              players=["小魔女"], roles={"solo": "小魔女"},
                              n=4, mode="single")
    host.publish_state(solo_id, "solo", {
        "kind": "classic", "n": 4, "mode": "single", "deck": 0,
        "values": [0, 1, 0, 0, 0, 0, 0, 0, 0], "first": 1, "second": None,
        "steps": 0, "elapsed": 1.0, "over": False, "message": "选牌中"})
    duel_id = "duel-1"
    host.begin_game(duel_id, kind="duel", players=["小魔女", "甲"],
                    roles={"player": "小魔女", "witch": "甲"},
                    n=4, mode="full")
    host.publish_state(duel_id, "player", {
        "kind": "duel", "n": 4, "mode": "full", "deck": 0,
        "values": [0, 1, 0, 0, 0, 0, 0, 0, 0], "first": None,
        "second": None, "steps": 0, "elapsed": 2.0, "over": False,
        "message": "选牌中"})
    for _ in range(3):
        for session in (host, first, second):
            session.poll()
    first.publish_state(duel_id, "witch", {
        "kind": "duel", "n": 4, "mode": "full", "deck": 0,
        "values": [0, 1, 2, 1, 3, 4, 2, 3, 4], "first": None,
        "second": None, "pending": 2, "candidates": [1, 3],
        "revealed": [], "phase": "witch", "steps": 0, "elapsed": 2.0,
        "over": False, "message": "魔女视角"})
    for _ in range(8):
        for session in (host, first, second):
            session.poll()
    assert len(second.active_games()) == 2
    assert second.game_state(solo_id, "solo")["values"][1] == 1
    assert second.game_state(duel_id, "player")["values"][1] == 1
    assert second.game_state(duel_id, "witch")["values"][2] == 2

    # 对局列表页 / 观战页：能画、能切视角、能点观看
    games_scene = GameListScene(second)
    games_scene.update(1 / 60)
    games_scene.draw(screen)
    rows = games_scene._row_rects(screen)
    assert len(rows) == 2
    watch = games_scene._watch_rect(screen, rows[0][1])
    action = games_scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=watch.center))
    assert action is not None and action[0] == "watch"

    # 回放分页：和进行中的对局同一个列表
    replay_module.save_replay({
        "version": 1, "id": "replay-test", "created": "2026-01-01T00:00:00",
        "kind": "classic", "n": 4, "mode": "single", "deck": 0,
        "players": ["小魔女", "魔女·休闲"], "events": [], "result": {},
        "steps": 1, "duration": 1.0,
    })
    replay_tab = games_scene._tab_rects(screen)["replay"]
    games_scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=replay_tab.center))
    assert games_scene.tab == "replay"
    games_scene.update(1 / 60)
    games_scene.draw(screen)
    rows = games_scene._row_rects(screen)
    assert len(rows) == 1
    replay_watch = games_scene._watch_rect(screen, rows[0][1])
    action = games_scene.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=replay_watch.center))
    assert action == ("replay", "replay-test")

    spectator = SpectatorScene(second, duel_id, "player")
    spectator.update(1 / 60)
    spectator.draw(screen)
    assert spectator._roles() == ["player", "witch"]
    switch = spectator._switch_rects(screen)
    assert set(switch) == {"player", "witch"}
    spectator.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=switch["witch"].center))
    assert spectator.role == "witch"
    assert spectator._witch_view()
    spectator.draw(screen)
    # 单人：只有 solo 视角，看真人玩家视角
    solo_scene = SpectatorScene(second, solo_id)
    solo_scene.update(1 / 60)
    solo_scene.draw(screen)
    assert solo_scene._view_role() == "solo"
    assert solo_scene._roles() == []

    # 双人第一回合结束：先转场，再自动切到第二回合
    host.publish_state(duel_id, "player", {
        "kind": "duel", "n": 4, "mode": "full", "deck": 0,
        "values": [0, 1, 2, 1, 3, 4, 2, 3, 4], "first": None,
        "second": None, "steps": 6, "elapsed": 30.0, "over": True,
        "message": "第一回合结束"})
    second_round_id = duel_id + "-r2"
    host.begin_game(second_round_id, kind="duel", round=2,
                    players=["小魔女", "甲"],
                    roles={"player": "甲", "witch": "小魔女"},
                    n=4, mode="full")
    host.publish_state(second_round_id, "player", {
        "kind": "duel", "n": 4, "mode": "full", "deck": 0,
        "values": [0, 0, 0, 0, 0, 0, 0, 0, 0], "first": None,
        "second": None, "steps": 0, "elapsed": 0.0, "over": False,
        "message": "第二回合"})
    for _ in range(10):
        host.poll()
        second.poll()
    transition = SpectatorScene(second, duel_id, "player")
    transition.update(0.1)
    assert transition.transitioning, "第一回合结束应进入交换角色转场"
    for _ in range(140):
        transition.update(1 / 60)
    assert transition.game_id == second_round_id
    transition.draw(screen)

    # 成员离开：房间和房主都能接手
    second.close()
    for _ in range(5):
        host.poll()
        first.poll()
    assert second.my_mid not in host.members
    assert len(host.member_list()) == 2
    # 离开房间写入聊天：动态: *** 离开了房间
    assert any(nick == "动态" and "离开了房间" in text
               for nick, text in host.chat)
    host.close()
    for _ in range(5):
        first.poll()
    assert len(first.member_list()) == 1
    assert first.is_host()



# 功能：App 级联机流程：开房 → 邀请 → 设置 → 划拳 → 双人局 → 中止 → 单人局。
def check_app_online():
    import pygame

    import game.app as app_module
    import net.session as session_module

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    hub = LoopbackHub()
    original = session_module.Relay
    session_module.Relay = lambda *args, **kwargs: hub.connect()
    try:
        app = app_module.App(screen=screen)
        app._show_lobby()
        app.lobby.nick = "小魔女"
        app._create_net_room()
        assert app.scene == "room"
        guest = session_module.NetSession.join(
            PROFILE_B, "LOOP", relay=hub.connect(), nick="猎人")
        for _ in range(30):
            app._update(1 / 60)
            guest.poll()
        assert len(app.net.member_list()) == 2
        assert app.chat.pinned is True
        app._draw()

        # 房间的“对局列表”：进行中 / 回放两个分页
        replay_module.save_replay({
            "version": 1, "id": "app-replay",
            "created": "2026-01-01T00:00:00",
            "kind": "classic", "n": 4, "mode": "single", "deck": 0,
            "players": ["小魔女", "魔女·休闲"], "events": [],
            "result": {}, "steps": 1, "duration": 1.0,
        })
        app._show_games()
        assert app.scene == "games"
        app._draw()
        replay_tab = app.games_scene._tab_rects(screen)["replay"]
        assert app.games_scene.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1,
            pos=replay_tab.center)) is None
        assert app.games_scene.tab == "replay"
        app._draw()
        # 从对局列表进回放，ESC 回到对局列表
        app._show_replay("app-replay", origin="games")
        assert app.scene == "replay"
        app._draw()
        pygame.event.post(pygame.event.Event(
            pygame.KEYDOWN, key=pygame.K_ESCAPE))
        app._process_events()
        assert app.scene == "games"
        pygame.event.post(pygame.event.Event(
            pygame.KEYDOWN, key=pygame.K_ESCAPE))
        app._process_events()
        assert app.scene == "room"

        # 房主邀请访客；访客接受后双方自动进设置页
        assert app.net.invite(guest.my_mid)
        for _ in range(5):
            app._update(1 / 60)
            guest.poll()
        assert len(guest.incoming_invites) == 1
        assert guest.accept_invite(guest.incoming_invites[0]["id"])
        for _ in range(10):
            app._update(1 / 60)
            guest.poll()
        assert app.scene == "setup" and app.setup_mode == "net"
        assert guest.phase == "settings"
        assert app.chat.pinned is False
        app._draw()

        # 访客提交参数，房主按钮变亮；房主开始后双方进入划拳
        guest.submit_profile(PROFILE_B)
        for _ in range(5):
            app._update(1 / 60)
            guest.poll()
        assert app.setup.start_enabled is True
        app._confirm_net_profile()
        assert app.scene == "rps"
        for _ in range(5):
            app._update(1 / 60)
            guest.poll()
        app.net.choose_rps("paper")
        guest.choose_rps("rock")
        for _ in range(10):
            app.rps.update(1 / 60)
            guest.poll()
        assert app.net.rps_winner == "me"
        app.rps.update(4.0)       # 结果公示 3 秒
        app.rps.update(6.0)       # 参数公示 5 秒
        assert app.rps.finished
        app._update(1 / 60)
        assert app.scene == "standard" and app.standard.net
        assert app.standard.game_id == f"{app.net.match_id}-r1"
        app._update(1 / 60)
        for _ in range(5):
            guest.poll()
        assert guest.members[app.net.my_mid]["status"] == "playing"
        assert guest.round_go == 1
        app._draw()

        # 玩家端广播的视角状态，访客能看到；观战页能画
        for _ in range(30):
            app._update(1 / 60)
            guest.poll()
        game = guest.game(app.standard.game_id)
        assert game is not None and game["kind"] == "duel"
        assert "player" in game["states"]
        from game.scene_spectate import GameListScene, SpectatorScene

        spectator = SpectatorScene(guest, app.standard.game_id, "player")
        spectator.update(1 / 60)
        spectator.draw(screen)
        games_scene = GameListScene(guest)
        games_scene.update(1 / 60)
        games_scene.draw(screen)

        # ESC 离开双人局：退出 = 认负，房主回房间，访客直接判胜
        app._leave_game()
        for _ in range(5):
            app._update(1 / 60)
            guest.poll()
        assert app.scene == "room"
        assert app.net.phase == "room"
        assert guest.phase == "result"
        assert guest.verdict()["winner"] == "me"
        guest.reset_match()
        for _ in range(3):
            guest.poll()

        # 房间里直接开经典模式（单人），对局目录里能看到
        app._show_setup("classic", online=True, start_label="开始")
        app._start_game()
        assert app.scene == "standard" and app.standard.online
        for _ in range(30):
            app._update(1 / 60)
            guest.poll()
        solos = [game for game in guest.active_games()
                 if game["kind"] == "classic"]
        assert solos, guest.active_games()
        solo_id = app.standard.game_id
        # 中途退出：这局从所有人的列表里删掉，也不会有回放
        app._leave_game()
        for _ in range(5):
            app._update(1 / 60)
            guest.poll()
        assert app.scene == "room"
        assert guest.game(solo_id) is None
        app._close_net()
    finally:
        session_module.Relay = original


# 功能：没有 paho / 连不上 broker 时，开房要给出提示而不是崩掉。
def check_offline_error():
    import pygame

    import game.app as app_module
    import net.session as session_module

    class Boom:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("联机需要 paho-mqtt")

    original = session_module.Relay
    session_module.Relay = Boom
    try:
        pygame.init()
        screen = pygame.display.set_mode((1440, 900))
        app = app_module.App(screen=screen)
        app._show_lobby()
        app._create_net_room()
        assert app.scene == "lobby", app.scene
        assert "paho-mqtt" in app.lobby.message, app.lobby.message
    finally:
        session_module.Relay = original


# 功能：聊天：收发 + 表情按钮 / 快捷键 + 输入框交互。
def check_chat():
    import pygame

    from game.chat_box import EMOJIS, ChatBox

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    hub = LoopbackHub()
    host = NetSession.host(PROFILE_A, "LOOP", relay=hub.connect(),
                           nick="小魔女")
    guest = NetSession.join(PROFILE_B, "LOOP", relay=hub.connect(),
                            nick="猎人")
    for _ in range(10):
        host.poll()
        guest.poll()

    # 发一条，对面能收到，带昵称
    assert host.send_chat("快点呀")
    assert host.send_chat("   ") is False           # 空白不发
    guest.poll()
    assert guest.chat[-1] == ("小魔女", "快点呀")
    guest.send_chat("好的")
    host.poll()
    assert host.chat[-1] == ("猎人", "好的")

    box = ChatBox(host)
    box.draw(screen)
    # 按 T 开始输入
    assert box.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_t)) is True
    assert box.active is True
    box.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="hi"))
    assert box.text == "hi"
    assert box.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_RETURN)) is True
    assert box.active is False
    assert host.chat[-1] == ("小魔女", "hi")
    guest.poll()
    assert guest.chat[-1] == ("小魔女", "hi")

    # ESC 取消不发送
    box.begin()
    box.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="nope"))
    assert box.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_ESCAPE)) is True
    assert box.active is False
    assert host.chat[-1] != ("小魔女", "nope")

    # 只有一个表情按钮：点开面板选一个占位表情发送
    box.end()
    emoji_button = box._emoji_button_rect(screen)
    assert box.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1,
        pos=emoji_button.center)) is True
    assert box.emoji_picker is True
    box.draw(screen)
    rects = box._emoji_rects(screen)
    assert len(rects) == len(EMOJIS)
    emoji_rect, emoji_text = rects[0]
    assert box.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1,
        pos=emoji_rect.center)) is True
    assert host.chat[-1] == ("小魔女", emoji_text)
    # 快捷键 E 也能打开表情面板
    assert box.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_e)) is True
    assert box.emoji_picker is True
    box.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert box.emoji_picker is False

    # 大厅形态：聊天框 / 输入框一直显示，宽度一致
    pinned = ChatBox(host, pinned=True)
    pinned.draw(screen)
    input_rect = pinned._input_rect(screen)
    panel_rect = pinned._panel_rect(screen)
    assert panel_rect.left <= input_rect.left < input_rect.right \
        <= panel_rect.right
    assert pinned.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1,
        pos=input_rect.center)) is True
    assert pinned.active is True
    pinned.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="大厅消息"))
    assert pinned.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_RETURN)) is True
    assert host.chat[-1] == ("小魔女", "大厅消息")
    pinned.draw(screen)
    # 长消息 / 长输入自动换行
    from game import metrics
    ui = metrics.for_screen(screen)
    wrapped = ChatBox._message_lines(
        "小魔女", "这是一条很长的消息" * 8, ui.font(20), ui.px(360))
    assert len(wrapped) > 1
    base_input_h = ui.px(metrics.LAYOUT["chat.input_h"])
    pinned.begin()
    pinned.handle_event(pygame.event.Event(
        pygame.TEXTINPUT, text="很长的输入内容" * 10))
    assert len(pinned._input_lines(screen)) > 1
    assert pinned._input_rect(screen).height > base_input_h
    pinned.draw(screen)
    pinned.end()

    # 聊天记录不会无限增长
    for index in range(60):
        host.send_chat(f"m{index}")
    assert len(host.chat) <= 40
    assert len(host.chat_times) == len(host.chat)
    # 不输入时旧消息会淡出：把时间调老，画一遍不能崩
    host.chat_times = [stamp - 60 for stamp in host.chat_times]
    box.draw(screen)
    # 输入态显示最近十行
    box.begin()
    assert len(host.chat[-10:]) == 10
    box.draw(screen)
    box.end()

    # 应用里：有会话就有聊天框，能画；关会话后没了
    import game.app as app_module
    import net.session as session_module

    original = session_module.Relay
    session_module.Relay = lambda *args, **kwargs: hub.connect()
    try:
        app = app_module.App(screen=screen)
        app._show_lobby()
        app.lobby.nick = "小魔女"
        app._create_net_room()
        assert app.chat is not None
        app._draw()
        app._close_net()
        assert app.chat is None
    finally:
        session_module.Relay = original


# 功能：塔罗组队：邀请 / 人机 / 准备 / 开始 / 解散 / 房间面板。
# 功能：命运组队联机：两边进同一局，操作互相同步，掉线座位由人机接管。
def check_fate_online():
    import random

    import pygame

    from modes.fate_battle.pygame.scene import FateBattleScene

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    hub = LoopbackHub()
    host = NetSession.host(PROFILE_A, "LOOP", relay=hub.connect(), nick="甲")
    guest = NetSession.join(PROFILE_A, "LOOP", relay=hub.connect(), nick="乙")

    def poll(times=6):
        for _ in range(times):
            for session in (host, guest):
                session.poll()

    poll()
    assert host.party_open("fate")
    assert host.party_invite(guest.my_mid)
    poll()
    assert guest.party_accept(guest.party_invites[0]["id"])
    poll()
    assert guest.party_ready(True)
    poll()
    info = host.party_start(options={"n": 8, "obs_time": 0.3, "bot": 2})
    assert info is not None
    poll()
    assert guest.party_start_info["game_id"] == info["game_id"]

    def make_scene(session):
        return FateBattleScene(
            n=8, players=2, seed=info["seed"], names=info["roster"],
            obs_time=0.3, online=True, seats=info["seats"],
            game_id=info["game_id"], session=session,
            my_mid=session.my_mid)

    left = make_scene(host)
    right = make_scene(guest)
    assert left.my_seat == 0 and right.my_seat == 1
    assert [player.human for player in left.game.players] == [True, True]
    assert left.game.card_values() == right.game.card_values()
    assert left.game.current == right.game.current

    rng = random.Random(0)
    for _frame in range(3000):
        for scene in (left, right):
            scene.update(1 / 30)
            scene.toasts.clear()
            scene.toast_timer = 0.0
        if left.game.over and right.game.over:
            break
        for scene in (left, right):
            if scene.phase == "over" or scene.game.over:
                continue
            player = scene.game.current_player()
            if not scene._seat_is_local(player):
                continue
            if scene.phase in ("idle", "waiting_j"):
                if scene.game.phase not in ("first", "second"):
                    continue
                playable = [position for position in range(1, 2 * scene.n + 1)
                            if scene.game.is_playable(position)]
                values = scene.game.card_values()
                if scene.game.phase == "first":
                    if len(playable) < 2:
                        continue
                    position = rng.choice(playable)
                else:
                    candidates = [position for position in playable
                                  if position != scene.first_pos]
                    if not candidates:
                        continue
                    mates = [position for position in candidates
                             if values[position] == scene.first_val]
                    position = (mates[0] if mates
                                else rng.choice(candidates))
                scene._select_card(position)
                scene._send_action("pick", pos=position)
            elif scene.phase == "placing":
                empty = [index for index, slot in enumerate(player.slots)
                         if slot is None]
                scene._choose_slot(empty[0] if empty else 0)
            elif scene.phase == "target":
                others = [other.index for other in scene.game.alive_players()
                          if other.index != scene.game.current]
                if others:
                    scene._choose_target(others[0])
        poll(1)

    assert left.game.over and right.game.over
    assert left.game.step_count == right.game.step_count
    assert left.game.card_values() == right.game.card_values()
    assert left.game.remaining() == right.game.remaining()
    assert [player.hp for player in left.game.players] == [
        player.hp for player in right.game.players]
    assert list(left.game.queue) == list(right.game.queue)

    # 掉线：把乙从成员表里去掉，甲这边到时间就把 1 号位换成人机。
    left.start_grace = 0.0
    host._remove_member(guest.my_mid, explicit=True)
    left.update(1 / 30)
    assert not left.game.players[1].human
    assert left.seats[1]["bot"] is True


# 功能：联机对局对手掉线 / 离开：画面冻结并自动回房间。
def check_connection_lost():
    import pygame

    from modes.classic.pygame.scene_standard import StandardScene
    from modes.classic.pygame.scene_witch import WitchScene

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    hub = LoopbackHub()
    host = NetSession.host(PROFILE_A, "LOOP", relay=hub.connect(), nick="A")
    guest = NetSession.join(PROFILE_A, "LOOP", relay=hub.connect(), nick="B")
    for _ in range(6):
        for session in (host, guest):
            session.poll()
    host.match_id = "demo-match"
    host.match_peer = guest.my_mid
    host.phase = "round"
    scene = StandardScene(4, obs_time=0.1, difficulty=0, seed=1,
                          net=True, session=host)
    assert scene._net_match_seen
    scene.draw(screen)
    # 对手心跳丢失（非主动退出）：超过宽限期后由场景提示断开
    host._remove_member(guest.my_mid)
    host.match_peer_lost_at = time.monotonic() - 999
    host.poll()
    scene.update(1 / 60)
    assert scene.connection_lost
    scene.draw(screen)
    scene.update(3.0)
    assert scene.exit_to_room

    # 魔女侧同样处理
    host.match_id = "demo-match"
    host.phase = "round"
    witch = WitchScene(4, reaction=1, difficulty=0, seed=1,
                       net=True, session=host)
    assert witch._net_match_seen
    host.match_id = None
    host.phase = "room"
    witch.update(1 / 60)
    assert witch.connection_lost
    witch.update(3.0)
    assert witch.exit_to_room


# 功能：竞速组队联机：两边进同一局，翻牌互相同步，分数一致。
def check_race_online():
    import random

    import pygame

    from modes.tarot_race.pygame.scene import TarotRaceScene

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    hub = LoopbackHub()
    host = NetSession.host(PROFILE_A, "LOOP", relay=hub.connect(), nick="甲")
    guest = NetSession.join(PROFILE_A, "LOOP", relay=hub.connect(), nick="乙")

    def poll(times=6):
        for _ in range(times):
            for session in (host, guest):
                session.poll()

    poll()
    assert host.party_open("race")
    assert host.party_invite(guest.my_mid)
    poll()
    assert guest.party_accept(guest.party_invites[0]["id"])
    poll()
    assert guest.party_ready(True)
    poll()
    info = host.party_start(options={"n": 8, "obs_time": 0.3, "bot": 2})
    assert info is not None
    poll()
    assert guest.party_start_info["game_id"] == info["game_id"]
    assert len(info["seats"]) == 2
    assert info["seats"][1]["mid"] == guest.my_mid

    def make_scene(session):
        scene = TarotRaceScene(
            n=8, seed=info["seed"], seats=info["seats"],
            session=session, my_mid=session.my_mid,
            game_id=info["game_id"],
            bot_tiers=[int(seat.get("tier", 2)) for seat in info["seats"]])
        scene.phase = "idle"          # 跳过命运牌展示
        return scene

    left = make_scene(host)
    right = make_scene(guest)
    assert left.my_seat == 0 and right.my_seat == 1
    assert left.game.card_values() == right.game.card_values()
    assert left.game.human_seats == [True, True]

    rng = random.Random(0)
    for _frame in range(3000):
        for scene in (left, right):
            scene.update(1 / 30)
            scene.toasts = []
            scene.toast_timer = 0.0
        if left.game.over and right.game.over:
            break
        for scene in (left, right):
            if scene.phase == "over" or scene.phase not in ("idle", "waiting_j"):
                continue
            if scene.game.over:
                continue
            if not scene._seat_is_local(scene.game.turn):
                continue
            if scene.game.phase not in ("first", "second"):
                continue
            playable = [position for position in range(1, 2 * scene.n + 1)
                        if scene.game.is_playable(position)]
            values = scene.game.card_values()
            if scene.game.phase == "first":
                if len(playable) < 2:
                    continue
                position = rng.choice(playable)
            else:
                candidates = [position for position in playable
                              if position != scene.game.first]
                if not candidates:
                    continue
                mates = [position for position in candidates
                         if values[position] == scene.game.first_value]
                position = mates[0] if mates else rng.choice(candidates)
            scene._select_card(position)
        poll(1)

    assert left.game.over and right.game.over
    assert left.game.scores == right.game.scores
    assert left.game.winner == right.game.winner
    assert left.game.step_count == right.game.step_count
    assert left.game.fate_value == right.game.fate_value
    assert left.game.claimed == right.game.claimed
    assert left.game.card_values() == right.game.card_values()
    assert max(left.game.scores) >= 4

    # 掉线：乙被移除后，甲这边 1 号位换人机
    left.start_grace = 0.0
    host._remove_member(guest.my_mid, explicit=True)
    left.update(1 / 30)
    assert left.game.human_seats[1] is False
    assert left.seats[1]["bot"] is True


def check_party_roster():
    """邀请多人后，所有队员都看到完整名单，而不是只有自己和队长。"""
    hub = LoopbackHub()
    host = NetSession.host(PROFILE_A, "LOOP", relay=hub.connect(),
                           nick="1")
    first = NetSession.join(PROFILE_A, "LOOP", relay=hub.connect(),
                            nick="2")
    second = NetSession.join(PROFILE_A, "LOOP", relay=hub.connect(),
                             nick="3")

    def poll(times=8):
        for _ in range(times):
            for session in (host, first, second):
                session.poll()

    poll()
    assert host.party_open("fate", {"assist": True})
    assert host.party_invite(first.my_mid)
    assert host.party_invite(second.my_mid)
    poll()
    assert first.party_accept(first.party_invites[0]["id"])
    assert second.party_accept(second.party_invites[0]["id"])
    poll()
    for session in (host, first, second):
        assert set(session.party_roster()) == {"1", "2", "3"}, \
            session.party_roster()
        assert session.party["assist"] is True
    # 队长切辅助记忆，所有队员一起变
    assert host.party_toggle_assist()
    poll()
    for session in (host, first, second):
        assert session.party["assist"] is False
    print("party roster: all members visible; assist synced")


def check_forfeit():
    """中途退出：双人判对手胜；竞速判对手胜；命运把退出者 HP 清零。"""
    import pygame

    from modes.fate_battle.pygame.scene import FateBattleScene
    from modes.tarot_race.pygame.scene import TarotRaceScene

    pygame.init()
    hub = LoopbackHub()
    host = NetSession.host(PROFILE_A, "LOOP", relay=hub.connect(), nick="A")
    guest = NetSession.join(PROFILE_A, "LOOP", relay=hub.connect(), nick="B")
    for _ in range(8):
        host.poll()
        guest.poll()
    seats = [{"mid": host.my_mid, "name": "A", "bot": False},
             {"mid": guest.my_mid, "name": "B", "bot": False}]
    fate = FateBattleScene(n=8, players=2, seats=seats, session=host,
                           my_mid=guest.my_mid, game_id="fq", seed=2)
    fate._handle_party_quit(0)
    assert fate.game.players[0].hp == 0
    race = TarotRaceScene(n=8, seats=seats, session=host,
                          my_mid=guest.my_mid, game_id="rq", seed=2)
    race._handle_party_quit(0)
    assert race.game.over and race.game.winner == 1
    host.match_id = "m-forfeit"
    host.match_peer = guest.my_mid
    host.phase = "round"
    guest.match_id = "m-forfeit"
    guest.match_peer = host.my_mid
    guest.phase = "round"
    assert guest.forfeit_match()
    host.poll()
    assert host.phase == "result"
    assert host.verdict()["winner"] == "me"
    print("forfeit: duel / race / fate ok")


def check_party():
    import pygame

    from game.scene_net import RoomScene
    from net.session import PARTY_LIMIT

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    hub = LoopbackHub()
    host = NetSession.host(PROFILE_A, "LOOP", relay=hub.connect(),
                           nick="小魔女")
    first = NetSession.join(PROFILE_A, "LOOP", relay=hub.connect(),
                            nick="甲")
    second = NetSession.join(PROFILE_A, "LOOP", relay=hub.connect(),
                             nick="乙")

    def poll(times=6):
        for _ in range(times):
            for session in (host, first, second):
                session.poll()

    poll()
    assert len(host.member_list()) == 3
    # 进入房间写入聊天：动态: *** 进入了房间
    assert any(nick == "动态" and "进入了房间" in text
               for nick, text in host.chat)

    def click(pos):
        return pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=pos)

    # 房主发起命运组队：面板、加人机、邀请
    room = RoomScene(host)
    room._open_party("fate")
    assert room.party_open
    assert host.party_mode() == "fate"
    assert host.party_is_host()
    assert host.party_total() == 1
    room.draw(screen)
    buttons = room._party_buttons(screen)
    room.handle_event(click(buttons["bot"].center))
    assert len(host.party["bots"]) == 1
    assert host.party_total() == 2
    room.handle_event(click(buttons["invite"].center))
    assert room.picker is True and room.picker_mode == "fate"
    rows = room._picker_rows(screen)
    assert rows[0][0]["mid"] is None          # 第一条是“加入人机”
    room.handle_event(click(rows[1][1].center))
    assert room.picker is False
    poll()
    assert len(first.party_invites) == 1
    assert first.party_invites[0]["mode"] == "fate"
    assert second.party_invites == []

    # 接受 → 进组队，但还没准备 → 不能开始
    assert first.party_accept(first.party_invites[0]["id"])
    poll()
    assert first.my_mid in host.party["members"]
    assert host.party["ready"][first.my_mid] is False
    assert host.party_is_host() is True and first.party_is_host() is False
    assert host.party_all_ready() is False
    room.draw(screen)
    buttons = room._party_buttons(screen)
    assert room.handle_event(click(buttons["action"].center)) is None
    assert "准备" in room.message

    # 队员准备 → 队长可以开始
    assert first.party_ready(True)
    poll()
    assert host.party_all_ready() is True
    assert host.party_roster() == ["小魔女", "甲", "人机1"]
    # 组队里逐个人机调难度（队长）
    room.draw(screen)
    arrows = room._party_bot_arrows(screen, 0)
    room.handle_event(click(arrows["bot_tier_0_plus"].center))
    assert host.party["bots"][0] == 3
    room.handle_event(click(arrows["bot_tier_0_minus"].center))
    assert host.party["bots"][0] == 2
    room.draw(screen)
    buttons = room._party_buttons(screen)
    action = room.handle_event(click(buttons["action"].center))
    assert isinstance(action, tuple) and action[0] == "tarot_start"
    assert action[1] == "fate"
    assert action[2] == ["小魔女", "甲", "人机1"]
    info = action[4]
    assert info["game_id"] and info["bot"] == 2 and info["n"] == 22
    assert [seat["name"] for seat in info["seats"]] == [
        "小魔女", "甲", "人机1"]
    assert info["seats"][0]["mid"] == host.my_mid
    assert info["seats"][2]["bot"] is True
    assert info["seats"][2]["tier"] == 2
    poll()
    assert first.party is None
    assert first.party_start_info["mode"] == "fate"
    assert first.party_start_info["game_id"] == info["game_id"]
    assert first.party_start_info["seats"] == info["seats"]
    assert "开始" in first.notice
    # 被邀请方的房间页把「开始」交给 App
    guest_room = RoomScene(first)
    guest_room.update(1 / 60)
    assert guest_room.pending_start is not None
    assert guest_room.pending_start["game_id"] == info["game_id"]
    host.party_close()
    assert host.party is None

    # 竞速：最多 2 个座位，人机补满后也能直接开始联机局
    room.party_open = False
    room._open_party("race")
    assert host.party_mode() == "race"
    assert host.party_add_bot(1) is True
    assert host.party_add_bot(1) is False
    assert host.party_total() == PARTY_LIMIT["race"]
    room.draw(screen)
    arrows = room._party_bot_arrows(screen, 0)
    for _ in range(3):
        room.handle_event(click(arrows["bot_tier_0_plus"].center))
    assert host.party_bot_tier(0) == 5
    room.draw(screen)
    assert host.party_bot_delta(0, 1) is False
    for _ in range(3):
        room.handle_event(click(arrows["bot_tier_0_minus"].center))
    assert host.party_bot_tier(0) == 2
    room.draw(screen)
    buttons = room._party_buttons(screen)
    action = room.handle_event(click(buttons["action"].center))
    assert isinstance(action, tuple) and action[0] == "tarot_start"
    assert action[1] == "race"
    info = action[4]
    assert info["seats"][0]["mid"] == host.my_mid
    assert info["seats"][1]["bot"] is True
    assert info["seats"][1]["tier"] == 2
    assert host.party is None

    # 拒绝邀请 / 队员离开
    host.party_open("fate")
    host.party_invite(second.my_mid)
    poll()
    assert len(second.party_invites) == 1
    second.party_decline(second.party_invites[0]["id"])
    poll()
    assert host.party["invites"] == {}
    assert "拒绝" in host.notice
    host.party_invite(second.my_mid)
    poll()
    second.party_accept(second.party_invites[0]["id"])
    poll()
    assert second.my_mid in host.party["members"]
    second.close()
    poll(12)
    assert host.party is None or second.my_mid not in host.party["members"]

    # 房间页的按钮也能进组队面板
    assert "race" in room._button_rects(screen)
    assert "fate" in room._button_rects(screen)
    rect = room._button_rects(screen)["fate"]
    assert room.handle_event(click(rect.center)) is None
    assert room.party_open and room.session.party_mode() == "fate"
    room.draw(screen)
    room.handle_event(pygame.event.Event(
        pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert room.party_open is False

    # App 层：队长开局 -> 本地命运对战（座位昵称用房间里的）
    from game.app import App
    app = App(screen=screen)
    app.net = host
    app.scene = "room"
    app._start_tarot_party("fate", ["小魔女", "甲", "人机1"], 123)
    assert app.scene == "fate_battle"
    assert [player.name for player in app.fate_battle.game.players] == [
        "小魔女", "甲", "人机1"]
    assert app.fate_battle.game.players[0].human is True
    assert app.fate_battle.game.players[1].human is False
    app._draw()
    app._start_tarot_party("race", ["小魔女"], 1)
    assert app.scene == "tarot_race"
    assert app.tarot_race.game.human_seats == [True, False]


def check_duel_invite_feedback():
    import pygame
    from game.scene_net import RoomScene

    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    hub = LoopbackHub()
    host = NetSession.host(PROFILE_A, "LOOP", relay=hub.connect(), nick="Host")
    room = RoomScene(host)
    click = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1,
        pos=room._button_rects(screen)["duel"].center)
    room.handle_event(click)
    assert room.message == "房间里还没有别人"
    guest = NetSession.join(PROFILE_B, "LOOP", relay=hub.connect(), nick="Guest")
    for _ in range(20):
        host.poll()
        guest.poll()
    room.handle_event(click)
    assert host.outgoing_invite is not None and not room.picker
    assert "Guest" in room._status_text()
    for _ in range(20):
        host.poll()
        guest.poll()
    guest.decline_invite(guest.incoming_invites[0]["id"])
    for _ in range(20):
        host.poll()
        guest.poll()
    assert host.outgoing_invite is None
    assert "拒绝" in room._status_text()
    room.handle_event(click)
    assert host.outgoing_invite is not None
    assert "等待回应" in room._status_text()
    room.handle_event(click)
    assert host.outgoing_invite is None
    assert "已取消邀请" in room._status_text()
    third = NetSession.join(PROFILE_B, "LOOP", relay=hub.connect(), nick="Third")
    for _ in range(20):
        host.poll()
        guest.poll()
        third.poll()
    room.handle_event(click)
    assert room.picker and room.picker_mode == "duel"
    rows = room._picker_rows(screen)
    assert len(rows) == 2
    room.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=rows[0][1].center))
    assert not room.picker and host.outgoing_invite is not None
    assert "等待回应" in room._status_text()
    host.cancel_invite()
    host.phase = "settings"
    room._invite_duel({"mid": guest.my_mid, "nick": "Guest"})
    assert "无法发出邀请" in room._status_text()


def check_duel_scaled_clicks():
    import pygame
    from game.app import App
    from game.chat_box import ChatBox
    from game.scene_net import RoomScene
    from game.presentation import Presentation, activate, deactivate

    pygame.init()
    try:
        for size in ((1440, 900), (960, 600), (1920, 1080)):
            window = pygame.display.set_mode(size)
            app = App(screen=window)
            presentation = Presentation(window)
            app.presentation = presentation
            app.screen = presentation.canvas
            activate(presentation)
            hub = LoopbackHub()
            host = NetSession.host(PROFILE_A, "LOOP", relay=hub.connect(), nick="Host")
            guest = NetSession.join(PROFILE_B, "LOOP", relay=hub.connect(), nick="Guest")
            for _ in range(20):
                host.poll()
                guest.poll()
            app.net = host
            app.room = RoomScene(host)
            app.chat = ChatBox(host)
            app.scene = "room"
            x, y = app.room._button_rects(presentation.canvas)["duel"].center
            point = (round(x * presentation.scale + presentation.offset[0]),
                     round(y * presentation.scale + presentation.offset[1]))
            pygame.event.clear()
            pygame.event.post(pygame.event.Event(
                pygame.MOUSEBUTTONDOWN, button=1, pos=point))
            app._process_events()
            assert host.outgoing_invite is not None, size
            deactivate()
    finally:
        deactivate()


# 功能：测试入口。
def main():
    failed = 0
    for name, check in (("relay", check_relay),
                        ("rules", check_rules),
                        ("handshake", check_handshake),
                        ("rps", check_rps),
                        ("rps_commit", check_rps_commit),
                        ("rps_draw_scene", check_rps_draw_scene),
                        ("rps_loss", check_rps_loss),
                        ("member_grace", check_member_grace),
                        ("full_match", check_full_match),
                        ("remote_waiting", check_remote_waiting),
                        ("head_draw", check_head_draw),
                        ("timeout_pick", check_timeout_pick),
                        ("scenes", check_scenes),
                        ("room_multi", check_room_multi),
                        ("duel_invite_feedback", check_duel_invite_feedback),
                        ("duel_scaled_clicks", check_duel_scaled_clicks),
                        ("connection_lost", check_connection_lost),
                        ("party", check_party),
                        ("forfeit", check_forfeit),
                        ("party_roster", check_party_roster),
                        ("fate_online", check_fate_online),
                        ("race_online", check_race_online),
                        ("chat", check_chat),
                        ("app_online", check_app_online),
                        ("offline_error", check_offline_error)):
        try:
            check()
        except AssertionError as error:
            failed += 1
            print(f"FAIL {name}: {error}")
        else:
            print(f"OK   {name}")
    try:
        Path(replay_module.PATH).unlink()
    except OSError:
        pass
    print("all passed" if failed == 0 else f"{failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
