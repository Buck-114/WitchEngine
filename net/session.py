"""多人联机房间：成员 / 聊天 / 邀请 / 对局目录 / 双人比赛 / 观战。

和旧版「两人会话」相比，这里一条 relay 通道上可以同时有任意多个成员：

* ``join`` / ``hello`` / ``presence`` / ``leave``：成员报到与心跳。每个客户端
  自己维护成员表，房主掉线后由剩下的成员里 ``mid`` 最小的接手（所有人算出来
  的结果一致，不需要服务器仲裁）；
* ``chat``：广播聊天，带昵称，显示成 ``昵称: 内容``；
* ``invite`` / ``invite_accept`` / ``invite_decline``：房内玩家互相邀请打
  双人模式，接受后双方进入原来的「设置 → 划拳 → 两回合」流程；
* ``game_start`` / ``game_state`` / ``game_end`` / ``game_abort``：进行中的
  对局目录。单机（经典 / 魔女）和双人都会把状态广播到房间，别人可以实时
  观战；双人两边各发一份视角状态（玩家视角 / 魔女视角），观战页可切换；
  中途退出的对局用 ``game_abort`` 立即从大家的列表里删掉，也不会写回放；
* ``profile`` / ``start`` / ``rps_commit`` / ``rps_choice`` / ``round_result``：
  双人比赛消息，全部带 ``to``（对手 mid）和 ``match``（这一场的 id），房间
  里其他人直接忽略。

旧版的「访客准备 → 房主前往设置」路径仍然保留（``set_ready`` /
``open_settings``），方便测试和同机调试；界面上走的是邀请流程。
"""
import time
import uuid

from net.match import (clean_profile, compare_results, merge_profiles,
                       rps_result)
from net.relay import Relay, normalize_code
from modes.tarot_race.agent.tier_catalog import MAX_RACE_AGENT_TIER

JOIN_RETRY = 1.5
JOIN_GIVEUP = 15.0
DEFAULT_NICK = "玩家"
NICK_LIMIT = 12
CHAT_LIMIT = 60
CHAT_HISTORY = 40
PRESENCE_INTERVAL = 1.2
MEMBER_TIMEOUT = 12.0
MATCH_PEER_GRACE = 15.0
GAME_KEEP = 10.0
GAME_STALE = 15.0

# 塔罗玩法组队：竞速 / 命运。
PARTY_MODES = ("race", "fate")
PARTY_NAMES = {"race": "塔罗竞速", "fate": "命运对战"}
PARTY_LIMIT = {"race": 2, "fate": 4}


# 作用：昵称规范化（去空白、限长、空的话给个默认）。
# 输入：nick 原始昵称。
# 输出：字符串。
def clean_nick(nick):
    text = "".join(char for char in str(nick or "").strip()
                   if char.isprintable() and char not in "\r\n\t")
    return text[:NICK_LIMIT] or DEFAULT_NICK


# 作用：给一局新游戏生成房间内唯一的 id。
# 输入：prefix 前缀（一般是自己的 mid）。
# 输出：字符串。
def new_game_id(prefix="game"):
    stamp = int(time.time() * 1000)
    return f"{prefix}-{stamp}-{uuid.uuid4().hex[:4]}"


# 作用：清一条聊天文本（去掉控制字符、限长、去首尾空白）。
# 输入：文本（text）、文本长度上限（limit）。
# 输出：对应操作的结果；无显式结果时为 None。
def clean_chat(text, limit=CHAT_LIMIT):
    text = "".join(char for char in str(text or "")
                   if char.isprintable() and char not in "\r\n\t")
    return text.strip()[:limit]


# 作用：定义NetSession对象及其状态。
# 输入：relay（relay）、设置档案（profile）、昵称（nick）。
# 输出：NetSession实例。
class NetSession:
    """一个多人联机房间（同一房间码下的所有玩家）。"""

    # 作用：执行__init__对应的操作。
    # 输入：relay（relay）、设置档案（profile）、昵称（nick）。
    # 输出：无（初始化对象状态）。
    def __init__(self, relay, profile, nick=DEFAULT_NICK):
        self.relay = relay
        self.code = getattr(relay, "code", "")
        self.profile = clean_profile(profile)
        self.my_nick = clean_nick(nick)
        self.my_status = "idle"           # idle / playing / watching
        self.my_mid = getattr(relay, "me", uuid.uuid4().hex[:8])
        self.role = None                  # 双人比赛里 host / guest
        self.phase = "room"               # room / settings / rps / round / done

        # 成员：mid -> {"mid", "nick", "host", "seen", "order"}
        self.members = {}
        self.host_mid = None
        self._order = 0
        self._last_presence = 0.0
        self._last_join = 0.0
        self._started = time.monotonic()

        # 旧版双人流程的兼容字段
        self.peer_present = False
        self.peer_ready = False
        self.my_ready = False
        self._ready_mids = set()
        self.peer_nick = ""
        self.profile_ready = False
        self.peer_profile = None
        self.settings = None
        self.rps_choice = None
        self.rps_commit = False
        self.peer_commit = False
        self.peer_rps = None
        self.rps_winner = None
        self.rps_draw = False
        self.last_draw = None
        self.round = 1
        self.results = {}

        # 划拳页看完后，由任一方广播「这一回合开始」，避免两边计时器不同步
        # 导致只有一个人进对局。
        self.round_go = 0
        self._round_go_count = 0
        self._round_go_sent = 0.0
        # 划拳消息的重发 / 结果确认：网络丢一条 choice 时不能两个人各当各的魔女。
        self._rps_send_at = 0.0
        self._rps_send_count = 0
        self._rps_result_sent = 0.0
        self._rps_result_count = 0

        # 当前双人比赛（只对比赛的两个人有效）
        self.match_peer = None            # 对手 mid
        self.match_peer_nick = ""
        self.match_peer_lost_at = None    # 心跳超时但还没判掉线
        self.match_id = None
        self.incoming_invites = []        # [{"from", "nick", "id", "at"}]
        self.outgoing_invite = None       # {"mid", "nick", "id", "at"}
        self.notice = ""                  # 房间页显示的一句提示

        # 塔罗玩法组队（竞速 / 命运）：只在多人房间里用。
        # party = {"mode", "host", "bots", "members", "ready", "invites",
        #          "started"}；members: mid -> {"nick"}，ready: mid -> bool。
        self.party = None
        self.party_invites = []           # 收到的组队邀请
        self.party_start_info = None      # 收到「开始」时的参数（给房间页提示）
        self.party_game = None            # 正在进行的塔罗组队对局

        # 聊天：chat 存 (昵称, 文本)，chat_times 存收到的时间（同一个下标）
        self.chat = []
        self.chat_times = []
        self._party_quits = []             # 本机待处理的组队认负
        self.forfeit_by = None

        # 进行中的对局目录：game_id -> {...}
        self.games = {}

    # ---------- 建立 ----------
    # 作用：开房（房主）。
    # 输入：profile 自己的默认偏好；code 房间码；relay 可注入（测试用回环）。
    # 输出：NetSession。
    @classmethod
    def host(cls, profile, code, relay=None, nick=DEFAULT_NICK):
        relay = relay if relay is not None else Relay(code)
        session = cls(relay, profile, nick)
        session.role = "host"
        session.phase = "room"
        session.host_mid = session.my_mid
        session.members[session.my_mid] = {
            "mid": session.my_mid, "nick": session.my_nick, "host": True,
            "status": "idle", "seen": time.monotonic(), "order": 0,
        }
        session._order = 1
        return session

    # 作用：加入房间（访客）。
    # 输入：profile 自己的默认偏好；code 房间码；relay 可注入。
    # 输出：NetSession。
    @classmethod
    def join(cls, profile, code, relay=None, nick=DEFAULT_NICK):
        relay = relay if relay is not None else Relay(normalize_code(code))
        session = cls(relay, profile, nick)
        session.role = "guest"
        session.phase = "room"
        session.members[session.my_mid] = {
            "mid": session.my_mid, "nick": session.my_nick, "host": False,
            "status": "idle", "seen": time.monotonic(), "order": 0,
        }
        session._order = 1
        session._send_join()
        return session

    # 作用：发 join（报名 + 昵称）。
    # 输入：无。
    # 输出：无（返回 None）。
    def _send_join(self):
        self.relay.send(t="join", mid=self.my_mid, nick=self.my_nick,
                        status=self.my_status)
        self._last_join = time.monotonic()

    # ---------- 成员 ----------
    # 作用：加一个成员（或刷新它的时间 / 昵称 / 房主标记）。
    # 输入：mid 成员 id；nick 昵称；host 是否声称是房主。
    # 输出：是否是第一次见到。
    def _add_member(self, mid, nick="", host=False, status=None):
        if not mid or mid == self.my_mid:
            return False
        now = time.monotonic()
        member = self.members.get(mid)
        fresh = member is None
        if fresh:
            member = {"mid": mid, "nick": clean_nick(nick), "host": False,
                      "status": "idle", "seen": now, "order": self._order}
            self._order += 1
            self.members[mid] = member
        else:
            member["seen"] = now
            if nick:
                member["nick"] = clean_nick(nick)
        if status in ("idle", "playing", "watching"):
            member["status"] = status
        if host and self.host_mid != mid:
            self.host_mid = mid
            for other in self.members.values():
                other["host"] = (other["mid"] == mid)
        if mid == self.match_peer and self.match_peer_lost_at is not None:
            self.match_peer_lost_at = None
            self.notice = f"{member['nick']} 已重新连接"
        self._refresh_peer()
        return fresh

    # 作用：删一个成员；留下的成员重新选房主。
    # 说明：心跳超时（explicit=False）先只从成员表里移除；如果正好是对手，
    #      对局先继续等重连，避免一次网络抖动就单方面掉回房间。
    # 输入：成员标识（mid）、explicit（explicit）。
    # 输出：无（返回 None）。
    def _remove_member(self, mid, explicit=False):
        if mid == self.my_mid:
            return
        member = self.members.pop(mid, None)
        if member is None:
            return
        self._ready_mids.discard(mid)
        if self.host_mid == mid:
            self._elect_host()
        if self.match_peer == mid:
            if explicit:
                if self.phase in ("settings", "rps", "round"):
                    # 中途退出 = 认负：对手直接获胜，不取消比赛。
                    self._award_forfeit(member["nick"])
                else:
                    self.notice = f"{member['nick']} 离开了房间，这一局取消"
                    self._clear_match()
            else:
                self.match_peer_lost_at = time.monotonic()
                self.notice = f"{member['nick']} 连接不稳定，等待重连…"
        for invite in list(self.incoming_invites):
            if invite["from"] == mid:
                self.incoming_invites.remove(invite)
        for invite in list(self.party_invites):
            if invite["from"] == mid:
                self.party_invites.remove(invite)
        if self.party is not None and mid in self.party["members"]:
            nick = self.party["members"].pop(mid)["nick"]
            self.party["ready"].pop(mid, None)
            if len(self.party["members"]) <= 1:
                self.party = None
                self.notice = "组队人数不足，已解散"
            else:
                self.notice = f"{nick} 离开了组队"
        if self.outgoing_invite and self.outgoing_invite["mid"] == mid:
            self.outgoing_invite = None
            self.notice = f"{member['nick']} 离开了房间"
        if explicit:
            self._queue_party_quit(mid)
            for game_id, record in list(self.games.items()):
                if record.get("owner") == mid:
                    del self.games[game_id]
        self._refresh_peer()

    # 作用：房主不在了就选一个（所有客户端算出来一样：mid 最小的）。
    # 输入：无。
    # 输出：无（返回 None）。
    def _elect_host(self):
        candidates = [self.my_mid] + [
            mid for mid in self.members if mid != self.my_mid]
        host = min(candidates)
        self.host_mid = host
        for member in self.members.values():
            member["host"] = (member["mid"] == host)

    # 作用：刷新旧版单对手字段（peer_present / peer_nick / peer_ready）。
    # 输入：无。
    # 输出：无（返回 None）。
    def _refresh_peer(self):
        peers = [mid for mid in self.members if mid != self.my_mid]
        self.peer_present = bool(peers)
        if self.match_peer and self.match_peer in self.members:
            self.match_peer_nick = self.members[self.match_peer]["nick"]
            self.peer_nick = self.match_peer_nick
        elif peers:
            first = min(peers, key=lambda mid: self.members[mid]["order"])
            self.peer_nick = self.members[first]["nick"]
            if self.match_peer is None:
                self.match_peer_nick = ""
        else:
            self.peer_nick = ""
        self.peer_ready = any(mid in self._ready_mids for mid in peers)

    # 作用：我是不是房主。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    def is_host(self):
        if self.host_mid is not None:
            return self.host_mid == self.my_mid
        return self.role == "host"

    # 作用：房主昵称。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    def host_name(self):
        if self.host_mid == self.my_mid:
            return self.my_nick
        member = self.members.get(self.host_mid)
        return member["nick"] if member else "对手"

    # 作用：成员列表（房主排第一，其余按进房顺序）。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    def member_list(self):
        members = list(self.members.values())
        members.sort(key=lambda item: (not item.get("host"), item["order"]))
        return members

    # 作用：某个成员在不在。
    # 输入：成员标识（mid）。
    # 输出：对应操作的结果；无显式结果时为 None。
    def has_member(self, mid):
        return mid in self.members

    # 作用：成员昵称（自己也能查）。
    # 输入：成员标识（mid）。
    # 输出：对应操作的结果；无显式结果时为 None。
    def nick_of(self, mid):
        if mid == self.my_mid:
            return self.my_nick
        member = self.members.get(mid)
        return member["nick"] if member else ""

    # ---------- 房间 ----------
    # 作用：更新自己的状态（空闲 / 游玩 / 观战），广播给房间。
    # 输入：status（status）。
    # 输出：无（返回 None）。
    def set_status(self, status):
        if status not in ("idle", "playing", "watching"):
            return
        if status == self.my_status:
            return
        self.my_status = status
        self.members.setdefault(self.my_mid, {})["status"] = status
        self.relay.send(t="status", mid=self.my_mid, nick=self.my_nick,
                        status=status)

    # 作用：访客切换“准备”（旧版双人捷径；界面用邀请流程）。
    # 输入：ready True / False。
    # 输出：无（返回 None）。
    def set_ready(self, ready):
        if self.phase != "room":
            return
        self.my_ready = bool(ready)
        if self.my_ready:
            self._ready_mids.add(self.my_mid)
        else:
            self._ready_mids.discard(self.my_mid)
        self.relay.send(t="ready", mid=self.my_mid, nick=self.my_nick,
                        value=self.my_ready)

    # 作用：房主点“前往设置”（旧版捷径，直接和已准备的成员开一局）。
    # 输出：布尔（是否发出去了）。
    # 输入：无。
    def open_settings(self):
        if self.phase != "room" or not self.peer_ready:
            return False
        target = None
        for mid in self.members:
            if mid != self.my_mid and mid in self._ready_mids:
                target = mid
                break
        if target is None:
            return False
        self._begin_match(target, new_game_id("m"), role="host")
        self.relay.send(t="settings", to=target, mid=self.my_mid,
                        nick=self.my_nick, match=self.match_id)
        return True

    # 作用：双方进入双人比赛状态（邀请接受 / 旧版准备都会走到这里）。
    # 输入：成员标识（mid）、match_id（match_id）、角色标识（role）。
    # 输出：无（返回 None）。
    def _begin_match(self, mid, match_id, role=None):
        self.match_peer = mid
        self.match_peer_nick = self.nick_of(mid) if mid else ""
        self.match_peer_lost_at = None
        self.match_id = match_id
        if role is not None:
            self.role = role
        self.phase = "settings"
        self.profile_ready = False
        self.peer_profile = None
        self.settings = None
        self.rps_choice = None
        self.peer_rps = None
        self.rps_commit = False
        self.peer_commit = False
        self.rps_winner = None
        self.rps_draw = False
        self.last_draw = None
        self.round = 1
        self.results = {}
        self.forfeit_by = None
        self.round_go = 0
        self._round_go_count = 0
        self._round_go_sent = 0.0
        self._rps_send_at = 0.0
        self._rps_send_count = 0
        self._rps_result_sent = 0.0
        self._rps_result_count = 0
        self._refresh_peer()

    # 作用：清掉当前比赛，回到房间（不广播；由调用方决定要不要发消息）。
    # 输入：无。
    # 输出：无（返回 None）。
    def _clear_match(self):
        # 这一场还没打完就退出 / 中止：从对局列表里删掉，不算一局。
        if self.match_id:
            for game_id in list(self.games):
                if str(game_id).startswith(str(self.match_id)):
                    del self.games[game_id]
        self.phase = "room"
        self.match_peer = None
        self.match_peer_nick = ""
        self.match_peer_lost_at = None
        self.match_id = None
        self.profile_ready = False
        self.peer_profile = None
        self.settings = None
        self.rps_choice = None
        self.peer_rps = None
        self.rps_commit = False
        self.peer_commit = False
        self.rps_winner = None
        self.rps_draw = False
        self.last_draw = None
        self.round = 1
        self.results = {}
        self.forfeit_by = None
        self.round_go = 0
        self._round_go_count = 0
        self._round_go_sent = 0.0
        self._rps_send_at = 0.0
        self._rps_send_count = 0
        self._rps_result_sent = 0.0
        self._rps_result_count = 0
        self.my_ready = False
        self._ready_mids.clear()
        self.incoming_invites = []
        self.outgoing_invite = None
        self._refresh_peer()

    # 作用：指定对手发起的邀请。
    # 输入：mid 对手 mid。
    # 输出：是否发出去。
    def invite(self, mid):
        if self.phase != "room" or mid == self.my_mid:
            return False
        if mid not in self.members:
            return False
        invite_id = new_game_id("inv")
        self.outgoing_invite = {
            "mid": mid, "nick": self.nick_of(mid), "id": invite_id,
            "at": time.monotonic(),
        }
        self.relay.send(t="invite", to=mid, mid=self.my_mid,
                        nick=self.my_nick, invite=invite_id)
        return True

    # 作用：接受某个邀请。
    # 输出：布尔（邀请不存在 / 不在房间里时 False）。
    # 输入：invite_id（invite_id）。
    def accept_invite(self, invite_id):
        if self.phase != "room":
            return False
        chosen = None
        for invite in self.incoming_invites:
            if invite["id"] == invite_id:
                chosen = invite
                break
        if chosen is None:
            return False
        if chosen["from"] not in self.members:
            self.incoming_invites.remove(chosen)
            return False
        # 同时收到好几个邀请时，接受一个，其余顺手回绝，别让人一直等。
        for invite in self.incoming_invites:
            if invite["id"] != invite_id:
                self.relay.send(t="invite_decline", to=invite["from"],
                                mid=self.my_mid, nick=self.my_nick,
                                invite=invite["id"])
        if self.outgoing_invite is not None:
            self.cancel_invite()
        self.incoming_invites = [
            invite for invite in self.incoming_invites
            if invite["id"] != invite_id]
        self._begin_match(chosen["from"], invite_id, role="guest")
        self.relay.send(t="invite_accept", to=chosen["from"],
                        mid=self.my_mid, nick=self.my_nick,
                        invite=invite_id)
        return True

    # 作用：拒绝某个邀请。
    # 输入：invite_id（invite_id）。
    # 输出：布尔结果。
    def decline_invite(self, invite_id):
        chosen = None
        for invite in self.incoming_invites:
            if invite["id"] == invite_id:
                chosen = invite
                break
        if chosen is None:
            return False
        self.incoming_invites.remove(chosen)
        self.relay.send(t="invite_decline", to=chosen["from"],
                        mid=self.my_mid, nick=self.my_nick,
                        invite=invite_id)
        return True

    # 作用：取消自己发出去的邀请。
    # 输入：无。
    # 输出：无（返回 None）。
    def cancel_invite(self):
        invite = self.outgoing_invite
        if invite is None:
            return
        self.relay.send(t="invite_decline", to=invite["mid"],
                        mid=self.my_mid, nick=self.my_nick,
                        invite=invite["id"])
        self.outgoing_invite = None

    # ---------- 塔罗玩法组队 ----------
    # 作用：发起一个组队（竞速 / 命运）。发起者就是队长，负责邀请和开始。
    # 输入：玩法或模式（mode）、构造选项（options）。
    # 输出：布尔结果。
    def party_open(self, mode, options=None):
        if self.phase != "room" or mode not in PARTY_MODES:
            return False
        if self.party is not None:
            return False
        options = dict(options or {})
        self.party = {
            "mode": mode,
            "host": self.my_mid,
            "bots": [],                # race 0..5, fate 0..3
            "bot": 2,
            "assist": bool(options.get("assist", False)),
            "members": {self.my_mid: {"nick": self.my_nick}},
            "ready": {self.my_mid: True},
            "invites": {},
            "started": False,
        }
        self.notice = f"已创建{PARTY_NAMES[mode]}组队"
        return True

    # 作用：把当前组队名单同步给所有队员（队长调用）。
    # 输入：无。
    # 输出：无（返回 None）。
    def _party_broadcast(self):
        if not self.party_is_host():
            return
        party = self.party
        payload = {
            "mode": party["mode"],
            "host": party["host"],
            "members": {mid: dict(value)
                        for mid, value in party["members"].items()},
            "ready": dict(party["ready"]),
            "bots": list(party["bots"]),
            "assist": bool(party.get("assist", False)),
        }
        for mid in list(party["members"]):
            if mid == self.my_mid:
                continue
            self.relay.send(t="party_sync", to=mid, mid=self.my_mid,
                            **payload)

    # 作用：自己是不是这个组队的队长。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    def party_is_host(self):
        return bool(self.party) and self.party["host"] == self.my_mid

    # 作用：组队模式（race / fate）；没组队返回 None。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    def party_mode(self):
        return self.party["mode"] if self.party else None

    # 作用：组队里现在一共几个座位（人 + 人机）。
    # 输入：无。
    # 输出：布尔结果。
    def party_total(self):
        if not self.party:
            return 0
        return len(self.party["members"]) + len(self.party["bots"])

    # 作用：邀请房间里的一个玩家加入组队。
    # 输入：成员标识（mid）。
    # 输出：布尔结果。
    def party_invite(self, mid):
        if not self.party_is_host() or mid in (None, self.my_mid):
            return False
        if mid not in self.members or mid in self.party["members"]:
            return False
        if len(self.party["members"]) >= PARTY_LIMIT[self.party["mode"]]:
            return False
        invite_id = new_game_id("party")
        self.party["invites"][invite_id] = mid
        self.relay.send(t="party_invite", to=mid, mid=self.my_mid,
                        nick=self.my_nick, mode=self.party["mode"],
                        invite=invite_id)
        return True

    # 作用：取消一个还没回应的组队邀请。
    # 输入：invite_id（invite_id）。
    # 输出：布尔结果。
    def party_cancel_invite(self, invite_id):
        if not self.party_is_host():
            return False
        mid = self.party["invites"].pop(invite_id, None)
        if mid is None:
            return False
        self.relay.send(t="party_decline", to=mid, mid=self.my_mid,
                        nick=self.my_nick, invite=invite_id)
        return True

    # 作用：接受一个组队邀请（自己进入对方的组队，先不准备）。
    # 输入：invite_id（invite_id）。
    # 输出：布尔结果。
    def party_accept(self, invite_id):
        if self.phase != "room":
            return False
        chosen = None
        for invite in self.party_invites:
            if invite["id"] == invite_id:
                chosen = invite
                break
        if chosen is None:
            return False
        if chosen["from"] not in self.members or self.party is not None:
            self.party_invites.remove(chosen)
            return False
        for invite in self.party_invites:
            if invite["id"] != invite_id:
                self.relay.send(t="party_decline", to=invite["from"],
                                mid=self.my_mid, nick=self.my_nick,
                                invite=invite["id"])
        self.party_invites = [invite for invite in self.party_invites
                              if invite["id"] != invite_id]
        self.party = {
            "mode": chosen["mode"],
            "host": chosen["from"],
            "bots": [],
            "bot": 2,
            "assist": False,
            "members": {chosen["from"]: {"nick": chosen["nick"]},
                        self.my_mid: {"nick": self.my_nick}},
            "ready": {chosen["from"]: True, self.my_mid: False},
            "invites": {},
            "started": False,
        }
        self.relay.send(t="party_accept", to=chosen["from"],
                        mid=self.my_mid, nick=self.my_nick,
                        mode=chosen["mode"], invite=invite_id)
        self.notice = (f"已加入 {chosen['nick']} 的"
                       f"{PARTY_NAMES[chosen['mode']]}组队")
        return True

    # 作用：拒绝组队邀请。
    # 输入：invite_id（invite_id）。
    # 输出：布尔结果。
    def party_decline(self, invite_id):
        chosen = None
        for invite in self.party_invites:
            if invite["id"] == invite_id:
                chosen = invite
                break
        if chosen is None:
            return False
        self.party_invites.remove(chosen)
        self.relay.send(t="party_decline", to=chosen["from"],
                        mid=self.my_mid, nick=self.my_nick,
                        invite=invite_id)
        return True

    # 作用：队员切换准备状态。
    # 输入：value（value）。
    # 输出：布尔结果。
    def party_ready(self, value=True):
        if not self.party or self.party_is_host():
            return False
        target = self.party["host"]
        self.party["ready"][self.my_mid] = bool(value)
        self.relay.send(t="party_ready", to=target, mid=self.my_mid,
                        nick=self.my_nick, mode=self.party["mode"],
                        value=bool(value))
        return True

    # 作用：队长加 / 减人机座位（新加的人机默认困难）。
    # 输入：delta（delta）。
    # 输出：布尔结果。
    def party_add_bot(self, delta=1):
        if not self.party_is_host():
            return False
        mode = self.party["mode"]
        limit = PARTY_LIMIT[mode]
        bots = list(self.party["bots"])
        if delta > 0:
            for _ in range(int(delta)):
                if len(self.party["members"]) + len(bots) >= limit:
                    return False
                bots.append(2)
        elif delta < 0:
            for _ in range(-int(delta)):
                if not bots:
                    return False
                bots.pop()
        else:
            return False
        self.party["bots"] = bots
        self._party_broadcast()
        return True

    # 作用：第 index 个人机的难度 / 调整（队长）。
    # 输入：index（index）。
    # 输出：对应操作的结果；无显式结果时为 None。
    def party_bot_tier(self, index=0):
        if not self.party:
            return 2
        bots = self.party.get("bots", [])
        if 0 <= int(index) < len(bots):
            maximum = (MAX_RACE_AGENT_TIER
                       if self.party.get("mode") == "race" else 3)
            return max(0, min(maximum, int(bots[int(index)])))
        return 2

    # 作用：调整电脑玩家难度档位。
    # 输入：index（index）、delta（delta）。
    # 输出：布尔结果。
    def party_bot_delta(self, index, delta):
        if not self.party_is_host():
            return False
        index = int(index)
        bots = self.party.get("bots", [])
        if not 0 <= index < len(bots):
            return False
        maximum = (MAX_RACE_AGENT_TIER
                   if self.party.get("mode") == "race" else 3)
        tier = max(0, min(maximum, int(bots[index]) + int(delta)))
        if tier == bots[index]:
            return False
        bots[index] = tier
        self._party_broadcast()
        return True

    # 作用：所有人都准备好了吗（人机默认算准备好）。
    # 输入：无。
    # 输出：布尔结果。
    def party_all_ready(self):
        if not self.party:
            return False
        if self.party_total() < 2:
            return False
        return all(self.party["ready"].get(mid, False)
                   for mid in self.party["members"])

    # 作用：队长的座位名单：自己第一，其余按进队顺序，最后是人机。
    # 输入：无。
    # 输出：列表或 None，依执行分支而定。
    def party_roster(self):
        if not self.party:
            return []
        host = self.party["host"]
        members = self.party["members"]
        order = [host] + [mid for mid in members if mid != host]
        names = [members[mid]["nick"] for mid in order if mid in members]
        names += [f"人机{index + 1}"
                  for index in range(len(self.party["bots"]))]
        return names

    # 作用：队长开关组队局的辅助记忆。
    # 输入：无。
    # 输出：布尔结果。
    def party_toggle_assist(self):
        if not self.party_is_host():
            return False
        self.party["assist"] = not bool(self.party.get("assist"))
        self._party_broadcast()
        return True

    # 作用：队长开始游戏（所有人准备好之后）。
    # 输入：options 本玩法的设置（n / obs_time / assist 等，可选）。
    # 输出：{"mode", "roster", "seed", "seats", "game_id", "bot", "n",
    #       "obs_time"}；条件不满足返回 None。
    def party_start(self, options=None):
        if not self.party_is_host() or not self.party_all_ready():
            return None
        options = dict(options or {})
        roster = self.party_roster()
        seed = (int(time.time() * 1000) // 10) % 1000000
        # 座位：真人按进队顺序，人机补在后面；带 mid 供联机同步。
        host = self.party["host"]
        members = self.party["members"]
        order = [host] + [mid for mid in members if mid != host]
        seats = [{"mid": mid, "name": members[mid]["nick"], "bot": False}
                 for mid in order if mid in members]
        seats += [{"mid": None, "name": f"人机{index + 1}", "bot": True,
                   "tier": int(tier)}
                  for index, tier in enumerate(self.party["bots"])]
        info = {
            "mode": self.party["mode"],
            "roster": roster,
            "seed": seed,
            "seats": seats,
            "game_id": new_game_id("fate"),
            "bot": self.party_bot_tier(0),
            "n": int(options.get("n", 22)),
            "obs_time": float(options.get("obs_time", 2.0)),
            "assist": bool(self.party.get("assist",
                                          options.get("assist", False))),
        }
        self.party["started"] = True
        self.party_game = dict(info)
        for mid in list(self.party["members"]):
            if mid == self.my_mid:
                continue
            self.relay.send(t="party_start", to=mid, mid=self.my_mid, **info)
        # 开局后大厅组队解散（对局本身靠 party_game 继续同步）。
        self.party = None
        return dict(info)

    # 作用：退出 / 解散组队。
    # 输入：无。
    # 输出：无（返回 None）。
    def party_close(self):
        party = self.party
        if party is None:
            return
        if self.party_is_host():
            for mid in list(party["members"]):
                if mid != self.my_mid:
                    self.relay.send(t="party_close", to=mid,
                                    mid=self.my_mid, mode=party["mode"])
            self.notice = f"已解散{PARTY_NAMES[party['mode']]}组队"
        else:
            self.relay.send(t="party_leave", to=party["host"],
                            mid=self.my_mid, nick=self.my_nick,
                            mode=party["mode"])
            self.notice = "已退出组队"
        self.party = None

    # 作用：把本局的一个操作广播给组队里的其他真人座位。
    # 输入：seat 操作者的座位号；kind pick / skill / slot / target；payload 细节。
    # 输出：布尔结果。
    def party_send_action(self, seat, kind, **payload):
        game = self.party_game
        if not game:
            return False
        for target in game.get("seats", []):
            mid = target.get("mid")
            if not mid or target.get("bot") or mid == self.my_mid:
                continue
            self.relay.send(t="party_action", to=mid, mid=self.my_mid,
                            game=game.get("game_id"), seat=int(seat),
                            kind=kind, **payload)
        return True

    # 作用：取本局收到的远端操作。
    # 输入：无。
    # 输出：列表或 None，依执行分支而定。
    def party_take_actions(self):
        game = self.party_game
        if not game:
            return []
        actions = []
        while True:
            message = self.relay.take(("party_action",))
            if message is None:
                break
            if message.get("game") != game.get("game_id"):
                continue
            if not self._mine(message):
                continue
            actions.append(message)
        return actions

    # ---------- 双人参数 ----------
    # 作用：设置页确认自己的参数。
    # 说明：访客只是提交（等房主开始）；房主这边等同“进入游戏”，会顺便发
    #      start。两边都按“自己已确认 + 对方参数已到”合并。
    # 输入：profile 偏好；start 房主是否同时开始。
    # 输出：无（返回 None）。
    def submit_profile(self, profile, start=False):
        self.profile = clean_profile(profile)
        self.profile_ready = True
        self._send_match(t="profile", profile=self.profile)
        if start:
            self._send_match(t="start")
            self.phase = "rps"
        self._try_merge()

    # 作用：两边参数都到了就合并。
    # 输入：无。
    # 输出：布尔结果。
    def _try_merge(self):
        if not (self.profile_ready and self.peer_profile is not None):
            return False
        self.settings = merge_profiles(
            self.profile, self.peer_profile, "first")
        return True

    # ---------- 轮询 ----------
    # 作用：每帧推进；状态有变化返回 True。
    # 输入：无。
    # 输出：布尔结果。
    def poll(self):
        if self.phase == "done":
            return False
        changed = False
        changed |= self._poll_members()
        changed |= self._poll_invites()
        changed |= self._poll_party()
        changed |= self._poll_room()
        changed |= self._poll_settings()
        changed |= self._poll_round_go()
        changed |= self._poll_rps_result()
        if self.phase == "rps":
            changed |= self._poll_rps()
        self._poll_chat()
        changed |= self._poll_games()
        self._poll_results()
        self._pump_rps()
        self._pump_round_go()
        self._check_timeouts()
        return changed

    # 作用：成员报到 / 心跳 / 掉线清理。
    # 输入：无。
    # 输出：无（更新状态或发送消息）。
    def _poll_members(self):
        changed = False
        while True:
            message = self.relay.take(("join",))
            if message is None:
                break
            mid = message.get("mid") or message.get("from")
            if mid and mid != self.my_mid:
                if self._add_member(mid, message.get("nick"),
                                    status=message.get("status")):
                    changed = True
                    nick = self.members.get(mid, {}).get("nick", "")
                    if nick:
                        self._append_chat("动态", f"{nick} 进入了房间")
                # 新成员报到：回一个 hello（带上自己的昵称和房主身份）
                self.relay.send(t="hello", to=mid, mid=self.my_mid,
                                nick=self.my_nick, status=self.my_status,
                                host=self.is_host())
        while True:
            message = self.relay.take(("hello",))
            if message is None:
                break
            mid = message.get("mid") or message.get("from")
            if not mid or mid == self.my_mid or not self._mine(message):
                continue
            if self._add_member(mid, message.get("nick"),
                                bool(message.get("host")),
                                message.get("status")):
                changed = True
        while True:
            message = self.relay.take(("presence",))
            if message is None:
                break
            mid = message.get("mid") or message.get("from")
            if not mid or mid == self.my_mid:
                continue
            if self._add_member(mid, message.get("nick"),
                                bool(message.get("host")),
                                message.get("status")):
                changed = True
        while True:
            message = self.relay.take(("status",))
            if message is None:
                break
            mid = message.get("mid") or message.get("from")
            status = message.get("status")
            if mid in self.members and status in ("idle", "playing",
                                                  "watching"):
                self.members[mid]["status"] = status
                self.members[mid]["seen"] = time.monotonic()
                changed = True
        while True:
            message = self.relay.take(("leave",))
            if message is None:
                break
            mid = message.get("mid") or message.get("from")
            if mid and mid != self.my_mid and mid in self.members:
                nick = self.members[mid].get("nick", "")
                self._remove_member(mid, explicit=True)
                if nick:
                    self._append_chat("动态", f"{nick} 离开了房间")
                changed = True
        while True:
            message = self.relay.take(("ready",))
            if message is None:
                break
            mid = message.get("mid") or message.get("from")
            if not mid or mid == self.my_mid:
                continue
            if message.get("value"):
                self._ready_mids.add(mid)
            else:
                self._ready_mids.discard(mid)
            changed = True
        now = time.monotonic()
        for mid, member in list(self.members.items()):
            if mid == self.my_mid:
                continue
            if now - member["seen"] > MEMBER_TIMEOUT:
                self._remove_member(mid)
                changed = True
        if (self.role == "guest" and len(self.members) <= 1
                and now - self._started < JOIN_GIVEUP
                and now - self._last_join > JOIN_RETRY):
            self._send_join()
        if now - self._last_presence >= PRESENCE_INTERVAL:
            self.relay.send(t="presence", mid=self.my_mid,
                            nick=self.my_nick, status=self.my_status,
                            host=self.is_host())
            self._last_presence = now
        self._refresh_peer()
        return changed

    # 作用：房间阶段的握手 / 旧版 settings 消息。
    # 输入：无。
    # 输出：无（更新状态或发送消息）。
    def _poll_room(self):
        changed = False
        while True:
            message = self.relay.take(("settings",))
            if message is None:
                break
            if not self._mine(message) or self.phase != "room":
                continue
            mid = message.get("mid") or message.get("from")
            if not mid:
                continue
            match_id = message.get("match") or new_game_id("m")
            self._begin_match(mid, match_id, role="guest")
            changed = True
        return changed

    # 作用：处理带 to / match 的双人消息（不是给我的就丢掉）。
    # 输入：types（types）。
    # 输出：对应操作的结果；无显式结果时为 None。
    def _take_mine(self, types):
        while True:
            message = self.relay.take(types)
            if message is None:
                return None
            if self._mine(message):
                return message

    # 作用：这条消息是不是发给我的 / 是不是这一场的。
    # 输入：消息（message）。
    # 输出：布尔结果。
    def _mine(self, message):
        target = message.get("to")
        if target and target != self.my_mid:
            return False
        match = message.get("match")
        if match and self.match_id and match != self.match_id:
            return False
        return True

    # 作用：给对手发一条双人消息（自动带 to / match / mid / nick）。
    # 输入：**payload（**payload）。
    # 输出：无（返回 None）。
    def _send_match(self, **payload):
        if self.match_peer is None:
            return
        payload["to"] = self.match_peer
        if self.match_id:
            payload["match"] = self.match_id
        payload["mid"] = self.my_mid
        payload["nick"] = self.my_nick
        self.relay.send(**payload)

    # 作用：设置阶段的参数 / 开始。
    # 输入：无。
    # 输出：无（更新状态或发送消息）。
    def _poll_settings(self):
        changed = False
        while True:
            message = self._take_mine(("profile",))
            if message is None:
                break
            if self.peer_profile is None:
                self.peer_profile = clean_profile(message.get("profile"))
                changed = True
        self._try_merge()
        while True:
            message = self._take_mine(("start",))
            if message is None:
                break
            if self.phase == "settings":
                self.phase = "rps"
                self.rps_choice = None
                self.peer_rps = None
                self.rps_commit = False
                self.peer_commit = False
                changed = True
        return changed

    # 作用：收邀请 / 接受 / 拒绝 / 比赛取消。
    # 输入：无。
    # 输出：无（更新状态或发送消息）。
    def _poll_invites(self):
        changed = False
        while True:
            message = self._take_mine(("invite",))
            if message is None:
                break
            if self.phase != "room":
                continue
            mid = message.get("mid") or message.get("from")
            invite_id = message.get("invite")
            if not mid or not invite_id:
                continue
            if any(invite["id"] == invite_id
                   for invite in self.incoming_invites):
                continue
            self.incoming_invites.append({
                "from": mid,
                "nick": clean_nick(message.get("nick")),
                "id": invite_id,
                "at": time.monotonic(),
            })
            changed = True
        while True:
            message = self._take_mine(("invite_accept",))
            if message is None:
                break
            invite_id = message.get("invite")
            mid = message.get("mid") or message.get("from")
            if (self.outgoing_invite
                    and self.outgoing_invite["id"] == invite_id
                    and self.phase == "room"):
                if mid in self.members:
                    self._begin_match(mid, invite_id, role="host")
                else:
                    self.notice = f"{self.outgoing_invite['nick']} 已经离开"
                self.outgoing_invite = None
                changed = True
        while True:
            message = self._take_mine(("invite_decline",))
            if message is None:
                break
            invite_id = message.get("invite")
            if (self.outgoing_invite
                    and self.outgoing_invite["id"] == invite_id):
                self.notice = f"{self.outgoing_invite['nick']} 拒绝了邀请"
                self.outgoing_invite = None
                changed = True
        while True:
            message = self._take_mine(("match_forfeit",))
            if message is None:
                break
            if (self.match_peer is not None
                    and message.get("match") == self.match_id
                    and self.phase in ("settings", "rps", "round")):
                nick = clean_nick(message.get("nick"))
                self._award_forfeit(nick)
                changed = True
        while True:
            message = self._take_mine(("match_abort",))
            if message is None:
                break
            if self.match_peer is not None:
                self.notice = f"{self.peer_name()} 离开了这一局"
                self._clear_match()
                changed = True
        return changed

    # 作用：组队邀请 / 接受 / 准备 / 开始 / 解散。
    # 输入：无。
    # 输出：无（更新状态或发送消息）。
    def _poll_party(self):
        changed = False
        while True:
            message = self._take_mine(("party_invite",))
            if message is None:
                break
            if self.phase != "room" or self.party is not None:
                continue
            mid = message.get("mid") or message.get("from")
            invite_id = message.get("invite")
            mode = message.get("mode")
            if not mid or not invite_id or mode not in PARTY_MODES:
                continue
            if any(invite["id"] == invite_id
                   for invite in self.party_invites):
                continue
            self.party_invites.append({
                "from": mid,
                "nick": clean_nick(message.get("nick")),
                "id": invite_id,
                "mode": mode,
                "at": time.monotonic(),
            })
            changed = True
        while True:
            message = self._take_mine(("party_accept",))
            if message is None:
                break
            invite_id = message.get("invite")
            mid = message.get("mid") or message.get("from")
            if not self.party_is_host():
                continue
            if self.party["invites"].pop(invite_id, None) != mid:
                continue
            if mid in self.members:
                self.party["members"][mid] = {
                    "nick": self.members[mid]["nick"]}
                self.party["ready"][mid] = False
                self.notice = (f"{self.members[mid]['nick']} 加入了"
                               f"{PARTY_NAMES[self.party['mode']]}组队")
                self._party_broadcast()
            changed = True
        while True:
            message = self._take_mine(("party_decline",))
            if message is None:
                break
            invite_id = message.get("invite")
            if not self.party_is_host():
                continue
            mid = self.party["invites"].pop(invite_id, None)
            if mid is not None:
                self.notice = f"{self.nick_of(mid)} 拒绝了组队邀请"
                changed = True
        while True:
            message = self._take_mine(("party_ready",))
            if message is None:
                break
            mid = message.get("mid") or message.get("from")
            if not self.party_is_host() or mid not in self.party["members"]:
                continue
            self.party["ready"][mid] = bool(message.get("value"))
            self._party_broadcast()
            changed = True
        while True:
            message = self._take_mine(("party_sync",))
            if message is None:
                break
            if self.party is None or self.party_is_host():
                continue
            if message.get("mid") != self.party["host"]:
                continue
            mode = message.get("mode")
            if mode not in PARTY_MODES:
                continue
            self.party["mode"] = mode
            self.party["host"] = message.get("host") or self.party["host"]
            self.party["members"] = {
                mid: dict(value)
                for mid, value in (message.get("members") or {}).items()}
            self.party["ready"] = dict(message.get("ready") or {})
            maximum = MAX_RACE_AGENT_TIER if mode == "race" else 3
            self.party["bots"] = [max(0, min(maximum, int(tier))) for tier in
                                  (message.get("bots") or [])]
            self.party["assist"] = bool(message.get("assist"))
            changed = True
        while True:
            message = self._take_mine(("party_start",))
            if message is None:
                break
            if not self.party or self.party_is_host():
                continue
            self.party_start_info = {
                "mode": message.get("mode"),
                "roster": list(message.get("roster") or []),
                "seed": int(message.get("seed") or 0),
                "seats": [dict(seat) for seat in
                          (message.get("seats") or [])],
                "game_id": message.get("game_id"),
                "bot": int(message.get("bot") or 2),
                "n": int(message.get("n") or 22),
                "obs_time": float(message.get("obs_time") or 2.0),
                "assist": bool(message.get("assist")),
            }
            self.party_game = dict(self.party_start_info)
            self.notice = (f"房主开始了"
                           f"{PARTY_NAMES.get(message.get('mode'), '')}对局")
            self.party = None
            changed = True
        while True:
            message = self._take_mine(("party_close",))
            if message is None:
                break
            if self.party is not None and not self.party_is_host():
                self.party = None
                self.notice = "组队已解散"
                changed = True
        while True:
            message = self._take_mine(("party_leave",))
            if message is None:
                break
            mid = message.get("mid") or message.get("from")
            if not self.party_is_host() or mid not in self.party["members"]:
                continue
            nick = self.party["members"].pop(mid)["nick"]
            self.party["ready"].pop(mid, None)
            self.notice = f"{nick} 退出了组队"
            if len(self.party["members"]) <= 1:
                self.party = None
                self.notice = "组队人数不足，已解散"
            else:
                self._party_broadcast()
            changed = True
        return changed

    # 作用：收集回合结果（当玩家那一方发的）。
    # 输入：无。
    # 输出：无（返回 None）。
    def _poll_results(self):
        message = self._take_mine(("round_result",))
        if message is None:
            return
        number = int(message.get("round") or 0)
        if number not in (1, 2):
            return
        self.results[number] = {
            "turns": int(message.get("turns") or 0),
            "time": float(message.get("time") or 0.0),
        }

    # 作用：处理失联成员和过期邀请。
    # 输入：无。
    # 输出：无（返回 None）。
    def _check_timeouts(self):
        now = time.monotonic()
        if (self.match_peer_lost_at is not None
                and now - self.match_peer_lost_at > MATCH_PEER_GRACE):
            self.notice = f"{self.peer_name()} 长时间没有响应，这一局取消"
            self._clear_match()
        for invite in list(self.incoming_invites):
            if now - invite["at"] > 60.0:
                self.incoming_invites.remove(invite)
        if (self.outgoing_invite
                and now - self.outgoing_invite["at"] > 60.0):
            self.outgoing_invite = None
        for invite in list(self.party_invites):
            if now - invite["at"] > 60.0:
                self.party_invites.remove(invite)

    # ---------- 聊天 ----------
    # 作用：发一条聊天（广播给房间里的所有人）。
    # 输入：text 内容。
    # 输出：是否发出去了。
    def send_chat(self, text):
        text = clean_chat(text)
        if not text:
            return False
        self._append_chat(self.my_nick, text)
        self.relay.send(t="chat", mid=self.my_mid, nick=self.my_nick,
                        text=text)
        return True

    # 作用：收聊天。
    # 输入：无。
    # 输出：无（返回 None）。
    def _poll_chat(self):
        while True:
            message = self.relay.take(("chat",))
            if message is None:
                break
            text = clean_chat(message.get("text"))
            if not text:
                continue
            mid = message.get("mid") or message.get("from")
            if message.get("nick"):
                nick = clean_nick(message.get("nick"))
            else:
                nick = self.nick_of(mid) or "玩家"
            self._append_chat(nick, text)

    # 作用：记一条聊天（昵称 + 文本 + 本地时间）。
    # 输入：昵称（nick）、文本（text）。
    # 输出：无（返回 None）。
    def _append_chat(self, nick, text):
        self.chat.append((nick, text))
        self.chat_times.append(time.monotonic())
        if len(self.chat) > CHAT_HISTORY:
            del self.chat[:-CHAT_HISTORY]
            del self.chat_times[:-CHAT_HISTORY]

    # ---------- 对局目录 ----------
    # 作用：开始一局并广播到房间。
    # 输入：game_id 对局 id；kind classic / witch / duel；其它元数据。
    # 输出：对局 id。
    def begin_game(self, game_id, kind="classic", **meta):
        record = {
            "id": game_id,
            "kind": kind,
            "owner": meta.get("owner", self.my_mid),
            "owner_nick": meta.get("owner_nick", self.my_nick),
            "players": list(meta.get("players") or [self.my_nick]),
            "roles": dict(meta.get("roles") or {"solo": self.my_nick}),
            "n": int(meta.get("n", 4)),
            "mode": meta.get("mode", "single"),
            "deck": int(meta.get("deck", 0)),
            "round": int(meta.get("round", 0)),
            "started": time.monotonic(),
            "updated": time.monotonic(),
            "status": "playing",
            "states": {},
        }
        self.games[game_id] = record
        self.relay.send(t="game_start", id=game_id, kind=kind,
                        owner=record["owner"], nick=record["owner_nick"],
                        players=record["players"], roles=record["roles"],
                        n=record["n"], mode=record["mode"],
                        deck=record["deck"], round=record["round"])
        return game_id

    # 作用：广播一帧对局状态（只由对局参与者调用）。
    # 输入：game_id 对局 id；role player / witch / solo；state 状态 dict。
    # 输出：无（返回 None）。
    def publish_state(self, game_id, role, state):
        record = self.games.get(game_id)
        if record is None:
            # 还没收到 game_start（或本地刚接手）：按状态里的元数据补一条。
            record = {
                "id": game_id,
                "kind": state.get("kind", "classic"),
                "owner": self.my_mid,
                "owner_nick": self.my_nick,
                "players": [self.my_nick],
                "roles": {role: self.my_nick},
                "n": int(state.get("n", 4)),
                "mode": state.get("mode", "single"),
                "deck": int(state.get("deck", 0)),
                "round": int(state.get("round", 0)),
                "started": time.monotonic(),
                "updated": time.monotonic(),
                "status": "playing",
                "states": {},
            }
            self.games[game_id] = record
        record["states"][role] = state
        record["updated"] = time.monotonic()
        if state.get("over"):
            record["status"] = "over"
        # 把对局元数据一起带上：中途进房的人只收到 game_state 也能补出列表项。
        self.relay.send(t="game_state", id=game_id, role=role, state=state,
                        kind=record["kind"], n=record["n"],
                        mode=record["mode"], deck=record["deck"],
                        round=record["round"],
                        owner=record["owner"],
                        owner_nick=record["owner_nick"],
                        players=record["players"], roles=record["roles"],
                        nick=self.my_nick)

    # 作用：对局结束。
    # 输入：对局标识（game_id）。
    # 输出：无（返回 None）。
    def end_game(self, game_id):
        record = self.games.get(game_id)
        if record is None:
            return
        record["status"] = "over"
        record["updated"] = time.monotonic()
        self.relay.send(t="game_end", id=game_id)

    # 作用：中途退出：直接从所有客户端的对局列表里删掉（不计入回放）。
    # 输入：对局标识（game_id）。
    # 输出：无（返回 None）。
    def abandon_game(self, game_id):
        record = self.games.pop(game_id, None)
        if record is None:
            return
        self.relay.send(t="game_abort", id=game_id)

    # 作用：收对局目录消息。
    # 输入：无。
    # 输出：无（更新状态或发送消息）。
    def _poll_games(self):
        changed = False
        while True:
            message = self.relay.take(("game_start",))
            if message is None:
                break
            game_id = message.get("id")
            if not game_id:
                continue
            record = self.games.get(game_id)
            if record is None:
                record = {
                    "id": game_id,
                    "kind": message.get("kind", "classic"),
                    "owner": message.get("owner", ""),
                    "owner_nick": clean_nick(message.get("nick")),
                    "players": list(message.get("players") or []),
                    "roles": dict(message.get("roles") or {}),
                    "n": int(message.get("n", 4)),
                    "mode": message.get("mode", "single"),
                    "deck": int(message.get("deck", 0)),
                    "round": int(message.get("round", 0)),
                    "started": time.monotonic(),
                    "updated": time.monotonic(),
                    "status": "playing",
                    "states": {},
                }
                self.games[game_id] = record
                changed = True
            else:
                record["kind"] = message.get("kind", record["kind"])
                record["n"] = int(message.get("n", record["n"]))
                record["mode"] = message.get("mode", record["mode"])
                record["deck"] = int(message.get("deck", record["deck"]))
                record["round"] = int(message.get("round", record["round"]))
                if message.get("roles"):
                    record["roles"] = dict(message["roles"])
        while True:
            message = self.relay.take(("game_state",))
            if message is None:
                break
            game_id = message.get("id")
            if not game_id:
                continue
            record = self.games.get(game_id)
            if record is None:
                # 中途进房：只收到 game_state，也能补出一条对局记录。
                record = {
                    "id": game_id,
                    "kind": message.get("kind", "classic"),
                    "owner": message.get("owner", ""),
                    "owner_nick": clean_nick(message.get("owner_nick")
                                             or message.get("nick")),
                    "players": list(message.get("players") or []),
                    "roles": dict(message.get("roles") or {}),
                    "n": int(message.get("n", 4)),
                    "mode": message.get("mode", "single"),
                    "deck": int(message.get("deck", 0)),
                    "round": int(message.get("round", 0)),
                    "started": time.monotonic(),
                    "updated": time.monotonic(),
                    "status": "playing",
                    "states": {},
                }
                self.games[game_id] = record
                changed = True
            role = message.get("role", "solo")
            state = message.get("state")
            if isinstance(state, dict):
                record["states"][role] = state
                record["updated"] = time.monotonic()
                if state.get("over"):
                    record["status"] = "over"
        while True:
            message = self.relay.take(("game_end",))
            if message is None:
                break
            record = self.games.get(message.get("id"))
            if record is not None:
                record["status"] = "over"
                record["updated"] = time.monotonic()
        while True:
            message = self.relay.take(("game_abort",))
            if message is None:
                break
            if self.games.pop(message.get("id"), None) is not None:
                changed = True
        now = time.monotonic()
        for game_id, record in list(self.games.items()):
            idle = now - record["updated"]
            if ((record["status"] == "over" and idle > GAME_KEEP)
                    or idle > GAME_STALE):
                del self.games[game_id]
                changed = True
        return changed

    # 作用：房间里的对局列表（新的在前）。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    def active_games(self):
        games = list(self.games.values())
        games.sort(key=lambda record: record["started"], reverse=True)
        return games

    # 作用：取一局。
    # 输入：对局标识（game_id）。
    # 输出：对应操作的结果；无显式结果时为 None。
    def game(self, game_id):
        return self.games.get(game_id)

    # 作用：一局里某个视角的最新状态。
    # 输入：对局标识（game_id）、角色标识（role）。
    # 输出：对应操作的结果；无显式结果时为 None。
    def game_state(self, game_id, role=None):
        record = self.games.get(game_id)
        if record is None:
            return None
        states = record.get("states") or {}
        if role is not None:
            return states.get(role)
        for key in ("solo", "player", "witch"):
            if key in states:
                return states[key]
        return None

    # ---------- 划拳（承诺 / 揭示） ----------
    # 作用：广播“这一回合开始”（双方各自到点会各发一次，重复无副作用）。
    # 输入：无。
    # 输出：无（返回 None）。
    def request_round_start(self):
        if self.match_peer is None or self.rps_winner is None:
            return
        self.round_go = self.round
        self._round_go_count = 0
        self._round_go_sent = 0.0
        self._send_round_go()

    # 作用：广播回合开始信号。
    # 输入：无。
    # 输出：无（返回 None）。
    def _send_round_go(self):
        # 带上自己这边的划拳结果：对方即使漏收了 rps_choice，也能按同一个
        # 先后手进对局，不会两个人都以为自己是魔女。
        self._send_match(t="round_go", round=self.round,
                         winner=self.rps_winner,
                         mine=self.rps_choice,
                         theirs=self.peer_rps)
        self._round_go_count += 1
        self._round_go_sent = time.monotonic()

    # 作用：收到对方“回合开始”。划拳页计时器慢的一边会被这里直接拉进对局。
    # 输入：无。
    # 输出：无（更新状态或发送消息）。
    def _poll_round_go(self):
        changed = False
        while True:
            message = self._take_mine(("round_go",))
            if message is None:
                break
            number = int(message.get("round") or 0)
            if number != self.round:
                continue
            if self.rps_winner is None:
                winner = message.get("winner")
                if winner in ("me", "peer"):
                    # 消息里的 me/peer 是相对发送方的，接收方要反过来。
                    self.rps_winner = ("peer" if winner == "me" else "me")
                    if self.peer_rps is None:
                        self.peer_rps = message.get("mine")
                    if self.rps_choice is None:
                        self.rps_choice = message.get("theirs")
                    if self.peer_profile is not None:
                        self.settings = merge_profiles(
                            self.profile, self.peer_profile,
                            "first" if self.rps_winner == "me" else "second")
                    changed = True
            if self.round_go != number:
                self.round_go = number
                changed = True
        return changed

    # 作用：自己这边发过 round_go 但还没离开划拳页时，隔一会儿重发几次，
    #      防止单条消息在公共 broker 上丢掉。
    # 输入：无。
    # 输出：无（返回 None）。
    def _pump_round_go(self):
        if (self.phase not in ("rps", "round")
                or self.round_go != self.round
                or self._round_go_count == 0):
            return
        now = time.monotonic()
        if (self._round_go_count < 8
                and now - self._round_go_sent >= 0.4):
            self._send_round_go()

    # 作用：出拳：先只报“选了”，两边都报完再揭示，避免看着对方改。
    # 输入：choice（choice）。
    # 输出：无（返回 None）。
    def choose_rps(self, choice):
        if self.phase != "rps" or self.rps_commit:
            return
        self.rps_choice = choice
        self.rps_commit = True
        self._rps_send_at = time.monotonic()
        self._rps_send_count = 0
        self._send_match(t="rps_commit")
        self._try_reveal()

    # 作用：两边都承诺了就揭示自己的拳。
    # 输入：无。
    # 输出：无（返回 None）。
    def _try_reveal(self):
        if self.rps_choice is not None and self.peer_commit:
            self._send_match(t="rps_choice", choice=self.rps_choice)
            self._rps_send_at = time.monotonic()

    # 作用：把自己算出来的划拳结果发给对方。
    # 说明：带上双方出的拳；对方即使漏收了 rps_choice，也能据此确定先后手。
    # 输入：无。
    # 输出：无（返回 None）。
    def _send_rps_result(self):
        if self.rps_winner is None:
            return
        self._send_match(t="rps_result", winner=self.rps_winner,
                         mine=self.rps_choice, theirs=self.peer_rps)
        self._rps_result_sent = time.monotonic()
        self._rps_result_count += 1

    # 作用：收对方的划拳结果，补齐自己缺失的 choice / winner。
    # 输入：无。
    # 输出：无（更新状态或发送消息）。
    def _poll_rps_result(self):
        changed = False
        while True:
            message = self._take_mine(("rps_result",))
            if message is None:
                break
            if self.rps_winner is not None:
                continue
            winner = message.get("winner")
            if winner not in ("me", "peer"):
                continue
            self.rps_winner = "peer" if winner == "me" else "me"
            if self.peer_rps is None:
                self.peer_rps = message.get("mine")
            if self.rps_choice is None:
                self.rps_choice = message.get("theirs")
            if self.peer_profile is not None:
                self.settings = merge_profiles(
                    self.profile, self.peer_profile,
                    "first" if self.rps_winner == "me" else "second")
            changed = True
        return changed

    # 作用：划拳消息丢了就重发；已经分出胜负但对方没收到结果也重发结果。
    # 输入：无。
    # 输出：无（返回 None）。
    def _pump_rps(self):
        if self.phase != "rps" or self.match_peer is None:
            return
        now = time.monotonic()
        if self.rps_winner is not None:
            if (self._rps_result_count < 5
                    and now - self._rps_result_sent >= 0.7):
                self._send_rps_result()
            return
        if now - self._rps_send_at < 0.55 or self._rps_send_count >= 40:
            return
        if self.rps_commit and not self.peer_commit:
            self._send_match(t="rps_commit")
            self._rps_send_count += 1
            self._rps_send_at = now
        elif (self.peer_commit and self.rps_choice is not None
              and self.peer_rps is None):
            self._send_match(t="rps_choice", choice=self.rps_choice)
            self._rps_send_count += 1
            self._rps_send_at = now

    # 作用：处理承诺 / 揭示消息。
    # 输入：无。
    # 输出：无（更新状态或发送消息）。
    def _poll_rps(self):
        changed = False
        message = self._take_mine(("rps_commit",))
        if message is not None and not self.peer_commit:
            self.peer_commit = True
            changed = True
            self._try_reveal()
        message = self._take_mine(("rps_choice",))
        if message is not None and self.peer_rps is None:
            self.peer_rps = message.get("choice")
            changed = True
        message = self._take_mine(("rps_draw",))
        if message is not None and not self.rps_draw:
            self.rps_draw = True
            mine = message.get("mine")
            theirs = message.get("theirs")
            if mine in ("rock", "scissors", "paper") \
                    and theirs in ("rock", "scissors", "paper"):
                self.last_draw = (theirs, mine)
            self.rps_choice = None
            self.peer_rps = None
            self.rps_commit = False
            self.peer_commit = False
            changed = True
        self._resolve_rps()
        return changed

    # 作用：两边都揭示后判定；平局重来。
    # 输入：无。
    # 输出：无（返回 None）。
    def _resolve_rps(self):
        if self.rps_choice is None or self.peer_rps is None:
            return
        outcome = rps_result(self.rps_choice, self.peer_rps)
        if outcome == "draw":
            self.rps_draw = True
            self.last_draw = (self.rps_choice, self.peer_rps)
            self._send_match(t="rps_draw", mine=self.rps_choice,
                             theirs=self.peer_rps)
            self.rps_choice = None
            self.peer_rps = None
            self.rps_commit = False
            self.peer_commit = False
            self._rps_send_count = 0
            self._rps_send_at = 0.0
            self._rps_result_count = 0
            return
        if self.rps_winner is None:
            self.rps_winner = "me" if outcome == "first" else "peer"
            self.settings = merge_profiles(
                self.profile, self.peer_profile,
                "first" if self.rps_winner == "me" else "second")
            self._send_rps_result()
        self.phase = "rps"

    # ---------- 回合 ----------
    # 作用：某一回合我在哪一侧（划拳胜者第一回合当玩家）。
    # 输入：回合编号或牌面数字（number）。
    # 输出：对应操作的结果；无显式结果时为 None。
    def side_for(self, number):
        won = self.rps_winner == "me"
        play_as_player = won if number == 1 else not won
        return "player" if play_as_player else "witch"

    # 作用：我在当前回合哪一侧。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    def my_side(self):
        return self.side_for(self.round)

    # 作用：开始第几回合。
    # 输入：回合编号或牌面数字（number）。
    # 输出：无（返回 None）。
    def begin_round(self, number):
        self.round = number
        self.phase = "round"

    # 作用：本回合结束，记成绩；当玩家那一方负责广播。
    # 输入：实际回合数（turns）、用时（time）。
    # 输出：无（返回 None）。
    def finish_round(self, turns, time=None):
        if self.round in self.results and time is None:
            return
        entry = {"turns": int(turns),
                 "time": float(time) if time is not None else None}
        if self.my_side() == "player" and time is not None:
            self.results[self.round] = entry
            self._send_match(t="round_result", round=self.round,
                             turns=entry["turns"], time=entry["time"])
        else:
            old = self.results.get(self.round) or {}
            entry["time"] = old.get("time")
            self.results[self.round] = entry

    # 作用：本回合双方的进度都到了吗。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    def round_ready(self):
        entry = self.results.get(self.round)
        return entry is not None and entry.get("time") is not None

    # 作用：我的“当玩家”是第几回合。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    def my_player_round(self):
        return 1 if self.side_for(1) == "player" else 2

    # 作用：算总输赢。
    # 输入：无。
    # 输出：结果字典或 None，依执行分支而定。
    def verdict(self):
        mine = self.results.get(self.my_player_round())
        theirs = self.results.get(3 - self.my_player_round())
        if not mine or not theirs:
            return None
        if mine.get("time") is None or theirs.get("time") is None:
            return None
        outcome = compare_results(mine, theirs)
        winner = "me" if outcome > 0 else "peer" if outcome < 0 else "draw"
        return {"winner": winner, "mine": mine, "theirs": theirs}

    # 作用：一场打完，回到房间（参数 / 准备都清掉，重新来）。
    # 输入：无。
    # 输出：无（返回 None）。
    def reset_match(self):
        self._clear_match()
        self.notice = ""
        self.relay.send(t="ready", mid=self.my_mid, nick=self.my_nick,
                        value=False)

    # 作用：中止当前双人比赛（ESC / 离开），通知对手回房间。
    # 输入：无。
    # 输出：无（返回 None）。
    def abort_match(self):
        if self.match_peer is not None:
            self.relay.send(t="match_abort", to=self.match_peer,
                            mid=self.my_mid, nick=self.my_nick,
                            match=self.match_id)
        self.reset_match()

    # 作用：中途退出双人比赛 = 认负：对手直接判胜。
    # 输入：无。
    # 输出：布尔结果。
    def forfeit_match(self):
        if self.match_peer is None:
            return False
        self.relay.send(t="match_forfeit", to=self.match_peer,
                        mid=self.my_mid, nick=self.my_nick,
                        match=self.match_id)
        self.reset_match()
        return True

    # 作用：把“对手认负”折算成一份对本地有利的结算数据。
    # 输入：昵称（nick）。
    # 输出：无（返回 None）。
    def _award_forfeit(self, nick):
        player_round = self.my_player_round()
        self.results = {
            player_round: {"turns": 0, "time": 0.0},
            3 - player_round: {"turns": 999, "time": 999.0},
        }
        self.phase = "result"
        self.forfeit_by = nick or self.peer_name()
        if nick:
            self.match_peer_nick = nick
        self.notice = f"{self.forfeit_by} 认负"

    # 作用：组队局中途退出，通知同局的其他真人座位。
    # 输入：组队席位（seat）。
    # 输出：布尔结果。
    def party_send_quit(self, seat):
        game = self.party_game
        if not game:
            return False
        for target in game.get("seats", []):
            mid = target.get("mid")
            if not mid or target.get("bot") or mid == self.my_mid:
                continue
            self.relay.send(t="party_quit", to=mid, mid=self.my_mid,
                            game=game.get("game_id"), seat=int(seat),
                            nick=self.my_nick)
        return True

    # 作用：取本机需要处理的组队认负（远端消息 + 成员离开补上的）。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    def party_take_quits(self):
        game = self.party_game
        out = list(self._party_quits)
        self._party_quits = []
        if not game:
            return out
        while True:
            message = self.relay.take(("party_quit",))
            if message is None:
                break
            if message.get("game") != game.get("game_id"):
                continue
            if not self._mine(message):
                continue
            out.append(message)
        return out

    # 作用：成员直接退出房间时，替他向本地对局补一条认负。
    # 输入：成员标识（mid）。
    # 输出：无（返回 None）。
    def _queue_party_quit(self, mid):
        game = self.party_game
        if not game:
            return
        for index, seat in enumerate(game.get("seats", [])):
            if seat.get("mid") != mid or seat.get("bot"):
                continue
            seat["bot"] = True
            self._party_quits.append({
                "game": game.get("game_id"), "seat": index, "mid": mid,
                "nick": seat.get("name", ""),
            })
            break

    # ---------- 其它 ----------
    # 作用：房间码。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    def room_code(self):
        return normalize_code(self.code)

    # 作用：对手昵称（还没报到时用“对手”）。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    def peer_name(self):
        return self.match_peer_nick or self.peer_nick or "对手"

    # 作用：我的昵称。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    def my_name(self):
        return self.my_nick

    # 作用：离开房间并关掉会话。
    # 输入：无。
    # 输出：无（返回 None）。
    def close(self):
        if self.phase != "done":
            self.relay.send(t="leave", mid=self.my_mid, nick=self.my_nick)
        self.phase = "done"
        self.relay.close()
