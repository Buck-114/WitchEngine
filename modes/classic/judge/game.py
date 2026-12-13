"""主游戏的引擎接入：把评测机 + 玩家端口 + 魔女端口包成一步一调用。

界面只和这两个类打交道，不再直接碰评测机：

* ``MainGame``（玩家当人）：``pick(position)`` 翻一张、``settle()`` 结算；
* ``WitchGame``（玩家当魔女）：AI 玩家选位，人类决定这次换不换、换哪张；
  ``ai_pick()`` / ``swap_candidates()`` / ``choose_swap()`` / ``reveal()`` /
  ``settle()``。

主游戏的玩家端口用 ``kind="manual"``：界面把点击塞进 ``player.agent.click``，
端口负责校验（位置在场上、两张不同），和手操占位走同一套输入输出。
魔女模式反过来：玩家端口是 AI（``PlayerPort`` + 玩家档 agent），人类侧由
界面直接算数组、交给评测机校验。
"""
import random

from modes.classic.agent.greedy.player.tiers import make_player_agent, player_tiers
from modes.classic.agent.greedy.witch import WITCH_DIFFICULTIES
from modes.classic.judge.judge import Judge
from modes.classic.judge.ports import PlayerPort, create_player, create_witch
from scoring import player_score, witch_score



# 作用：一局单次配对：谁先配成一对谁赢，步数超过上限算输。
# 输入：n 卡牌对数；difficulty 难度档位下标；seed 随机种子；obs_time 观察秒数；strict 是否严格计时；mode 游戏或配对模式；deck 牌组样式；witch 魔女端口；recorder 可选回放记录器；agent_match 是否由代理代选
# 输出：MainGame 实例。
class MainGame:
    """一局单次配对：谁先配成一对谁赢，步数超过上限算输。"""

    # 作用：开一局。
    # 输入：n 卡牌对数；difficulty 难度档位下标；seed 随机种子；obs_time 观察秒数；strict 是否严格计时；mode 游戏或配对模式；deck 牌组样式；witch 魔女端口；recorder 可选回放记录器；agent_match 是否由代理代选
    # 输出：无。
    def __init__(self, n, difficulty=4, seed=0, obs_time=2.0,
                 strict=False, mode="single", deck=0, witch=None,
                 recorder=None, agent_match=False):
        self.n = n
        self.size = 2 * n
        self.mode = mode
        self.difficulty = difficulty
        self.seed = seed
        self.obs_time = obs_time
        self.strict = strict
        self.deck = deck
        self.recorder = recorder
        self.agent_match = bool(agent_match)
        self._timeout_rng = random.Random(seed + 7919)

        self.judge = Judge(self.size, self.mode)
        self.player = create_player(self.mode, self.size, seed,
                                    kind="manual")
        self.input_agent = (create_player(self.mode, self.size, seed + 1)
                            if self.agent_match else None)
        self.witch = witch if witch is not None else self._create_witch()
        self.pending = None       # 等对手回应时记下的 (哪一张, 位置)
        self.phase = "head"       # head / first / second / settle / over
        self.resume_head()

        self.step_count = 0
        self.won = False
        self.over = False
        self.first = None
        self.first_value = None
        self.second = None
        self.second_value = None

    # 作用：回合头数组到了就交给判定机；没到就留在 head 相位等。
    # 输入：无。
    # 输出：布尔（是否已就绪）。
    def resume_head(self):
        if self.phase != "head":
            return True
        arrays = self.witch.open_turn()
        if arrays is None:
            return False
        values, par = arrays
        if self.recorder is not None:
            self.recorder.move("witch", "open", values=list(values),
                               par=list(par))
            self.recorder.judge_in("submit", values=list(values),
                                   par=list(par))
        self.judge.submit(arrays)
        self.phase = "first"
        return True

    # 作用：按难度档位建魔女。
    # 输入：无。
    # 输出：WitchPort。
    def _create_witch(self):
        difficulty = WITCH_DIFFICULTIES[self.difficulty]
        return create_witch(
            self.size, seed=self.seed, mode=self.mode,
            search=difficulty.kind == "search",
            p_swap=difficulty.swap_probability,
            top_k=difficulty.top_k,
            blunder=difficulty.blunder,
            temperature=difficulty.temperature)

    # 作用：这个位置现在能不能点。
    # 输入：position 卡牌位置
    # 输出：布尔。
    def is_playable(self, position):
        if self.over or self.phase in ("settle", "head"):
            return False
        if self.phase == "second" and position == self.first:
            return False
        return self.judge.board.is_playable(position)

    # 作用：超时时按固定随机种子选择合法牌位。
    # 输入：无。
    # 输出：随机可翻位置；无可选位置时为 None。
    def timeout_position(self):
        """Return a seeded random legal position for timeout automation."""
        positions = [position for position in range(1, self.size + 1)
                     if self.is_playable(position)]
        return self._timeout_rng.choice(positions) if positions else None

    # 作用：查询代理下一步选位，不执行翻牌。
    # 输入：无。
    # 输出：代理建议的位置；当前不可选时为 None。
    def agent_position(self):
        """Return the agent's next position without applying a game action."""
        if self.input_agent is None or self.pending is not None:
            return None
        if self.phase == "first":
            return self.input_agent.first()
        if self.phase == "second":
            return self.input_agent.second()
        return None

    # 作用：玩家点一个位置（第一张或第二张）。
    # 输入：position 卡牌位置
    # 输出：这一张展示的牌值；None = 对手还没回应（下一帧用 resume 继续）。
    def pick(self, position):
        if self.pending is not None:
            return self._finish_pick()
        if self.phase == "first":
            return self._pick_first(position)
        if self.phase == "second":
            return self._pick_second(position)
        raise RuntimeError("现在不能选牌")

    # 作用：等待中的请求有回应了吗（场景每帧调）。
    # 输入：无。
    # 输出：牌值或 None。
    def resume(self):
        if self.pending is None:
            return None
        return self._finish_pick()

    # 作用：翻第一张。
    # 输入：position 卡牌位置；selected 是否已提交选位
    # 输出：揭示的牌值；等待回应时为 None。
    def _pick_first(self, position, selected=False):
        if not selected:
            self.player.agent.click(position)
            position = self.player.first()
        if self.recorder is not None:
            self.recorder.move("player", "pick", which="first",
                               pos=position)
            self.recorder.judge_in("pick", pos=position)
        self.judge.pick(position)
        self.pending = ("first", position)
        return self._finish_pick()

    # 作用：翻第二张。
    # 输入：position 卡牌位置；selected 是否已提交选位
    # 输出：揭示的牌值；等待回应时为 None。
    def _pick_second(self, position, selected=False):
        if not selected:
            self.player.agent.click(position)
            position = self.player.second()
        if self.recorder is not None:
            self.recorder.move("player", "pick", which="second",
                               pos=position)
            self.recorder.judge_in("pick", pos=position)
        self.judge.pick(position)
        self.pending = ("second", position)
        return self._finish_pick()

    # 作用：拿到魔女的数组后收尾这张牌（本地立即就绪，联机可能要等）。
    # 输入：无。
    # 输出：牌值或 None。
    def _finish_pick(self):
        which, position = self.pending
        arrays = self.witch.after_pick(position)
        if arrays is None:
            return None
        self.pending = None
        values, par = arrays
        if self.recorder is not None:
            self.recorder.move("witch", "reveal", pos=position,
                               values=list(values), par=list(par))
            self.recorder.judge_in("submit", values=list(values),
                                   par=list(par))
        self.judge.submit(arrays)
        value = self.judge.value()
        if self.recorder is not None:
            self.recorder.judge_out("value", pos=position, value=value)
        self.player.observe(value)
        if self.input_agent is not None:
            self.input_agent.observe(value)
        if which == "first":
            self.first = position
            self.first_value = value
            self.phase = "second"
        else:
            self.second = position
            self.second_value = value
            self.phase = "settle"
        return value

    # 作用：保存对局结果并结束回放记录。
    # 输入：无。
    # 输出：无。
    def _finish_recording(self):
        if self.recorder is not None:
            self.recorder.finish(
                result={"winner": "player" if self.won else "witch"},
                steps=self.step_count, score=self.score())

    # 没有回合上限——单次配成一对 / 完全清空整桌就结束，只看这局 拿了多少分。下一回合的开局数组没到就停在 head 相位。
    # 作用：结算本回合：收判定、结算端口、判结束、开下一回合。
    # 输入：无。
    # 输出：判定 1 / 0。
    def settle(self):
        if self.phase != "settle":
            raise RuntimeError("两张都翻完才能结算")
        verdict = self.judge.verdict()
        if self.recorder is not None:
            self.recorder.judge_out("verdict", value=verdict,
                                    pair=[self.first, self.second])
        self.player.result(verdict)
        if self.input_agent is not None:
            self.input_agent.result(verdict)
        self.witch.close_turn(verdict, (self.first, self.second))
        if self.recorder is not None:
            self.recorder.move("witch", "close", verdict=verdict,
                               pair=[self.first, self.second])
        self.step_count += 1
        if self.mode == "single":
            self.won = self.judge.finished
        else:
            self.won = self.remaining() == 0
        self.over = self.won
        if self.recorder is not None and self.judge.board is not None:
            self.recorder.judge_out("board",
                                    values=list(self.judge.board.values),
                                    par=list(self.judge.board.par))
        if self.over:
            self.phase = "over"
            self._finish_recording()
        else:
            self.phase = "head"
            self.resume_head()
        return verdict

    # 作用：本回合翻出来的两张（结算前有效）。
    # 输入：无。
    # 输出：(第一张位置, 第二张位置) 或 None。
    def turn_pair(self):
        if self.first is None or self.second is None:
            return None
        return self.first, self.second

    # 作用：魔女当前数组里的牌值（下标 0 占位，-1 表示已取走）。
    # 输入：无。
    # 输出：列表。
    def card_values(self):
        return list(self.witch.agent.values)

    # 作用：场上还剩几个位置。
    # 输入：无。
    # 输出：int。
    def remaining(self):
        return len(self.witch.agent.active())

    # 联机时开局数组还没到，判定机也还没有 board，按“一个都没取走”算。
    # 作用：已被取走的位置（完全配对里画占位框用）。
    # 输入：无。
    # 输出：位置集合。
    def removed_positions(self):
        board = self.judge.board
        if board is None:
            return set()
        return {position for position in range(1, self.size + 1)
                if board.par[position] == -1}

    # 作用：已经消掉几对（完全配对）。
    # 输入：无。
    # 输出：int。
    def cleared_pairs(self):
        return len(self.removed_positions()) // 2

    # 作用：本局的得分（玩家模式；实际回合与理论回合的比值 × 参数难度）。
    # 输入：无。
    # 输出：float。
    def score(self):
        return player_score(self.mode, self.n, self.obs_time,
                            self.difficulty, self.step_count,
                            deck=self.deck, strict=self.strict)


# 作用：洗一副牌，par 全 0。
# 输入：n 卡牌对数；seed 随机种子
# 输出：(values, par)。
def _deal(n, seed):
    deck = [value for value in range(1, n + 1) for _ in range(2)]
    random.Random(seed + 1234).shuffle(deck)
    return [0] + deck, [0] * (2 * n + 1)


# 作用：人类当魔女：AI 玩家选位，人类决定这次换不换、换哪张。
# 输入：n 卡牌对数；difficulty 难度档位下标；seed 随机种子；mode 游戏或配对模式；reaction 换牌反应秒数；player 玩家代理或端口；recorder 可选回放记录器
# 输出：WitchGame 实例。
class WitchGame:
    """人类当魔女：AI 玩家选位，人类决定这次换不换、换哪张。

    人类能做的只有一件事：把 AI 选中的牌和场上另一张合法牌对换（也可以
    不换）。合法目标由 par 决定——确定牌不能动、配对组只能组内换、第二张
    时第一张和它的组被冻结——和 ``WitchAgent._swap_targets`` 同一套规则。

    AI 玩家是 ``player_tiers(mode)[difficulty]`` 那一档的贪心 agent；它只
    看得到翻开的牌值（``player.observe``），看不到魔女的牌面。
    """

    # 作用：开一局。
    # 输入：n 卡牌对数；difficulty 难度档位下标；seed 随机种子；mode 游戏或配对模式；reaction 换牌反应秒数；player 玩家代理或端口；recorder 可选回放记录器
    # 输出：无。
    def __init__(self, n, difficulty=2, seed=0, mode="single",
                 reaction=3.0, player=None, recorder=None):
        self.n = n
        self.size = 2 * n
        self.mode = mode
        self.difficulty = difficulty
        self.reaction = reaction
        self.recorder = recorder

        self.judge = Judge(self.size, self.mode)
        if player is None:
            tier = player_tiers(self.mode)[difficulty]
            player = PlayerPort(
                self.size, make_player_agent(tier, n, seed, self.mode),
                removes_matched=(self.mode == "full"))
        self.player = player
        self.values, self.par = _deal(n, seed)
        self.judge.submit((self.values, self.par))
        if self.recorder is not None:
            self.recorder.move("witch", "deal", values=list(self.values),
                               par=list(self.par))
            self.recorder.judge_in("submit", values=list(self.values),
                                   par=list(self.par))
        self._push_arrays()

        self.step_count = 0
        self.pending = None          # AI 这次选的位置
        self.first = None            # 本回合第一张的位置（第二张时冻结）
        self.second = None
        self.first_value = None
        self.second_value = None
        self.swapped = None          # 人类这次换到了哪张（None = 没换）
        self.ai_won = False
        self.over = False
        self.phase = "think"         # think / witch / over

    # 作用：交本回合头数组（上一回合结算后的状态）。
    # 输入：无。
    # 输出：无。
    def begin_turn(self):
        if self.recorder is not None:
            self.recorder.move("witch", "open", values=list(self.values),
                               par=list(self.par))
            self.recorder.judge_in("submit", values=list(self.values),
                                   par=list(self.par))
        self.judge.submit((self.values, self.par))
        self._push_arrays()

    # 作用：把当前数组推给远程玩家（本地 AI 端口没有这个方法，等于空操作）。
    # 输入：无。
    # 输出：无。
    def _push_arrays(self):
        push = getattr(self.player, "push_arrays", None)
        if push is not None:
            push(self.values, self.par)

    # 作用：AI 玩家选一个位置。
    # 输入：无。
    # 输出：位置。
    def ai_pick(self):
        if self.first is None:
            position = self.player.first()
            which = "first"
        else:
            position = self.player.second()
            which = "second"
        if position is None:          # 联机：对手还没选
            return None
        if self.recorder is not None:
            self.recorder.move("player", "pick", which=which, pos=position)
        self.pending = position
        self.swapped = None
        return position

    # 作用：这次人类可以点的位置（含 AI 选的位置本身 = 不换）。
    # 输入：无。
    # 输出：位置列表；空表示没有可换的牌。
    def swap_candidates(self):
        position = self.pending
        partner = self.par[position]
        if partner == position:
            candidates = []                       # 确定牌：值不能动
        elif partner in (0, -1):
            candidates = [position] + [
                other for other in range(1, self.size + 1)
                if other != position and self.par[other] == 0]
        else:
            candidates = [position, partner]
        frozen = set()
        if self.first is not None:
            frozen.add(self.first)
            partner = self.par[self.first]
            if partner not in (0, -1, self.first):
                frozen.add(partner)
        return [other for other in candidates if other not in frozen]

    # 作用：人类选一个对换目标（选 AI 选的位置本身 = 不换）。
    # 输入：target 换牌目标，None 表示不换
    # 输出：无。
    def choose_swap(self, target):
        if target not in self.swap_candidates():
            raise ValueError(f"位置 {target} 不能换")
        if target != self.pending:
            self.values[self.pending], self.values[target] = (
                self.values[target], self.values[self.pending])
            self.swapped = target
            if self.recorder is not None:
                self.recorder.move("witch", "swap", pos=self.pending,
                                   to=target,
                                   value=self.values[self.pending])
        elif self.recorder is not None:
            self.recorder.move("witch", "keep", pos=self.pending)

    # 作用：翻开 AI 选的位置（人类换过的值生效），返回展示的牌值。
    # 输入：无。
    # 输出：本次揭示的牌值。
    def reveal(self):
        position = self.pending
        if self.recorder is not None:
            self.recorder.judge_in("pick", pos=position)
        self.judge.pick(position)
        if self.recorder is not None:
            self.recorder.judge_in("submit", values=list(self.values),
                                   par=list(self.par))
        self.judge.submit((self.values, self.par))
        value = self.judge.value()
        if self.recorder is not None:
            self.recorder.judge_out("value", pos=position, value=value)
            self.recorder.move("witch", "reveal", pos=position,
                               value=value)
        self.player.observe(value)
        self._push_arrays()
        if self.first is None:
            self.first = position
            self.first_value = value
        else:
            self.second = position
            self.second_value = value
        self.pending = None
        return value

    # 没有回合上限——AI 配成（单次）或清空（完全）这局就结束， 魔女拿了多少分只看拖了多久。
    # 作用：第二张翻开之后结算：收判定、结算端口、判结束。
    # 输入：无。
    # 输出：判定 1 / 0。
    def settle(self):
        verdict = self.judge.verdict()
        if self.recorder is not None:
            self.recorder.judge_out("verdict", value=verdict,
                                    pair=[self.first, self.second])
        self.player.result(verdict)
        if self.recorder is not None:
            self.recorder.move("witch", "close", verdict=verdict,
                               pair=[self.first, self.second])
        self.step_count += 1
        # 评测机的状态（成组 / 取走）就是下一回合的数组。
        self.values = list(self.judge.board.values)
        self.par = list(self.judge.board.par)
        if self.recorder is not None:
            self.recorder.judge_out("board", values=list(self.values),
                                    par=list(self.par))
        self.first = None
        self.second = None
        self.first_value = None
        self.second_value = None
        if self.mode == "single":
            self.ai_won = bool(verdict)
        else:
            self.ai_won = self.remaining() == 0
        self.over = self.ai_won
        if self.over:
            self.phase = "over"
            if self.recorder is not None:
                self.recorder.finish(
                    result={"winner": "player" if self.ai_won else "witch"},
                    steps=self.step_count, score=self.score())
        return verdict

    # 作用：场上还剩几个位置。
    # 输入：无。
    # 输出：场上剩余位置数。
    def remaining(self):
        return sum(1 for position in range(1, self.size + 1)
                   if self.par[position] != -1)

    # 作用：魔女（人类）看得到的全部牌值。
    # 输入：无。
    # 输出：当前牌值列表副本。
    def card_values(self):
        return list(self.values)

    # 作用：本局的得分（魔女模式；拖得越久、倍率越高分越高）。
    # 输入：无。
    # 输出：float。
    def score(self):
        return witch_score(self.mode, self.n, self.reaction,
                           self.difficulty, self.step_count)
