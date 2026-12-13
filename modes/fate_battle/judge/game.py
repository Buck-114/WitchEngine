"""命运对战 core：行动条、三牌位、星辰、技能、命运裁判与淘汰。

规则（本轮口径）：

* 共用一张牌桌；每名玩家有 HP / 过去·现在·未来三个牌位 / 星辰（MP）；
* **行动条**是一个 queue：开局把玩家序号的 shuffle 作为初始队列；队列空了
  就重新赋成同一份 shuffle，并让所有存活玩家 **星辰 +1**；
* 一次行动由队首玩家进行；行动结束后取下一位队首（死亡玩家直接跳过，
  不会接管操作）；
* **行为 1**（只能在回合头、还没翻牌时用，用完后按键才变灰）：
  左 push 自己 1MP / 查看一张牌 1MP / 恢复 2HP 3MP / 洗乱场上牌 5MP；
* **行为 2**：依次翻两张牌，判定后队列 pop 一次：
  - 没配上：玩家这边无事发生（魔女可能在回合末把这两张对换）；
   - 配上：i. 收起两张牌，选一个空牌位放入并自动判正逆位；**正位放置**时
     左 push 自己一次（立即插入一回合），逆位放置不追加；
    ii. 正位时按位置给效果：过去 +2HP / 现在 下次伤害 +1 / 未来 获得一次免费窥视；
    iii. 牌自身特性（正位才执行，接口见 ``traits.py``，本轮留空）；
    iv. 三个牌位满则触发命运裁判：对**除自己以外**的所有人造成
        `2 + 正位数量 + 特殊组合` 伤害（伤害加成对每个目标都生效），然后
        清空牌位；自己不吃自己的裁判，保证总有人活下来；
    v. 选择场上一名玩家造成 1 点伤害。
* HP 归零即淘汰；只剩一人（或整桌收完）时结束。

魔女这一侧用**简单档**（`swap_probability=0.5`）：没配上的回合末，这两张牌
可能被对换——所以玩家侧记忆把这类两张牌记成一组 **P**（两个可能值），窥视
一张就能把整组推成 **D**（见 ``memory.py``）。

位置编号、牌值区间沿用三牌阵：过去 1-7、现在 8-15、未来 16-22（牌值 1..22
对应阿卡纳 0..21）。
"""
import random

from modes.cards import to_display
from collections import deque

from modes.classic.agent.greedy.witch import WITCH_DIFFICULTIES
from modes.classic.agent.manual import ManualPlayer
from modes.classic.judge.judge import Judge
from modes.classic.judge.ports import PlayerPort, create_witch
from modes.fate_battle.agent.bot import FateBot
from modes.fate_battle.judge.memory import FateMemory
from modes.fate_battle.judge.traits import apply_trait

MAX_HP = 20
DEFAULT_N = 22
MIN_N = 8
MIN_PLAYERS = 2
MAX_PLAYERS = 4
JUDGMENT_BASE = 2
DAMAGE_BONUS = 1
SLOT_NAMES = ("过去", "现在", "未来")
SLOT_RANGES = ((1, 7), (8, 15), (16, 22))       # 1-based 牌值区间
SKILL_COST = {"push": 1, "peek": 1, "heal": 3, "shuffle": 5}
SKILL_LABELS = {
    "push": "额外行动 1 次",
    "peek": "查看 1 张牌值",
    "heal": "恢复 2 点命运",
    "shuffle": "洗乱场上牌",
}


# 作用：保存玩家生命、星辰、牌位、记忆与操作端口。
# 输入：index 下标、name 名称、human 真人控制标记、seed 随机种子、size、bot_tier 默认人机难度、tier 难度档位、agent_controlled。
# 输出：FatePlayer 实例。
class FatePlayer:
    """``port`` 是共用引擎的玩家端口；人机用共享记忆按 case 出牌。"""

    # 作用：初始化实例状态、配置及所需随机源。
    # 输入：index 下标、name 名称、human 真人控制标记、seed 随机种子、size、bot_tier 默认人机难度、tier 难度档位、agent_controlled。
    # 输出：无（返回 None）。
    def __init__(self, index, name, human=False, seed=0, size=None,
                 bot_tier=2, tier=None, agent_controlled=False):
        self.index = index
        self.name = name
        self.human = human
        self.hp = MAX_HP
        self.max_hp = MAX_HP
        self.dust = 0                       # 星辰（MP）
        self.damage_bonus = 0               # 下一次造成的伤害 +N
        self.free_peeks = 0                 # 免费的「查看一张牌」次数
        self.slots = [None, None, None]     # {value, upright}
        self.push_uses = 0                  # 本轮的「推自己」次数（每 2 次涨价）
        self.damage_taken = {}              # 来源座位 -> 对自己造成的总伤害
        self.memory = FateMemory()          # 玩家侧记忆（U / P / D）
        if human and not agent_controlled:
            agent = ManualPlayer()
        else:
            # The controlled seat remains human; its bot only supplies inputs.
            agent = FateBot(self.memory, seed + index * 31,
                            tier=bot_tier if tier is None else tier)
        self.port = PlayerPort(size or DEFAULT_N * 2, agent,
                               removes_matched=True)

    # 作用：判断对象是否仍存活。
    # 输入：无。
    # 输出：是否存活的布尔值。
    @property
    def alive(self):
        return self.hp > 0

    # 作用：增减星辰并将余额下限限制为零。
    # 输入：amount 数量。
    # 输出：无（返回 None）。
    def gain_dust(self, amount):
        self.dust = max(0, self.dust + int(amount))

    # 作用：余额足够时扣除星辰。
    # 输入：amount 数量。
    # 输出：是否成功扣款的布尔值。
    def spend_dust(self, amount):
        if self.dust < amount:
            return False
        self.dust -= amount
        return True

    # 作用：恢复生命但不超过生命上限。
    # 输入：amount 数量。
    # 输出：无（返回 None）。
    def heal(self, amount):
        self.hp = min(self.max_hp, self.hp + int(amount))

    # 作用：扣除生命并将下限限制为零。
    # 输入：amount 数量。
    # 输出：无（返回 None）。
    def take_damage(self, amount):
        self.hp = max(0, self.hp - int(amount))

    # 作用：按指定牌位的数值区间判定正位。
    # 输入：index 下标、value 数值。
    # 输出：是否正位的布尔值。
    def slot_upright(self, index, value):
        low, high = SLOT_RANGES[index]
        return low <= value <= high


# 作用：管理多人行动队列、翻牌、技能及命运裁判。
# 输入：n 卡牌对数、players 玩家数、seed 随机种子、names 玩家名列表、human 真人控制标记、bot_tier 默认人机难度、seats 联机座位配置、bot_tiers 各座位人机难度、recorder 回放记录器、agent_controlled_human 真人座位由代理控制标记。
# 输出：FateBattleGame 实例。
class FateBattleGame:
    """多人命运对战：行动条 / 三牌位 / 星辰 / 命运裁判。"""

    # 作用：初始化实例状态、配置及所需随机源。
    # 输入：n 卡牌对数、players 玩家数、seed 随机种子、names 玩家名列表、human 真人控制标记、bot_tier 默认人机难度、seats 联机座位配置、bot_tiers 各座位人机难度、recorder 回放记录器、agent_controlled_human 真人座位由代理控制标记。
    # 输出：无（返回 None）。
    def __init__(self, n=DEFAULT_N, players=2, seed=0, names=None,
                 human=True, bot_tier=2, seats=None, bot_tiers=None,
                 recorder=None, agent_controlled_human=False):
        if n < MIN_N:
            raise ValueError(f"命运对战至少需要 {MIN_N} 对牌")
        if not MIN_PLAYERS <= int(players) <= MAX_PLAYERS:
            raise ValueError(
                f"命运对战需要 {MIN_PLAYERS}..{MAX_PLAYERS} 名玩家")
        self.n = int(n)
        self.size = 2 * self.n
        self.seed = seed
        self.deck = 1                        # 塔罗
        self.mode = "full"
        self.difficulty = 1                  # 简单档（没配上的回合末 swap 0.5）
        self.bot_tier = max(0, min(3, int(bot_tier)))
        seat_count = max(1, int(players))
        if bot_tiers is None:
            bot_tiers = [self.bot_tier] * seat_count
        elif len(bot_tiers) == max(0, seat_count - 1):
            # 设置页给的是“逐个人机”的列表（不含真人座位），补上 0 号位。
            bot_tiers = [self.bot_tier] + list(bot_tiers)
        self.bot_tiers = [max(0, min(3, int(value))) for value in bot_tiers]
        while len(self.bot_tiers) < seat_count:
            self.bot_tiers.append(self.bot_tier)
        self.seats = [dict(seat) for seat in seats] if seats else None
        self.agent_controlled_human = bool(agent_controlled_human)
        self.over = False
        self.recorder = recorder
        self.won = False
        self.winner = None
        self.step_count = 0
        self.phase = "first"
        self.defer_transitions = False
        self.action_pending = False
        self.first = None
        self.second = None
        self.first_value = None
        self.second_value = None
        self.pending_placement = None
        self.last_judgment = None
        self.last_peek = None
        self.last_hit = None
        self.effect_log = []
        self.log = []
        self.round_number = 1
        self.event_seq = 0          # 事件序号（画面按序号取新事件做提示）
        self.events = []            # 最近的事件 {"seq", "text"}

        self.judge = Judge(self.size, "full")
        if self.seats:
            names = [str(seat.get("name") or f"玩家{index}")
                     for index, seat in enumerate(self.seats)][:MAX_PLAYERS]
        elif names is None:
            names = ["你"] + [f"人机{index}" for index in range(1, players)]
        names = [str(name) for name in names][:MAX_PLAYERS]
        self.players = []
        for index in range(len(names)):
            if self.seats:
                seat_human = not bool(self.seats[index].get("bot"))
            else:
                seat_human = human and index == 0
            tier = self.bot_tiers[index] if index < len(self.bot_tiers) \
                else self.bot_tier
            if self.seats and self.seats[index].get("tier") is not None:
                tier = int(self.seats[index]["tier"])
            self.players.append(FatePlayer(
                index, names[index], human=seat_human, seed=seed,
                size=self.size, bot_tier=self.bot_tier, tier=tier,
                agent_controlled=(self.agent_controlled_human
                                  and index == 0 and seat_human)))
        difficulty = WITCH_DIFFICULTIES[self.difficulty]
        self.witch = create_witch(
            self.size, seed=seed, mode="full",
            search=difficulty.kind == "search",
            p_swap=difficulty.swap_probability,
            top_k=difficulty.top_k,
            blunder=difficulty.blunder,
            temperature=difficulty.temperature)

        # 行动条：一份固定的 shuffle，队列空了就重新赋成它。
        self.rng = random.Random(seed)
        self.shuffle_order = [player.index for player in self.players]
        self.rng.shuffle(self.shuffle_order)
        self.queue = deque(self.shuffle_order)
        self.current = self.queue.popleft()
        self.queue_visual_events = []
        self.queue_visual_seq = 0
        self._queue_visual_event("initial")
        self._log("第 1 轮开始", kind="round_start", round=1)
        self._begin_turn()

    # 作用：收集仍存活的玩家。
    # 输入：无。
    # 输出：存活玩家列表。
    def alive_players(self):
        return [player for player in self.players if player.alive]

    # 作用：取得当前行动玩家。
    # 输入：无。
    # 输出：当前 FatePlayer。
    def current_player(self):
        return self.players[self.current]

    # 作用：统计场上尚未移除的牌数。
    # 输入：无。
    # 输出：剩余牌数。
    def remaining(self):
        if self.judge.board is None:
            return self.size
        return sum(1 for position in range(1, self.size + 1)
                   if self.judge.board.is_playable(position))

    # 作用：收集已经移除的牌位置。
    # 输入：无。
    # 输出：已移除位置集合。
    def removed_positions(self):
        board = self.judge.board
        if board is None:
            return set()
        return {position for position in range(1, self.size + 1)
                if board.par[position] == -1}

    # 作用：统计已经移除的配对数。
    # 输入：无。
    # 输出：已移除的配对数。
    def cleared_pairs(self):
        return len(self.removed_positions()) // 2

    # 作用：读取当前牌桌的牌值副本。
    # 输入：无。
    # 输出：牌值序列副本。
    def card_values(self):
        return list(self.witch.agent.values)

    # 作用：生成含当前玩家的行动条状态行。
    # 输入：无。
    # 输出：行动条状态字典列表。
    def queue_rows(self):
        current = self.current_player()
        rows = [{"index": current.index,
                 "name": current.name,
                 "current": True,
                 "alive": current.alive}]
        for index in self.queue:
            rows.append({"index": index,
                         "name": self.players[index].name,
                         "current": False,
                         "alive": self.players[index].alive})
        return rows

    # 作用：生成所有玩家的公开状态行。
    # 输入：无。
    # 输出：玩家状态字典列表。
    def status_rows(self):
        return [{
            "index": player.index,
            "name": player.name,
            "human": player.human,
            "hp": player.hp,
            "max_hp": player.max_hp,
            "dust": player.dust,
            "free_peeks": player.free_peeks,
            "damage_bonus": player.damage_bonus,
            "alive": player.alive,
            "slots": [slot["value"] if slot else None
                      for slot in player.slots],
            "upright": [slot["upright"] if slot else None
                        for slot in player.slots],
        } for player in self.players]

    # 作用：计算当前回合可用的技能状态。
    # 输入：无。
    # 输出：技能名称到可用状态的字典。
    def usable_skills(self):
        player = self.current_player()
        at_head = (not self.over) and self.phase == "first"
        out = {kind: at_head and player.dust >= self.skill_cost(kind)
               for kind in SKILL_COST}
        if at_head and player.free_peeks > 0:
            out["peek"] = True
        return out

    # 作用：记录行动队列的展示事件与快照。
    # 输入：kind 操作或事件类型。
    # 输出：无（返回 None）。
    def _queue_visual_event(self, kind):
        # Presentation journal: snapshots never participate in game decisions.
        self.queue_visual_seq += 1
        self.queue_visual_events.append({"seq": self.queue_visual_seq,
                                         "kind": kind, "current": self.current,
                                         "queue": list(self.queue)})
        del self.queue_visual_events[:-128]

    # 作用：开始当前玩家回合并提交魔女的牌桌状态。
    # 输入：announce 播报开关。
    # 输出：无（返回 None）。
    def _begin_turn(self, announce=True):
        arrays = self.witch.open_turn()
        if arrays is None:
            raise RuntimeError("魔女没有返回回合数组")
        self.judge.submit(arrays)
        if self.recorder is not None:
            values = self.card_values()
            par = list(self.judge.board.par)
            self.recorder.move("witch", "open", values=values, par=par)
            self.recorder.judge_in("submit", values=values, par=par)
        self.phase = "first"
        self._reset_picks()
        self._sync_ports()
        if announce:
            self._log(f"{self.current_player().name}开始行动", kind="turn",
                      name=self.current_player().name, round=self.round_number)
        self._ai_turn_head()
        self._record_state("开回合")

    # 说明：
    #   1. 先按 XX → XYXY → XXY → XYXZ 找场上的 case；
    #   2. 预算 = 自己本轮还剩的行动数 + 剩余星辰；只做付得起的 case；
    #   3. 付得起但行动数不够时，先花 1 点星辰换 1 次行动（不平白多换），
    # 作用：根据配对所需行动数决定是否消耗星辰补行动。
    # 输入：无。
    # 输出：无（返回 None）。
    def _ai_turn_head(self):
        player = self.current_player()
        if (player.human and not (self.agent_controlled_human
                                   and player.index == 0)) or self.over:
            return
        bot = player.port.agent
        if not hasattr(bot, "find_cases"):
            return
        turns_left = 1 + sum(1 for index in self.queue
                             if index == player.index)
        budget = turns_left + player.dust
        chosen = None
        for case, needed, data in bot.find_cases(player.port.active_positions):
            if needed <= budget:
                chosen = (case, needed, data)
                break
        if chosen is None:
            bot.plan_case = ("EXPLORE", None)
            bot.adventurous = False
            return
        case, needed, data = chosen
        bot.plan_case = (case, data)
        bot.adventurous = case != "EXPLORE"
        if needed > turns_left and player.dust >= 1:
            self.skill_push()

    # 作用：按初始顺序补充行动队列并发放存活玩家星辰。
    # 输入：无。
    # 输出：无（返回 None）。
    def _refill_queue(self):
        self._log(f"第 {self.round_number} 轮结束", kind="round_end",
                  round=self.round_number)
        self.round_number += 1
        self.queue.extend(self.shuffle_order)
        self._queue_visual_event("refill")
        alive = self.alive_players()
        for player in alive:
            player.gain_dust(1)
            player.push_uses = 0          # 新轮次：推自己费用回到 1
        if alive:
            self._log("行动条走完一轮，全体星辰+1", kind="round_start",
                      round=self.round_number)
            self._record_state("新一轮")

    # 作用：结束当前行动并跳过淘汰玩家推进队列。
    # 输入：无。
    # 输出：无（返回 None）。
    def _advance_queue(self):
        previous = self.current
        previous_round = self.round_number
        next_alive = next((index for index in self.queue
                           if self.players[index].alive), None)
        if next_alive is None:
            next_alive = next((index for index in self.shuffle_order
                               if self.players[index].alive), None)
        if next_alive is not None and next_alive != previous:
            self._log(f"{self.players[previous].name}结束行动", kind="turn_end",
                      name=self.players[previous].name, round=previous_round)
        while True:
            alive = self.alive_players()
            if not alive:
                self._finish_game(None)
                return
            if not self.queue:
                self._refill_queue()
            index = self.queue.popleft()
            self._queue_visual_event("consume")
            if self.players[index].alive:
                self.current = index
                self._queue_visual_event("activate")
                self._begin_turn(announce=(index != previous or
                                           self.round_number != previous_round))
                return

    # 作用：按展示延迟设置暂存转换，否则判胜并推进队列。
    # 输入：bypass_defer 跳过展示延迟标记。
    # 输出：无（返回 None）。
    def _finish_action(self, bypass_defer=False):
        if self.over:
            return
        if self.defer_transitions and not bypass_defer:
            self.action_pending = True
            self.phase = "transition"
            return
        if self._check_winner():
            return
        self._advance_queue()

    # 作用：将真人座位替换为确定性人机并同步已移除牌。
    # 输入：index 下标、seed 随机种子、tier 难度档位。
    # 输出：是否完成接管的布尔值。
    def take_over(self, index, seed=None, tier=None):
        """Replace a disconnected human seat with its deterministic bot."""
        if index not in range(len(self.players)):
            return False
        player = self.players[index]
        if not player.human:
            return False
        player.human = False
        player.port = PlayerPort(
            self.size,
            FateBot(player.memory,
                    (self.seed if seed is None else seed) + index * 31,
                    tier=self.bot_tier if tier is None else tier),
            removes_matched=True)
        player.port.removed = set(self.removed_positions())
        self._log(f"{player.name}掉线，由人机接管", kind="takeover",
                  player=index)
        return True

    # 作用：处理指定座位退出并更新胜负或后续行动。
    # 输入：index 下标、finish_pending 立即完成待处理转换标记。
    # 输出：是否处理退出的布尔值。
    def forfeit(self, index, finish_pending=False):
        """Eliminate a departed player and resolve their current action."""
        if index not in range(len(self.players)):
            return False
        player = self.players[index]
        if not player.alive:
            return False
        was_current = self.current == index
        player.hp = 0
        player.human = False
        self._log(f"{player.name}退出，视为淘汰", kind="player_eliminated",
                  player=index, reason="disconnect")
        if was_current:
            if self.action_pending:
                if finish_pending:
                    self.complete_action()
            else:
                self.abandon_action()
                if finish_pending and self.action_pending:
                    self.complete_action()
        elif not self.action_pending:
            self._check_winner()
        return True

    # 作用：取消未完成输入、恢复端口同步并无效果结束行动。
    # 输入：无。
    # 输出：是否取消行动的布尔值。
    def abandon_action(self):
        """Cancel unfinished input, preserve the board, and finish without effects."""
        if self.over or self.action_pending:
            return False
        self.judge.cancel_turn()
        witch = self.witch.agent
        witch.values = list(self.judge.board.values)
        witch.par = list(self.judge.board.par)
        witch.removed = set(self.removed_positions())
        witch.picks = []
        for player in self.players:
            player.port.cancel_turn()
        self.pending_placement = None
        self._reset_picks()
        self._sync_ports()
        self._finish_action()
        self._record_state()
        return True

    # 作用：完成一次待处理的展示阶段转换。
    # 输入：无。
    # 输出：是否执行转换的布尔值。
    def complete_action(self):
        """Finish a pending presentation transition once; return whether it ran."""
        if not self.action_pending:
            return False
        self.action_pending = False
        self._finish_action(bypass_defer=True)
        self._record_state()
        return True

    # 作用：向回放写入当前牌桌、玩家状态及展示信息。
    # 输入：label 标签文字。
    # 输出：无（返回 None）。
    def _record_state(self, label=""):
        if self.recorder is None:
            return
        board = self.judge.board
        perspective = int(self.recorder.data.get("perspective", 0) or 0)
        if not 0 <= perspective < len(self.players):
            perspective = 0
        memory = {}
        for position, entry in self.players[perspective].memory.entries.items():
            if entry.get("state") == "D":
                memory[str(position)] = {"state": "D",
                                         "value": int(entry["value"])}
            else:
                memory[str(position)] = {
                    "state": "P",
                    "values": [int(value)
                               for value in entry.get("values", ())],
                    "cells": [int(cell)
                              for cell in entry.get("cells", ())],
                }
        self.recorder.state({
            "label": label or (self.events[-1]["text"]
                               if self.events else ""),
            "perspective": perspective,
            "memory": memory,
            "flipped": [position for position in (self.first, self.second)
                        if isinstance(position, int)],
            "queue": list(self.queue),
            "current": self.current,
            "rows": self.queue_rows(),
            "players": [{
                "index": player.index,
                "name": player.name,
                "human": bool(player.human),
                "hp": player.hp,
                "max_hp": player.max_hp,
                "dust": player.dust,
                "alive": bool(player.alive),
                "damage_bonus": player.damage_bonus,
                "free_peeks": player.free_peeks,
                "slots": [dict(slot) if slot is not None else None
                          for slot in player.slots],
            } for player in self.players],
            "banners": [entry["text"] for entry in self.events[-3:]],
            "values": self.card_values(),
            "par": list(board.par) if board is not None else [],
        })

    # 作用：记录获胜方、结束对局并完成回放。
    # 输入：winner。
    # 输出：无（返回 None）。
    def _finish_game(self, winner):
        self.over = True
        self.winner = winner
        self.won = winner == 0
        self.phase = "over"
        self._record_state("对局结束")
        if self.recorder is not None:
            self.recorder.finish(
                result={"winner": ("player" if winner == 0 else
                                   ("opponent" if winner is not None
                                    else "draw")),
                        "winner_index": winner,
                        "score": 0},
                steps=self.step_count)

    # 作用：收尾成功配对，同步端口并结束行动。
    # 输入：无。
    # 输出：无（返回 None）。
    def _finish_matched(self):
        data = self.pending_placement
        if data is not None:
            self.witch.close_turn(1, data["pair"])
            if self.recorder is not None:
                self.recorder.move("witch", "close", verdict=1,
                                    pair=list(data["pair"]))
                if self.judge.board is not None:
                    values = self.card_values()
                    par = list(self.judge.board.par)
                    self.recorder.judge_out("board", values=values,
                                            par=par)
        self.pending_placement = None
        self._reset_picks()
        self._sync_ports()
        self._finish_action()
        self._record_state()

    # 作用：检查当前阶段及牌桌是否允许翻开指定位置。
    # 输入：position 牌位置。
    # 输出：能否翻牌的布尔值。
    def is_playable(self, position):
        if self.over or self.phase not in ("first", "second"):
            return False
        if self.phase == "second" and position == self.first:
            return False
        return self.judge.board.is_playable(position)

    # 作用：接收真人选牌输入并通过玩家端口执行翻牌。
    # 输入：position 牌位置。
    # 输出：翻开的牌值；当前不能操作时为 None。
    def pick(self, position):
        player = self.current_player()
        if self.over or not player.human or not self.is_playable(position):
            return None
        if self.phase == "first":
            player.port.agent.click(position)
            actual = player.port.first()
            return self._after_pick(actual)
        player.port.agent.click(position)
        actual = player.port.second()
        return self._after_pick(actual, second=True)

    # 作用：通过当前玩家端口自动选择并翻开下一张牌。
    # 输入：无。
    # 输出：位置、牌值和是否第二张的元组；无法翻牌时为 None。
    def auto_pick(self):
        player = self.current_player()
        if self.over or self.phase not in ("first", "second"):
            return None
        if self.phase == "first":
            position = player.port.first()
            return position, self._after_pick(position), False
        position = player.port.second()
        return position, self._after_pick(position, second=True), True

    # 作用：将翻牌交给裁判和魔女，记录牌值并推进阶段。
    # 输入：position 牌位置、second 第二张牌标记。
    # 输出：翻开的牌值。
    def _after_pick(self, position, second=False):
        self.judge.pick(position)
        arrays = self.witch.after_pick(position)
        self.judge.submit(arrays)
        value = self.judge.value()
        if self.recorder is not None:
            self.recorder.move(
                "player", "pick",
                which=("second" if second else "first"),
                pos=position, value=value)
            self.recorder.judge_in("pick", pos=position)
            self.recorder.judge_out("value", pos=position, value=value)
        self.current_player().port.observe(value)
        # 牌桌是共用的：翻开的牌所有玩家都看得见，记忆一起更新。
        for player in self.players:
            player.memory.observe(position, value)
        if not second:
            self.first = position
            self.first_value = value
            self.phase = "second"
        else:
            self.second = position
            self.second_value = value
            self.phase = "settle"
        self._record_state()
        return value

    # 作用：结算两张牌的配对结果并更新对局阶段与记录。
    # 输入：无。
    # 输出：配对判定结果。
    def settle(self):
        if self.phase != "settle":
            raise RuntimeError("两张牌都翻完才能结算")
        player = self.current_player()
        verdict = self.judge.verdict()
        player.port.result(verdict)
        pair = (self.first, self.second)
        self.step_count += 1
        if self.recorder is not None:
            self.recorder.judge_out("verdict", value=verdict,
                                    pair=list(pair))
        if verdict:
            # i. 配对成功：先进入放置；正/逆位决定是否追加回合。
            self.pending_placement = {
                "player": player.index,
                "value": self.first_value,
                "pair": pair,
            }
            self.phase = "placing"
            self._sync_ports()
            self._record_state()
            return verdict
        self.witch.close_turn(0, pair)
        if self.recorder is not None:
            self.recorder.move("witch", "close", verdict=0,
                               pair=list(pair))
            if self.judge.board is not None:
                values = self.card_values()
                par = list(self.judge.board.par)
                self.recorder.judge_out("board", values=values, par=par)
        # 没配上：两张牌记成一组 P（两个可能值；魔女可能已经把它们对换）。
        for other in self.players:
            other.memory.pair(self.first, self.second,
                             self.first_value, self.second_value)
        self._reset_picks()
        self._sync_ports()
        self._finish_action()
        self._record_state()
        return verdict

    # 作用：取得指定玩家或当前玩家的空牌位下标。
    # 输入：player 玩家对象。
    # 输出：空牌位下标列表。
    def empty_slots(self, player=None):
        player = player or self.current_player()
        return [index for index, slot in enumerate(player.slots)
                if slot is None]

    # 作用：放置配对牌并依次触发正位、特性和裁判效果。
    # 输入：index 下标。
    # 输出：已放置牌位下标；无效操作为 None。
    def choose_slot(self, index):
        if self.over or self.phase != "placing":
            return None
        data = self.pending_placement
        if data is None:
            return None
        player = self.players[data["player"]]
        if index not in range(3) or player.slots[index] is not None:
            return None
        self.phase = "resolving"
        value = data["value"]
        effect_start = self.event_seq
        hp_before = player.hp
        upright = player.slot_upright(index, value)
        display = to_display(value, self.deck)
        player.slots[index] = {"value": value, "upright": upright}
        self._log(f"{player.name}配对成功，把{display}号牌放入"
                  f"{SLOT_NAMES[index]}（{'正位' if upright else '逆位'}）")
        if self.recorder is not None:
            self.recorder.note(
                f"{player.name}把{display}号牌放入{SLOT_NAMES[index]}")
        if upright:
            self.queue.appendleft(player.index)
            self._queue_visual_event("insert")
            self._log(f"{player.name}正位放置，立即插入一回合")

        # ii. 正位时按位置给效果。
        if upright:
            if index == 0:
                player.heal(2)
                self._log(f"{player.name}触发过去正位效果，HP+2")
            elif index == 1:
                player.damage_bonus += DAMAGE_BONUS
                self._log(f"{player.name}触发现在正位效果，"
                          f"下次伤害+{DAMAGE_BONUS}")
            else:
                player.free_peeks += 1
                self._log(f"{player.name}触发未来正位效果，"
                          f"获得一次免费窥视（可指定位置）")
            # iii. 牌自身特性（只在本轮预留）。
            desc = apply_trait(self, player, value)
            if desc:
                self._log(f"{player.name}触发{display}号牌正位效果，{desc}")
            # Keep detailed replay logs, but present one complete upright declaration.
            for event in self.events:
                if event["seq"] >= effect_start:
                    event["hidden"] = True
            self._log(f"{player.name}触发{SLOT_NAMES[index]}正位效果",
                      kind="upright", name=player.name, value=value, slot=index,
                      hp_before=hp_before, hp_after=player.hp,
                      bonus=DAMAGE_BONUS, trait=desc or "")
        # iv. 三个牌位满了 -> 命运裁判。
        judged = all(slot is not None for slot in player.slots)
        if judged:
            self._judgment(player)
        # v. 选择场上一个人造成 1 点伤害。
        #     特性 / 裁判可能已经打死最后一个人，那就直接收尾。
        # A final-pair judgment ends before target selection, even when paced.
        if (self.over or not player.alive or len(self.alive_players()) <= 1
                or (judged and self.remaining() == 0)):
            if not self.over and not self.defer_transitions:
                self._check_winner()
            self._finish_matched()
            return index
        self.phase = "target"
        self._record_state()
        return index

    # 作用：自动优先选择可正位放置的空牌位。
    # 输入：无。
    # 输出：已放置牌位下标；无法放置为 None。
    def auto_slot(self):
        if self.phase != "placing" or self.pending_placement is None:
            return None
        data = self.pending_placement
        player = self.players[data["player"]]
        value = data["value"]
        empty = self.empty_slots(player)
        if not empty:
            return None
        fit = [index for index in empty
               if player.slot_upright(index, value)]
        return fit[0] if fit else empty[0]

    # 作用：验证目标并造成配对伤害，随后结束行动。
    # 输入：index 下标。
    # 输出：目标下标；无效操作为 None。
    def choose_target(self, index):
        if self.over or self.phase != "target":
            return None
        if index not in range(len(self.players)):
            return None
        target = self.players[index]
        if not target.alive:
            return None
        self._hit(self.current_player(), target, 1)
        self._finish_matched()
        return index

    # 作用：随机选择存活对手的座位下标，不执行攻击。
    # 输入：无。
    # 输出：候选目标下标；无对手时返回当前座位。
    def auto_target(self):
        if self.phase != "target":
            return None
        player = self.current_player()
        choices = [other for other in self.alive_players()
                   if other is not player]
        if not choices:
            return self.current
        return self.rng.choice(choices).index

    # 作用：应用并消耗伤害加成，记录来源和淘汰结果。
    # 输入：source 伤害来源、target 目标、amount 数量。
    # 输出：本次计入的总伤害（包含加成）。
    def _hit(self, source, target, amount):
        bonus = source.damage_bonus if source is not None else 0
        if source is not None:
            source.damage_bonus = 0
        total = int(amount) + bonus
        if source is not None:
            target.damage_taken[source.index] = (
                target.damage_taken.get(source.index, 0) + total)
        target.take_damage(total)
        self.last_hit = {
            "source": source.index if source is not None else None,
            "target": target.index,
            "amount": total,
            "bonus": bonus,
        }
        if source is not None:
            self._log(f"{source.name}对{target.name}造成了{total}点伤害"
                      + (f"（含加成+{bonus}）" if bonus else ""))
        else:
            self._log(f"{target.name}受到{total}点伤害"
                      + (f"（含加成+{bonus}）" if bonus else ""))
        if not target.alive:
            self._log(f"{target.name}被淘汰")
        return total

    # 作用：造成特性伤害但保留待用伤害加成。
    # 输入：source 伤害来源、target 目标、amount 数量。
    # 输出：本次计入的特性伤害。
    def _trait_hit(self, source, target, amount):
        total = int(amount)
        target.damage_taken[source.index] = (
            target.damage_taken.get(source.index, 0) + total)
        target.take_damage(total)
        self._log(f"{source.name}对{target.name}造成了{total}点伤害")
        if not target.alive:
            self._log(f"{target.name}被淘汰")
        return total

    # 2 + 正位数量 + 特殊组合 的伤害（自己不吃自己的裁判，保证总有人活下来）。
    # 作用：计算三牌组合裁判伤害，攻击其他存活玩家并清空牌位。
    # 输入：player 玩家对象。
    # 输出：无（返回 None）。
    def _judgment(self, player):
        values = [slot["value"] for slot in player.slots if slot]
        upright = sum(1 for slot in player.slots
                      if slot is not None and slot["upright"])
        combo, combo_bonus = self._special_combo(values, upright)
        bonus = player.damage_bonus
        player.damage_bonus = 0
        damage = JUDGMENT_BASE + upright + combo_bonus
        # 伤害加成对每一个目标都生效。
        total = damage + bonus
        killed = []
        targets = []
        for target in self.alive_players():
            if target is player:
                continue
            target.damage_taken[player.index] = (
                target.damage_taken.get(player.index, 0) + total)
            target.take_damage(total)
            targets.append({"name": target.name, "damage": total})
            if not target.alive:
                killed.append(target.name)
        self.last_judgment = {
            "player": player.index,
            "damage": total,
            "base": damage,
            "upright": upright,
            "bonus": bonus,
            "combo": combo,
            "combo_bonus": combo_bonus,
            "targets": [other.index for other in self.alive_players()
                        if other is not player],
            "values": values,
        }
        combo_text = f"（{combo}）" if combo else ""
        self._log(f"{player.name}触发命运裁判{combo_text}，"
                  f"对其他人造成{total}点伤害"
                  + (f"（含加成+{bonus}）" if bonus else ""),
                  kind="judgment", name=player.name,
                  slots=[dict(slot) for slot in player.slots],
                  damage=total, upright=upright, combo_bonus=combo_bonus,
                  bonus=bonus, combo=combo, targets=targets)
        for name in killed:
            self._log(f"{name}被淘汰")
        player.slots = [None, None, None]
        if not self.defer_transitions:
            self._check_winner()

    # 说明：先判具体的三张 / 两张组合，再判顺子；组合只加裁判伤害。
    # 作用：按牌值组合计算额外裁判伤害。
    # 输入：values、upright 正位状态或数量。
    # 输出：组合名称与额外伤害的元组；无组合时为 (None, 0)。
    def _special_combo(self, values, upright=0):
        if len(values) < 3:
            return None, 0
        arcana = sorted(int(value) - 1 for value in values)
        if arcana == [0, 1, 2]:
            return "愚者的旅程", 2
        if arcana == [19, 20, 21]:
            return "终末三重", 3
        if 13 in arcana and 16 in arcana:
            return "死神与塔", 2
        if 18 in arcana and 19 in arcana:
            return "日月同辉", 2
        if (arcana[1] == arcana[0] + 1
                and arcana[2] == arcana[1] + 1):
            return "命运三连", 1
        if 10 in arcana:
            return "命运之轮", 1
        return None, 0

    # 说明：推自己每轮次内每用 2 次，费用 +1（1, 1, 2, 2, 3 ...）。
    # 作用：读取技能费用，再现按本轮使用次数涨价。
    # 输入：kind 操作或事件类型。
    # 输出：所需星辰数量。
    def skill_cost(self, kind):
        cost = int(SKILL_COST[kind])
        if kind == "push":
            cost += int(self.current_player().push_uses) // 2
        return cost

    # 作用：检查当前阶段、技能使用状态及星辰是否允许施放。
    # 输入：kind 操作或事件类型。
    # 输出：是否允许施放的布尔值。
    def can_use(self, kind):
        return bool(self.usable_skills().get(kind))

    # 作用：消耗星辰并将当前玩家插入行动队首。
    # 输入：无。
    # 输出：施放是否成功的布尔值。
    def skill_push(self):
        if not self.can_use("push"):
            return False
        player = self.current_player()
        cost = self.skill_cost("push")
        player.spend_dust(cost)
        player.push_uses += 1
        self.queue.appendleft(player.index)
        self._queue_visual_event("insert")
        self._log(f"{player.name}使用再现, 额外行动一次（星辰-{cost}）",
                  kind="skill", skill="push", name=player.name)
        self._record_state("再现")
        return True

    # 作用：消耗免费次数或星辰，窥视指定位置并更新私人记忆。
    # 输入：position 牌位置。
    # 输出：窥视牌值；无法施放为 None。
    def skill_peek(self, position):
        if not self.can_use("peek"):
            return None
        if not self.judge.board.is_playable(position):
            return None
        player = self.current_player()
        if player.free_peeks > 0:
            player.free_peeks -= 1
            free = True
        else:
            player.spend_dust(SKILL_COST["peek"])
            free = False
        value = self.judge.board.value_at(position)
        self.last_peek = (position, value)
        # 窥视是私密的：只有自己知道；U -> D，P 组整组推成 D。
        player.memory.peek(position, value)
        self._log(f"{player.name}查看了一张牌"
                  + ("（免费）" if free else "（星辰-1）"),
                  kind="skill", skill="peek", name=player.name)
        self._record_state("窥视")
        return value

    # 作用：消耗星辰恢复当前玩家生命。
    # 输入：无。
    # 输出：施放是否成功的布尔值。
    def skill_heal(self):
        if not self.can_use("heal"):
            return False
        player = self.current_player()
        player.spend_dust(SKILL_COST["heal"])
        player.heal(2)
        self._log(f"{player.name}使用回复，HP+2（星辰-3）",
                  kind="skill", skill="heal", name=player.name)
        self._record_state("回复")
        return True

    # 作用：消耗星辰随机交换场上牌并清除所有人的记忆。
    # 输入：无。
    # 输出：施放是否成功的布尔值。
    def skill_shuffle(self):
        if not self.can_use("shuffle"):
            return False
        positions = [position for position in range(1, self.size + 1)
                     if self.judge.board.is_playable(position)]
        if len(positions) < 2:
            return False
        player = self.current_player()
        player.spend_dust(SKILL_COST["shuffle"])
        values = [self.judge.board.value_at(position)
                  for position in positions]
        self.rng.shuffle(values)
        current = [self.judge.board.value_at(position)
                   for position in positions]
        for index, position in enumerate(positions):
            if current[index] == values[index]:
                continue
            for other in range(index + 1, len(positions)):
                if current[other] != values[index]:
                    continue
                self.send_swap(position, positions[other])
                current[index], current[other] = (
                    current[other], current[index])
                break
        self._log(f"{player.name}使用洗牌，洗乱场上{len(positions)}张牌"
                  f"（星辰-5）", kind="skill", skill="shuffle", name=player.name)
        self._record_state("洗牌")
        # 整桌都换了位置：所有人的记忆作废（人机也要忘）。
        for other in self.players:
            other.memory.clear()
            forget = getattr(other.port.agent, "forget", None)
            if forget is not None:
                forget()
        return True

    # 作用：向裁判和魔女同步发送换牌效果并记录。
    # 输入：first、second 第二张牌标记。
    # 输出：换牌效果指令元组。
    def send_swap(self, first, second):
        code = ("s", "swap", first, second)
        self.judge.apply_effect(code)
        self.witch.apply_effect(code)
        self.effect_log.append(code)
        return code

    # 作用：按真实牌桌同步所有玩家已移除位置并修剪记忆。
    # 输入：无。
    # 输出：无（返回 None）。
    def _sync_ports(self):
        removed = self.removed_positions()
        for player in self.players:
            player.port.removed = set(removed)
            player.memory.prune(removed)

    # 作用：清空本次行动的两张选牌及牌值。
    # 输入：无。
    # 输出：无（返回 None）。
    def _reset_picks(self):
        self.first = self.second = None
        self.first_value = self.second_value = None

    # 作用：记录带展示信息的事件并限制日志长度。
    # 输入：text 文字、**presentation。
    # 输出：无（返回 None）。
    def _log(self, text, **presentation):
        text = str(text)
        self.events.append({"seq": self.event_seq, "text": text, **presentation})
        self.event_seq += 1
        del self.events[:-60]
        self.log.append(text)
        del self.log[:-8]

    # 作用：按存活人数或清桌后的生命值判定并结束对局。
    # 输入：无。
    # 输出：对局是否已结束的布尔值。
    def _check_winner(self):
        if self.over:
            return True
        alive = self.alive_players()
        if len(alive) <= 1:
            self._finish_game(alive[0].index if alive else None)
            return True
        if self.remaining() == 0:
            best = max(alive, key=lambda item: (item.hp, -item.index))
            self._finish_game(best.index)
            return True
        return False
