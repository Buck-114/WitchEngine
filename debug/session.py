"""调试会话：按评测机协议单步推进一局。

会话不依赖 GUI，方便测试；窗口只负责把它的状态画出来。双方各自只记录
自己能看到的输入输出：

* player：自己的 ind、评测机返回的值、判定；
* witch：玩家选的 ind、自己提交的数组、判定。
"""
from modes.classic.agent.greedy.player import make_curve
from modes.classic.agent.manual import ManualInputRequired
from modes.classic.judge.judge import Board, IllegalInput, Judge
from modes.classic.judge.ports import create_player, create_witch


# 作用：解析种子序列，支持逗号/空格分隔和 a-b 范围。
# 输入：text 例如 "0,1,2-4"。
# 输出：种子列表。
def parse_seeds(text):
    seeds = []
    for token in text.replace(",", " ").split():
        if "-" in token:
            start_text, end_text = token.split("-", 1)
            start = int(start_text)
            end = int(end_text)
            if start < 0 or end < start:
                raise ValueError(f"非法种子范围：{token}")
            seeds.extend(range(start, end + 1))
        else:
            seed = int(token)
            if seed < 0:
                raise ValueError(f"种子不能为负：{seed}")
            seeds.append(seed)
    if not seeds:
        raise ValueError("种子序列不能为空")
    return seeds


# 作用：把数组格式化成魔女提交时的两行。
# 输入：values / par 长度 size+1 的数组。
# 输出：两行文本，每行位置 1..2n 的值用空格分隔。
def format_array(values, par):
    return (
        "val  " + " ".join(str(value) for value in values[1:])
        + "\npar  " + " ".join(str(partner) for partner in par[1:])
    )


# 作用：把 agent 状态格式化成 pos / val / par 三行。
# 输入：values 牌值数组；par 配对数组；removed 已取走位置；
#       known 已知值（player 侧用，未知位置显示 ?）。
# 输出：三行文本。
def format_state(values, par, removed=(), known=None):
    removed = set(removed)
    value_cells = []
    par_cells = []
    for position in range(1, len(values)):
        if position in removed:
            value_cells.append("-1")
            par_cells.append("-1")
            continue
        if known is None:
            value_cells.append(str(values[position]))
        else:
            value_cells.append(str(known.get(position, "?")))
        par_cells.append(str(par[position]))
    return (
        "pos  " + " ".join(str(p) for p in range(1, len(values)))
        + "\nval  " + " ".join(value_cells)
        + "\npar  " + " ".join(par_cells)
    )


# 作用：调试会话。
# 输入：n（n）、玩法或模式（mode）、seed（seed）、player_kind（player_kind）、witch_kind（witch_kind）、forget_a（forget_a）、forget_b（forget_b）、forget_k（forget_k）、p_swap（p_swap）、search（search）、top_k（top_k）、blunder（blunder）、temperature（temperature）、max_turns（max_turns）。
# 输出：DebugSession实例。
class DebugSession:
    """持有评测机与两个端口，按 head/pick/array 五步推进一回合。"""

    # 作用：执行__init__对应的操作。
    # 输入：n（n）、玩法或模式（mode）、seed（seed）、player_kind（player_kind）、witch_kind（witch_kind）、forget_a（forget_a）、forget_b（forget_b）、forget_k（forget_k）、p_swap（p_swap）、search（search）、top_k（top_k）、blunder（blunder）、temperature（temperature）、max_turns（max_turns）。
    # 输出：无（初始化对象状态）。
    def __init__(self, n=4, mode="full", seed=0, player_kind="greedy",
                 witch_kind="greedy", forget_a=None, forget_b=6,
                 forget_k=1.2, p_swap=0.5, search=False, top_k=1,
                 blunder=0.0, temperature=0.0,
                 max_turns=200):
        self.n = n
        self.size = 2 * n
        self.mode = mode
        self.seed = seed
        self.player_kind = player_kind
        self.witch_kind = witch_kind
        self.forget_a = forget_a
        self.forget_b = forget_b
        self.forget_k = forget_k
        self.forget_probability = (
            None if forget_a is None
            else make_curve(forget_a, forget_b, forget_k, self.size))
        self.search = search
        self.top_k = top_k
        self.blunder = blunder
        self.temperature = temperature
        self.swap_probability = p_swap
        self.max_turns = max_turns
        self.reset()

    # 作用：重置整局。
    # 输入：无。
    # 输出：None。
    def reset(self):
        self.judge = Judge(self.size, self.mode)
        self.player = create_player(
            self.mode, self.size, self.seed,
            forget_probability=self.forget_probability,
            kind=self.player_kind)
        self.witch = create_witch(
            self.size, p_swap=self.swap_probability, seed=self.seed,
            mode=self.mode, kind=self.witch_kind,
            search=self.search, top_k=self.top_k,
            blunder=self.blunder, temperature=self.temperature)
        self.phase = "head"       # head / pick1 / array1 / pick2 / array2
        self.turn = 0
        self.first = None
        self.second = None
        self.done = False
        self.waiting = None       # player / witch：等待手操
        self.result_text = None
        self.logs = {"player": [], "witch": []}
        # 手操玩家没有 agent 记忆，窗口自己记一份可视状态。
        self.player_known = {}
        self.player_par = [0] * (self.size + 1)
        self.player_removed = set()

    # 作用：默认初始数组（手操魔女第一次提交时用）。
    # 输入：无。
    # 输出：(values, par)。
    def default_board(self):
        values = [0] + [value for value in range(1, self.n + 1)
                        for _ in range(2)]
        return values, [0] * (self.size + 1)

    # ---------- 日志 ----------
    # 作用：追加一条某一侧可见的事件。
    # 输入：side player / witch；text 文本。
    # 输出：None。
    def log(self, side, text):
        self.logs[side].append(f"[{self.turn}] {text}")

    # 作用：追加一份数组（两行）。
    # 输入：side；label 说明；values / par 数组。
    # 输出：None。
    def log_array(self, side, label, values, par):
        self.logs[side].append(
            f"[{self.turn}] {label}\n{format_array(values, par)}")

    # 作用：某一侧的完整日志。
    # 输入：side。
    # 输出：字符串。
    def logs_text(self, side):
        return "\n\n".join(self.logs[side]) if self.logs[side] else "（暂无）"

    # ---------- 状态显示 ----------
    # 作用：玩家侧 agent 状态（只知道翻过的值）。
    # 输入：无。
    # 输出：pos / val / par 三行文本。
    def player_state_text(self):
        if self.player_kind == "manual":
            known = self.player_known
            par = self.player_par
            removed = self.player_removed
        else:
            agent = self.player.agent
            known = getattr(agent, "known_values", {})
            par = getattr(agent, "pair_map", [0] * (self.size + 1))
            removed = self.player.removed
        return format_state(
            [0] * (self.size + 1), par, removed=removed, known=known)

    # 作用：魔女侧 agent 状态（知道全部）。
    # 输入：无。
    # 输出：pos / val / par 三行文本。
    def witch_state_text(self):
        if self.witch_kind == "greedy":
            values = self.witch.agent.values
            par = self.witch.agent.par
        elif self.judge.board is not None:
            values = self.judge.board.values
            par = self.judge.board.par
        else:
            values, par = self.default_board()
        return format_state(values, par)

    # 作用：手操魔女编辑器的初始内容。
    # 输入：无。
    # 输出：两行文本（val / par，不含下标 0）。
    def witch_input_text(self):
        if self.judge.board is not None:
            values = self.judge.board.values
            par = self.judge.board.par
        else:
            values, par = self.default_board()
        return (
            " ".join(str(value) for value in values[1:])
            + "\n" + " ".join(str(partner) for partner in par[1:]))

    # 作用：当前下一步的说明。
    # 输入：无。
    # 输出：字符串。
    def status(self):
        if self.result_text:
            return self.result_text
        if self.waiting == "player":
            return "等待玩家手操：输入 ind"
        if self.waiting == "witch":
            return "等待魔女手操：提交数组"
        return {
            "head": "下一步：魔女提交回合头数组",
            "pick1": "下一步：玩家选第一张",
            "array1": "下一步：魔女基于 ind1 提交数组",
            "pick2": "下一步：玩家选第二张",
            "array2": "下一步：魔女基于 ind2 提交数组",
        }.get(self.phase, self.phase)

    # ---------- 单步 ----------
    # 作用：推进一个协议步骤。
    # 输入：无。
    # 输出：状态字符串。
    def step(self):
        if self.done:
            return self.status()
        if self.waiting:
            return self.status()
        try:
            if self.phase == "head":
                self._step_head()
            elif self.phase == "pick1":
                self._step_pick1()
            elif self.phase == "array1":
                self._step_array1()
            elif self.phase == "pick2":
                self._step_pick2()
            elif self.phase == "array2":
                self._step_array2()
        except ManualInputRequired as error:
            side = self._side_for_phase()
            self.waiting = side
            self.log(side, f"等待手操：{error}")
        except (IllegalInput, ValueError) as error:
            side = self._side_for_phase()
            self.log(side, f"输入不合法：{error}")
            if self._is_manual(side):
                self.waiting = side
            else:
                self.done = True
                self.result_text = f"错误：{error}"
        return self.status()

    # 作用：连续推进到本回合结束（或等待手操）。
    # 输入：无。
    # 输出：状态字符串。
    def run_turn(self):
        start_turn = self.turn
        for _ in range(12):
            if self.done or self.waiting:
                break
            self.step()
            if self.turn != start_turn or self.done or self.waiting:
                break
        return self.status()

    # 作用：一直推进到本局结束（或等待手操）。
    # 输入：无。
    # 输出：状态字符串。
    def run_all(self):
        for _ in range(self.max_turns * 6 + 10):
            if self.done or self.waiting:
                break
            self.step()
        return self.status()

    # 作用：根据当前阶段判断该谁行动。
    # 输入：无。
    # 输出：player / witch。
    def _side_for_phase(self):
        return "player" if self.phase in ("pick1", "pick2") else "witch"

    # 作用：某一侧是否手操。
    # 输入：side。
    # 输出：布尔。
    def _is_manual(self, side):
        return (self.player_kind if side == "player"
                else self.witch_kind) == "manual"

    # 作用：回合头：魔女交数组。
    # 输入：无。
    # 输出：None。
    def _step_head(self):
        board = self.judge.submit(self.witch.open_turn())
        self.log_array("witch", "提交回合头数组",
                       board.values, board.par)
        self.phase = "pick1"

    # 作用：玩家选第一张。
    # 输入：无。
    # 输出：None。
    def _step_pick1(self):
        self.first = self.player.first()
        self.judge.pick(self.first)
        self.log("player", f"给出 ind1={self.first}")
        self.phase = "array1"

    # 作用：魔女基于 ind1 交数组，评测机返回值。
    # 输入：无。
    # 输出：None。
    def _step_array1(self):
        board = self.judge.submit(self.witch.after_pick(self.first))
        value = self.judge.value()
        self.player.observe(value)
        self.log_array(
            "witch", f"玩家选 {self.first} 后提交数组",
            board.values, board.par)
        self.log("player", f"评测机返回 val[{self.first}]={value}")
        if self.player_kind == "manual":
            self.player_known[self.first] = value
        self.phase = "pick2"

    # 作用：玩家选第二张。
    # 输入：无。
    # 输出：None。
    def _step_pick2(self):
        self.second = self.player.second()
        self.judge.pick(self.second)
        self.log("player", f"给出 ind2={self.second}")
        self.phase = "array2"

    # 作用：魔女基于 ind2 交数组，返回值并判定。
    # 输入：无。
    # 输出：None。
    def _step_array2(self):
        board = self.judge.submit(self.witch.after_pick(self.second))
        value = self.judge.value()
        self.player.observe(value)
        self.log_array(
            "witch", f"玩家选 {self.second} 后提交数组",
            board.values, board.par)
        self.log("player", f"评测机返回 val[{self.second}]={value}")
        if self.player_kind == "manual":
            self.player_known[self.second] = value

        verdict = self.judge.verdict()
        self.player.result(verdict)
        self.witch.close_turn(verdict, (self.first, self.second))
        self._update_manual_player(verdict, self.first, self.second)

        mark = "配对成功" if verdict else "配对失败"
        self.log("player", f"判定：{mark}")
        self.log("witch", f"判定：{mark}")
        self.turn += 1

        if self.judge.finished or self.witch.finished():
            self.done = True
            if self.mode == "single" and self.judge.finished:
                self.result_text = f"单次配对成功，共 {self.turn} 回合"
            else:
                self.result_text = f"全部清空，共 {self.turn} 回合"
            self.log("player", f"本局结束：{self.result_text}")
            self.log("witch", f"本局结束：{self.result_text}")
        elif self.turn >= self.max_turns:
            self.done = True
            self.result_text = f"达到回合上限（{self.max_turns}）"
            self.log("player", f"本局结束：{self.result_text}")
            self.log("witch", f"本局结束：{self.result_text}")
        else:
            self.phase = "head"

    # 作用：更新手操玩家的可见状态（agent 记忆的替代）。
    # 输入：verdict 判定；first / second 本回合位置。
    # 输出：None。
    def _update_manual_player(self, verdict, first, second):
        if self.player_kind != "manual":
            return
        if verdict:
            if self.mode == "full":
                self.player_removed.update((first, second))
                self.player_par[first] = -1
                self.player_par[second] = -1
            return
        for position in (first, second):
            partner = self.player_par[position]
            if partner not in (0, -1, position):
                self.player_par[partner] = partner
        self.player_par[first] = second
        self.player_par[second] = first

    # ---------- 手操输入 ----------
    # 作用：提交手操玩家的位置。
    # 输入：position 位置。
    # 输出：(是否成功, 说明)。
    def submit_manual_player(self, position):
        if self.player_kind != "manual" or self.waiting != "player":
            return False, "现在不需要玩家手操"
        self.player.agent.click(position)
        self.waiting = None
        self.log("player", f"手操输入 ind={position}")
        return True, self.step()

    # 作用：提交手操魔女的数组。
    # 输入：values / par 长度 size+1 的数组。
    # 输出：(是否成功, 说明)。
    def submit_manual_witch(self, values, par):
        if self.witch_kind != "manual" or self.waiting != "witch":
            return False, "现在不需要魔女手操"
        try:
            board = Board(values, par)
        except IllegalInput as error:
            self.log("witch", f"手操数组不合法：{error}")
            return False, str(error)
        self.witch.agent.submit(board.values, board.par)
        self.waiting = None
        return True, self.step()
