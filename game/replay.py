"""对局回放：只记双方步骤 + 评测机输入输出，保留最近 10 场。

一局记录长这样：

```python
{
  "version": 1,
  "id": "...",
  "created": "2026-11-25T...",
  "kind": "classic" / "witch" / "duel",
  "n": 8, "mode": "single", "deck": 0, "difficulty": 4,
  "players": ["小魔女", "魔女·地狱"],
  "events": [
    {"i": 0, "t": 0.0, "type": "move", "side": "witch", "action": "open",
     "values": [...], "par": [...]},
    {"i": 1, "t": 0.0, "type": "judge_in", "op": "submit",
     "values": [...], "par": [...]},
    {"i": 2, "t": 1.2, "type": "move", "side": "player", "action": "pick",
     "which": "first", "pos": 3},
    ...
  ],
  "result": {"winner": "player", "score": 1234.5, "aborted": false},
  "steps": 12,
  "duration": 41.2
}
```

- ``move`` 是玩家 / 魔女（AI）的动作；
- ``judge_in`` 是交给评测机的输入（整份数组或一个位置）；
- ``judge_out`` 是评测机返回的值（牌值、判定）。

回放页按 ``events`` 下标步进，牌桌取“当前事件之前最后一次 submit 的
values / par”。文件默认写在 ``%APPDATA%/WitchEngine/replays.json``，
最后 10 场，``PATH`` 可在测试里覆盖。
"""
import json
import os
import time
import uuid
from pathlib import Path

PATH = None          # 测试覆盖；None 表示用默认位置
LIMIT = 10
VERSION = 1
ENABLED = True       # 测试 / 批量脚本可以关掉，避免写用户目录


# 功能：解析回放存储路径，优先采用测试覆盖值。
# 参数：无。
# 返回：回放文件的 Path 对象。
def _path():
    if PATH is not None:
        return Path(PATH)
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return Path(base) / "WitchEngine" / "replays.json"


# 功能：递归将字典键和元组转换为便于 JSON 序列化的结构。
# 参数：value 待转换数据。
# 返回：转换后的数据，其他类型原样返回。
def _plain(value):
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


# 功能：读取回放并过滤无标识条目，坏文件当空列表。
# 参数：无。
# 返回：文件顺序的回放列表，保存时新的在前。
def load_replays():
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if isinstance(data, dict):
        data = data.get("replays")
    if not isinstance(data, list):
        return []
    return [item for item in data
            if isinstance(item, dict) and item.get("id")]


# 功能：将全部回放写入文件并按需创建目录。
# 参数：replays 回放列表。
# 返回：写入是否成功。
def _write(replays):
    path = _path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(replays, ensure_ascii=False),
                        encoding="utf-8")
    except OSError:
        return False
    return True


# 功能：按标识替换并前置一局，只保留最近 LIMIT 场。
# 参数：replay 带 id 的回放字典。
# 返回：回放有效且写入成功时为 True。
def save_replay(replay):
    if not isinstance(replay, dict) or not replay.get("id"):
        return False
    replays = [item for item in load_replays()
               if item.get("id") != replay["id"]]
    replays.insert(0, replay)
    return _write(replays[:LIMIT])


# 功能：按标识查询一局回放。
# 参数：replay_id 回放标识。
# 返回：回放字典或 None。
def get_replay(replay_id):
    for replay in load_replays():
        if replay.get("id") == replay_id:
            return replay
    return None


# 功能：清空已保存的回放列表供测试或调试使用。
# 参数：无。
# 返回：空列表是否写入成功。
def clear_replays():
    return _write([])


# 功能：记录一局双方动作、评测机交互及结束结果。
# 参数：kind 玩法；n 牌数参数；mode 模式；deck 牌组；difficulty 难度；players 玩家名；extra 附加字段。
# 返回：ReplayRecorder 实例。
class ReplayRecorder:
    """一局游戏的记录器：控制器在双方动作 / 评测机调用处写事件。"""

    # 功能：初始化回放元数据、事件列表和计时起点。
    # 参数：kind 玩法；n 牌数参数；mode 模式；deck 牌组；difficulty 难度；players 玩家名；extra 附加字段。
    # 返回：无。
    def __init__(self, kind, n, mode, deck=0, difficulty=None,
                 players=None, extra=None):
        self.data = {
            "version": VERSION,
            "id": uuid.uuid4().hex[:12],
            "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "kind": kind,
            "n": int(n),
            "mode": mode,
            "deck": int(deck),
            "difficulty": difficulty,
            "players": [str(name) for name in (players or [])],
            "events": [],
            "result": None,
            "steps": 0,
            "duration": 0.0,
        }
        if extra:
            self.data.update(_plain(extra))
        self._start = time.monotonic()
        self.saved = False

    # ---------- 事件 ----------
    # 功能：追加带顺序编号和相对时间的事件。
    # 参数：event_type 事件类型；fields 附加字段。
    # 返回：事件字典，禁用记录时为 None。
    def _add(self, event_type, **fields):
        if not ENABLED:
            return None
        event = {
            "i": len(self.data["events"]),
            "t": round(time.monotonic() - self._start, 3),
            "type": event_type,
        }
        event.update(_plain(fields))
        self.data["events"].append(event)
        return event

    # 功能：记录玩家或 AI 一方的动作。
    # 参数：side 行动方；action 动作；fields 附加字段。
    # 返回：事件字典，禁用时为 None。
    def move(self, side, action, **fields):
        return self._add("move", side=side, action=action, **fields)

    # 功能：记录交给评测机的 submit 或 pick 输入。
    # 参数：op 操作名；fields 输入字段。
    # 返回：事件字典，禁用时为 None。
    def judge_in(self, op, **fields):
        return self._add("judge_in", op=op, **fields)

    # 功能：记录评测机返回的牌值或判定。
    # 参数：op 输出类型；fields 输出字段。
    # 返回：事件字典，禁用时为 None。
    def judge_out(self, op, **fields):
        return self._add("judge_out", op=op, **fields)

    # 功能：记录回合边界等文字说明。
    # 参数：text 说明文本；fields 附加字段。
    # 返回：事件字典，禁用时为 None。
    def note(self, text, **fields):
        return self._add("note", text=text, **fields)

    # 功能：记录命运对战行动条、血量和牌位等快照。
    # 参数：data 状态快照。
    # 返回：事件字典，禁用时为 None。
    def state(self, data):
        return self._add("state", data=data)

    # ---------- 结束 ----------
    # 功能：完成对局并尝试一次保存，补充时长与结果。
    # 参数：result 结果字典；steps 回合数；score 得分；aborted 是否中止。
    # 返回：保存成功与否，重复调用或禁用时为 False。
    def finish(self, result=None, steps=None, score=None, aborted=False):
        if self.saved:
            return False
        self.saved = True
        if not ENABLED:
            return False
        self.data["result"] = _plain(result or {})
        if aborted:
            self.data["result"]["aborted"] = True
        if steps is not None:
            self.data["steps"] = int(steps)
        if score is not None:
            self.data["result"]["score"] = round(float(score), 1)
        self.data["duration"] = round(time.monotonic() - self._start, 2)
        self.saved = True
        return save_replay(self.data)


# ---------- 回放页用的小工具 ----------
SIDE_NAMES = {"player": "玩家", "witch": "魔女", "ai": "AI"}

ACTION_NAMES = {
    "open": "开回合",
    "pick": "选牌",
    "reveal": "翻开",
    "swap": "换牌",
    "keep": "不换",
    "close": "结算",
    "deal": "发牌",
}


# 功能：将数组截断为适合日志的紧凑文字。
# 参数：values 数组或其他值；limit 展示元素上限。
# 返回：简短字符串，截断时附原长度。
def short_list(values, limit=10):
    if not isinstance(values, (list, tuple)):
        return str(values)
    values = list(values)
    if len(values) <= limit:
        return "[" + ",".join(str(item) for item in values) + "]"
    head = ",".join(str(item) for item in values[:limit])
    return f"[{head},…({len(values)})]"


# 功能：格式化一条动作或评测机事件的单行说明。
# 参数：event 事件字典。
# 返回：说明文本，未知类型返回类型名或问号。
def event_text(event):
    kind = event.get("type")
    if kind == "move":
        side = SIDE_NAMES.get(event.get("side"), event.get("side", "?"))
        action = ACTION_NAMES.get(event.get("action"),
                                  event.get("action", "?"))
        parts = [f"{side} {action}"]
        if event.get("which") == "first":
            parts.append("第一张")
        elif event.get("which") == "second":
            parts.append("第二张")
        if event.get("pos") is not None:
            parts.append(f"位置 {event['pos']}")
        if event.get("to") is not None:
            parts.append(f"→ {event['to']}")
        if event.get("value") is not None:
            parts.append(f"值 {event['value']}")
        if event.get("verdict") is not None:
            parts.append("配上" if event["verdict"] else "没配上")
        return " ".join(parts)
    if kind == "judge_in":
        if event.get("op") == "pick":
            return f"评测机 ← pick({event.get('pos')})"
        return (f"评测机 ← submit values="
                f"{short_list(event.get('values'))} par="
                f"{short_list(event.get('par'))}")
    if kind == "judge_out":
        if event.get("op") == "board":
            return (f"评测机 → board values="
                    f"{short_list(event.get('values'))} par="
                    f"{short_list(event.get('par'))}")
        if event.get("op") == "verdict":
            value = event.get("value")
            return f"评测机 → verdict {value}" + (
                "（配上）" if value else "（没配上）")
        return f"评测机 → value {event.get('value')}"
    if kind == "note":
        return event.get("text", "")
    return kind or "?"


# 功能：优先读取真人阵营，旧记录按玩法或换牌事件推断。
# 参数：replay 回放字典。
# 返回：player 或 witch 阵营标识。
def human_side(replay):
    side = replay.get("human_side")
    if side in ("player", "witch"):
        return side
    kind = replay.get("kind")
    if kind == "witch":
        return "witch"
    if kind == "classic":
        return "player"
    for event in replay.get("events") or []:
        if (event.get("type") == "move"
                and event.get("action") in ("swap", "keep")):
            return "witch"
    return "player"


# 功能：从事件日志还原逐事件的真人可见牌桌。
# 参数：replay 回放字典。
# 返回：逐事件帧列表：可见值 values（未知 0、移除 -1）、实际值 actual、配对 par、翻面 face_up、幽灵 ghost、标记 marks、特效 fx、动作 action 和阵营 side。
def build_frames(replay):
    n = int(replay.get("n", 4))
    size = 2 * n
    side = human_side(replay)
    actual = [0] * (size + 1)
    par = [0] * (size + 1)
    face_up = set()
    frames = []

    # 功能：将长度合法的事件数组同步到当前牌桌。
    # 参数：event 含 values/par 的事件；闭包提供 size、actual、par。
    # 返回：无，原地更新闭包数组。
    def apply_arrays(event):
        values = event.get("values")
        if isinstance(values, list) and len(values) == size + 1:
            actual[:] = values
        state = event.get("par")
        if isinstance(state, list) and len(state) == size + 1:
            par[:] = state

    for event in replay.get("events") or []:
        etype = event.get("type")
        action = event.get("action")
        human = side
        if etype in ("judge_in", "judge_out"):
            if event.get("op") in ("submit", "board"):
                apply_arrays(event)
        elif etype == "move" and event.get("values") is not None:
            apply_arrays(event)

        # 魔女换牌：动作本身就知道换了哪两张，日志里紧接着会有 submit 确认。
        if etype == "move" and action == "swap":
            first = event.get("pos")
            second = event.get("to")
            if (isinstance(first, int) and isinstance(second, int)
                    and first != second
                    and 1 <= first <= size and 1 <= second <= size):
                actual[first], actual[second] = actual[second], actual[first]
                if event.get("value") is not None:
                    actual[first] = event["value"]

        if etype == "move":
            position = event.get("pos")
            if action in ("open", "deal", "close"):
                face_up.clear()
            elif action == "pick" and human == "player":
                if isinstance(position, int):
                    face_up.add(position)
            elif action == "reveal":
                if isinstance(position, int):
                    face_up.add(position)

        visible = []
        ghost = set()
        for position in range(size + 1):
            value = actual[position]
            removed = par[position] == -1 or value == -1
            if removed:
                visible.append(-1)
                continue
            if human == "witch":
                visible.append(value)
                if position and position not in face_up and value > 0:
                    ghost.add(position)
            elif position in face_up:
                visible.append(value)
            else:
                visible.append(0)

        marks = set()
        for key in ("pos", "to", "from"):
            value = event.get(key)
            if isinstance(value, int) and value > 0:
                marks.add(value)
        pair = event.get("pair")
        if isinstance(pair, list):
            marks.update(item for item in pair
                         if isinstance(item, int) and item > 0)
        fx = ()
        if etype == "move" and action == "close" and isinstance(pair, list):
            fx = tuple(item for item in pair
                       if isinstance(item, int) and item > 0)

        frames.append({
            "index": len(frames),
            "event": event,
            "event_text": event_text(event),
            "values": visible,
            "actual": list(actual),
            "par": list(par),
            "face_up": sorted(face_up),
            "ghost": sorted(ghost),
            "marks": sorted(marks),
            "fx": fx,
            "action": action if etype == "move" else event.get("op"),
            "side": side,
        })
    return frames


# 功能：按回合生成翻第一张、翻第二张、传送或消除步骤。
# 参数：replay 回放字典。
# 返回：玩家视角步骤列表，隐藏评测机细节和换牌策略，含开局且省略单次成功后的结算。
def build_steps(replay):
    n = int(replay.get("n", 4))
    size = 2 * n
    # 回放统一套用玩家视角：没翻开的牌一律不发真值，也不画魔女的幽灵数字。
    human = "player"
    actual = [0] * (size + 1)
    par = [0] * (size + 1)
    steps = []
    turn = {"number": 0, "actual": list(actual), "par": list(par),
            "flips": [], "pair": None, "matched": False}

    # 功能：将长度合法的事件数组同步到步骤构建状态。
    # 参数：event 含 values/par 的事件；闭包提供 size、actual、par。
    # 返回：无，原地更新闭包数组。
    def apply_arrays(event):
        values = event.get("values")
        if isinstance(values, list) and len(values) == size + 1:
            actual[:] = values
        state = event.get("par")
        if isinstance(state, list) and len(state) == size + 1:
            par[:] = state

    # 功能：构造指定阶段的可见牌桌与结算后状态。
    # 参数：phase 阶段；face_up 翻面位置；pair 配对；matched 是否匹配；after_values/after_par 可选后态；focus 焦点牌位；闭包提供牌桌与回合。
    # 返回：包含可见值、实际值、后态、标记及动作的帧字典。
    def frame_for(phase, face_up, pair, matched, after_values=None,
                  after_par=None, focus=None):
        values = []
        ghost = set()
        for position in range(size + 1):
            value = actual[position]
            removed = par[position] == -1 or value == -1
            if removed:
                values.append(-1)
                continue
            if human == "witch":
                values.append(value)
                if position and position not in face_up and value > 0:
                    ghost.add(position)
            elif position in face_up:
                values.append(value)
            else:
                values.append(0)
        if after_values is None:
            after_values = list(actual)
            after_par = list(par)
        if matched and pair:
            after_values = list(after_values)
            after_par = list(after_par)
            for position in pair:
                if 1 <= position <= size:
                    after_values[position] = -1
                    after_par[position] = -1
        labels = {"first": "翻开第一张牌", "second": "翻开第二张牌",
                  "settle": "传送 / 消除"}
        action = {"first": "pick", "second": "pick",
                  "settle": "close"}[phase]
        if phase in ("first", "second"):
            event = {"type": "move", "action": action,
                     "pos": focus if focus is not None
                     else (sorted(face_up)[-1] if face_up else None)}
        else:
            event = {"type": "move", "action": action,
                     "pair": list(pair) if pair else []}
        return {
            "turn": turn["number"],
            "phase": phase,
            "label": f"第 {turn['number']} 回合 · {labels[phase]}",
            "event": event,
            "values": values,
            "actual": list(actual),
            "par": list(par),
            "after_values": list(after_values),
            "after_par": list(after_par),
            "face_up": sorted(face_up),
            "ghost": sorted(ghost),
            "marks": sorted(face_up | (set(pair) if pair else set())),
            "fx": tuple(pair or ()),
            "pair": list(pair) if pair else [],
            "matched": bool(matched),
            "action": action,
        }

    # 功能：为已有翻牌追加结算步骤并清理回合临时状态。
    # 参数：无显式参数，读取闭包 turn 和 steps。
    # 返回：无，更新步骤列表和回合状态。
    def settle_step():
        if not turn["flips"]:
            return
        pair = turn["pair"]
        if not pair and len(turn["flips"]) >= 2:
            pair = [turn["flips"][0], turn["flips"][1]]
        steps.append(frame_for("settle", set(pair or ()), pair,
                               turn["matched"]))
        turn["flips"] = []
        turn["pair"] = None
        turn["matched"] = False

    for event in replay.get("events") or []:
        etype = event.get("type")
        action = event.get("action")
        if etype == "move" and action in ("open", "deal"):
            if turn["flips"]:
                settle_step()
            turn["number"] += 1
            apply_arrays(event)
            turn["actual"] = list(actual)
            turn["par"] = list(par)
            turn["pair"] = None
            turn["matched"] = False
        elif etype == "move" and action == "swap":
            first = event.get("pos")
            second = event.get("to")
            if (isinstance(first, int) and isinstance(second, int)
                    and first != second
                    and 1 <= first <= size and 1 <= second <= size):
                actual[first], actual[second] = actual[second], actual[first]
                if event.get("value") is not None:
                    actual[first] = event["value"]
        elif etype == "judge_in" and event.get("op") == "submit":
            apply_arrays(event)
        elif etype == "judge_out" and event.get("op") == "board":
            settle_step()
            apply_arrays(event)
        elif etype == "judge_out" and event.get("op") == "value":
            position = event.get("pos")
            if isinstance(position, int) and 1 <= position <= size:
                turn["flips"].append(position)
                phase = "first" if len(turn["flips"]) == 1 else "second"
                face_up = set(turn["flips"])
                steps.append(frame_for(phase, face_up, None, False,
                                       focus=position))
        elif etype == "judge_out" and event.get("op") == "verdict":
            turn["matched"] = bool(event.get("value"))
            pair = event.get("pair")
            if isinstance(pair, list) and len(pair) == 2:
                turn["pair"] = pair
        elif etype == "move" and action == "close":
            pair = event.get("pair")
            if isinstance(pair, list) and len(pair) == 2:
                turn["pair"] = pair
    if turn["flips"] or turn["pair"]:
        settle_step()
    if steps:
        first = steps[0]
        opening = {
            "turn": 0,
            "phase": "opening",
            "label": "第 0 回合 · 开局",
            "event": {"type": "move", "action": "open"},
            "values": [0] * (size + 1),
            "actual": list(first["actual"]),
            "par": list(first["par"]),
            "after_values": list(first["actual"]),
            "after_par": list(first["par"]),
            "face_up": [],
            "ghost": [],
            "marks": [],
            "fx": (),
            "pair": [],
            "matched": False,
            "action": "open",
        }
        steps.insert(0, opening)
    # 单次配对：最后一回合翻完第二张就结束，不再多一步“移除两张牌”。
    if (replay.get("mode") == "single" and steps
            and steps[-1].get("phase") == "settle"
            and steps[-1].get("matched")):
        steps.pop()
    return steps
