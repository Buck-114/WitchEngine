"""塔罗竞速 core：双方轮流翻牌、计分、命运牌和 claim 记录。

规则（基础版）：
- n 对牌，n >= 8；
- 两名玩家共用一个牌桌，轮流行动；
- 配对成功：普通牌 +1 分，命运牌 +2 分；
- 先到 4 分者获胜；
- 配对不连续，成功或失败都会换人；
- 魔女（发牌 / 换牌方）使用 swap=0.5 的简单档；
- 每名玩家保留自己已配对的牌，用于界面边缘展示和最终结算。

这里只做 core，不涉及 pygame；玩家端口和评测机都复用 classic。
"""
import random

from modes.classic.agent.greedy import make_player
from modes.classic.agent.greedy.player.tiers import (
    FULL_PLAYER_TIERS, make_player_agent)
from modes.classic.agent.manual import ManualPlayer
from modes.classic.agent.greedy.witch import WITCH_DIFFICULTIES
from modes.classic.judge.judge import Judge
from modes.classic.judge.ports import PlayerPort, create_witch
from modes.tarot_race.agent.tier_catalog import (
    MAX_RACE_AGENT_TIER, RACE_CLASSIC_TIER_COUNT, make_public_race_agent)
from modes.tarot_race.public_observer import PublicRaceObserver

TARGET_SCORE = 4
DEFAULT_N = 12
MIN_N = 8
WITCH_DIFFICULTY = 1
HUMAN, OPPONENT = 0, 1


# 作用：管理双人轮流翻牌、命运牌计分及胜负。
# 输入：n 卡牌对数、seed 随机种子、fate、opponent、difficulty、bot_tier 默认人机难度、human_seats 真人座位标记、bot_tiers 各座位人机难度、recorder 回放记录器、agent_controlled_human 真人座位由代理控制标记。
# 输出：TarotRaceGame 实例。
class TarotRaceGame:
    """双人塔罗竞速的 core。"""

    # 作用：初始化实例状态、配置及所需随机源。
    # 输入：n 卡牌对数、seed 随机种子、fate、opponent、difficulty、bot_tier 默认人机难度、human_seats 真人座位标记、bot_tiers 各座位人机难度、recorder 回放记录器、agent_controlled_human 真人座位由代理控制标记。
    # 输出：无（返回 None）。
    def __init__(self, n=DEFAULT_N, seed=0, fate=None,
                 opponent="random", difficulty=1, bot_tier=2,
                 human_seats=None, bot_tiers=None, recorder=None,
                 agent_controlled_human=False):
        if n < MIN_N:
            raise ValueError(f"塔罗竞速至少需要 {MIN_N} 对牌")
        self.n = int(n)
        self.size = 2 * self.n
        self.seed = seed
        self.deck = 1                    # 塔罗
        # Keep the legacy argument compatible; race rules always use D1.
        self.difficulty = WITCH_DIFFICULTY
        self.mode = "full"
        self.over = False
        self.won = False
        self.winner = None
        self.step_count = 0
        self.phase = "first"
        self.first = None
        self.second = None
        self.first_value = None
        self.second_value = None
        self.turn = HUMAN
        self.human_seats = (list(human_seats) if human_seats is not None
                            else [True, opponent == "human"])
        if len(self.human_seats) != 2:
            raise ValueError("塔罗竞速需要两个座位状态")
        self.bot_tiers = (list(bot_tiers) if bot_tiers is not None
                          else [bot_tier, bot_tier])
        self.bot_tiers = (self.bot_tiers + [bot_tier, bot_tier])[:2]
        self.bot_tiers = [max(0, min(MAX_RACE_AGENT_TIER, int(tier)))
                          for tier in self.bot_tiers]
        self.agent_controlled_human = bool(agent_controlled_human)
        self.public_observer = PublicRaceObserver(self.n)
        self.public_agents = [None, None]
        self.scores = [0, 0]
        self.claimed = [[], []]
        self.rng = random.Random(seed)
        self.recorder = recorder
        self.fate_value = fate if fate is not None else \
            self.rng.randint(1, self.n)

        self.judge = Judge(self.size, "full")
        players = []
        for seat in range(2):
            manual = (self.human_seats[seat] and not (
                self.agent_controlled_human and seat == HUMAN))
            manual = manual or (
                seat == 1 and opponent != "random" and human_seats is None)
            if manual:
                agent = ManualPlayer()
            elif self.bot_tiers[seat] >= RACE_CLASSIC_TIER_COUNT:
                agent = ManualPlayer()
                self.public_agents[seat] = make_public_race_agent(
                    self.bot_tiers[seat], seed=seed + 17 + seat * 31)
            else:
                tier_index = 1 + self.bot_tiers[seat]
                agent = make_player_agent(
                    FULL_PLAYER_TIERS[tier_index], self.n,
                    seed=seed + 17 + seat * 31, mode="full")
            players.append(PlayerPort(self.size, agent, removes_matched=True))
        self.players = tuple(players)

        difficulty_data = WITCH_DIFFICULTIES[self.difficulty]
        self.witch = create_witch(
            self.size, seed=seed, mode="full",
            search=difficulty_data.kind == "search",
            p_swap=difficulty_data.swap_probability,
            top_k=difficulty_data.top_k,
            blunder=difficulty_data.blunder,
            temperature=difficulty_data.temperature)
        self._begin_turn()

    # 作用：开始当前玩家回合并提交魔女的牌桌状态。
    # 输入：无。
    # 输出：无（返回 None）。
    def _begin_turn(self):
        arrays = self.witch.open_turn()
        if arrays is None:
            raise RuntimeError("魔女没有返回回合头数组")
        self.judge.submit(arrays)
        if self.recorder is not None:
            values = self.card_values()
            par = list(self.judge.board.par)
            self.recorder.move("witch", "open", values=values, par=par)
            self.recorder.judge_in("submit", values=values, par=par)
        self.phase = "first"

    # 作用：检查当前阶段及牌桌是否允许翻开指定位置。
    # 输入：position 牌位置。
    # 输出：能否翻牌的布尔值。
    def is_playable(self, position):
        if self.over or self.phase not in ("first", "second"):
            return False
        if self.phase == "second" and position == self.first:
            return False
        return self.judge.board.is_playable(position)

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
        if self.public_agents[self.turn] is None:
            self.players[self.turn].observe(value)
        if not second:
            self.first = position
            self.first_value = value
            self.phase = "second"
        else:
            self.second = position
            self.second_value = value
            self.phase = "settle"
        self.public_observer.reveal(
            self.turn, self.step_count, position, value)
        return value

    # 作用：接收真人选牌输入并通过玩家端口执行翻牌。
    # 输入：position 牌位置。
    # 输出：翻开的牌值；当前不能操作时为 None。
    def pick(self, position):
        """当前玩家点击：把点击塞进他的端口，再取位置。"""
        if self.over or self.phase not in ("first", "second"):
            return None
        if not self.human_seats[self.turn]:
            return None
        port = self.players[self.turn]
        port.agent.click(position)
        if self.phase == "first":
            actual = port.first()
            return self._after_pick(actual)
        actual = port.second()
        return self._after_pick(actual, second=True)

    # 作用：通过当前玩家端口自动选择并翻开下一张牌。
    # 输入：无。
    # 输出：位置、牌值和是否第二张的元组；无法翻牌时为 None。
    def auto_pick(self):
        """AI 玩家自动翻牌；返回 (位置, 牌值, 是否第二张)。"""
        if self.over:
            return None
        policy = self.public_agents[self.turn]
        if policy is not None:
            observation = self.public_observer.observe(self, TARGET_SCORE)
            position = policy.choose_action(observation)
            if position not in observation["legal_actions"]:
                raise RuntimeError("public race agent selected an illegal action")
            second = self.phase == "second"
            value = self._after_pick(position, second=second)
            return position, value, second
        port = self.players[self.turn]
        if self.phase == "first":
            position = port.first()
            value = self._after_pick(position)
            return position, value, False
        if self.phase == "second":
            position = port.second()
            value = self._after_pick(position, second=True)
            return position, value, True
        return None

    # 作用：结算两张牌的配对结果并更新对局阶段与记录。
    # 输入：无。
    # 输出：配对判定结果。
    def settle(self):
        if self.phase != "settle":
            raise RuntimeError("两张都翻完才能结算")
        verdict = self.judge.verdict()
        port = self.players[self.turn]
        pair = (self.first, self.second)
        if self.public_agents[self.turn] is None:
            port.result(verdict)
        elif verdict:
            port.removed.update(pair)
        self.public_observer.settle(bool(verdict), pair)
        if self.recorder is not None:
            self.recorder.judge_out("verdict", value=verdict,
                                    pair=list(pair))
        if verdict:
            other = self.players[1 - self.turn]
            other.removed.update(pair)
            mark = getattr(other.agent, "mark_removed", None)
            if mark is not None:
                mark(pair)
            value = self.first_value
            gain = 2 if value == self.fate_value else 1
            self.scores[self.turn] += gain
            self.claimed[self.turn].append(value)
        self.witch.close_turn(verdict, pair)
        if self.recorder is not None:
            self.recorder.move("witch", "close", verdict=verdict,
                               pair=list(pair))
            if self.judge.board is not None:
                values = self.card_values()
                par = list(self.judge.board.par)
                self.recorder.judge_out("board", values=values, par=par)
        self.step_count += 1
        if self.scores[self.turn] >= TARGET_SCORE:
            self.over = True
            self.winner = self.turn
            self.won = self.turn == HUMAN
            self.phase = "over"
            if self.recorder is not None:
                self.recorder.finish(
                    result={"winner": "player" if self.won else "opponent",
                            "score": self.score(),
                            "scores": list(self.scores),
                            "fate": self.fate_value,
                            "claimed": [list(values)
                                        for values in self.claimed]},
                    steps=self.step_count, score=self.score())
        else:
            self.turn = 1 - self.turn
            self._begin_turn()
        self.first = self.second = None
        self.first_value = self.second_value = None
        return verdict

    # 作用：读取当前牌桌的牌值副本。
    # 输入：无。
    # 输出：牌值序列副本。
    def card_values(self):
        # 和 MainGame 一样，返回魔女手里的当前数组；不要用 judge.board：
        # 第二次 submit 已经在评测机内部结算，配对的牌会立刻变成 -1，
        # 场景若拿这份数组同步牌面，会把刚翻开的牌突然画成另一张。
        return list(self.witch.agent.values)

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

    # 作用：统计场上尚未移除的牌数。
    # 输入：无。
    # 输出：剩余牌数。
    def remaining(self):
        return len(self.players[HUMAN].active_positions)

    # 作用：读取当前座位是否为真人。
    # 输入：无。
    # 输出：是否真人的布尔值。
    def current_is_human(self):
        return bool(self.human_seats[self.turn])

    # 作用：将真人座位替换为确定性人机并同步已移除牌。
    # 输入：index 下标、seed 随机种子、tier 难度档位。
    # 输出：是否完成接管的布尔值。
    def take_over(self, index, seed=None, tier=None):
        """Replace a disconnected human seat with its configured bot."""
        if index not in range(len(self.players)) or not self.human_seats[index]:
            return False
        bot_tier = self.bot_tiers[index] if tier is None else int(tier)
        bot_tier = max(0, min(MAX_RACE_AGENT_TIER, bot_tier))
        self.bot_tiers[index] = bot_tier
        agent_seed = (self.seed if seed is None else seed) + index * 17
        if bot_tier >= RACE_CLASSIC_TIER_COUNT:
            agent = ManualPlayer()
            self.public_agents[index] = make_public_race_agent(
                bot_tier, seed=agent_seed)
            known_removed = self.public_observer.state.removed
        else:
            tier_index = 1 + bot_tier
            agent = make_player_agent(
                FULL_PLAYER_TIERS[tier_index], self.n,
                seed=agent_seed, mode="full")
            self.public_agents[index] = None
            known_removed = self.removed_positions()
        port = PlayerPort(self.size, agent, removes_matched=True)
        port.removed = set(known_removed)
        players = list(self.players)
        players[index] = port
        self.players = tuple(players)
        self.human_seats[index] = False
        return True

    # 作用：指定座位认输，判另一座位获胜并结束回放。
    # 输入：index 下标。
    # 输出：是否处理退出的布尔值。
    def forfeit(self, index):
        """End the match with the other seat winning."""
        if self.over or index not in range(len(self.players)):
            return False
        winner = 1 - index
        self.over = True
        self.phase = "over"
        self.winner = winner
        self.won = winner == HUMAN
        if self.recorder is not None:
            self.recorder.finish(
                result={"winner": "player" if self.won else "opponent",
                        "score": self.score(), "scores": list(self.scores),
                        "fate": self.fate_value,
                        "claimed": [list(values) for values in self.claimed]},
                steps=self.step_count, score=self.score())
        return True

    # 作用：汇总双方得分。
    # 输入：无。
    # 输出：双方得分之和。
    def score(self):
        return sum(self.scores)

    # 作用：生成得分、胜者、回合、命运牌及已收牌摘要。
    # 输入：无。
    # 输出：对局结果字典。
    def result(self):
        return {
            "scores": list(self.scores),
            "winner": self.winner,
            "turns": self.step_count,
            "fate": self.fate_value,
            "claimed": [list(values) for values in self.claimed],
        }
