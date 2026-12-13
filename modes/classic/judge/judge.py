"""评测机：玩家与魔女通过它交互。

一回合的协议（数组由魔女给出，评测机负责存储与校验）：

    回合头：魔女交 (val, par) 数组          -> 校验（初始化 / 与上一份比较 / 移除规则）
    玩家给 ind1                            -> 评测机只记下位置
    魔女基于 ind1 交 (val, par) 数组        -> 校验（与上一份比较）
    评测机返回 val[ind1]
    玩家给 ind2
    魔女基于 ind2 交 (val, par) 数组        -> 校验（与上一份比较 / 保护第一张）
    评测机返回 val[ind2]
    评测机判定 val[ind1] == val[ind2] -> 1 / 0
    进入下一回合（下一份数组就是上一回合的“放回”）

对应接口：``pick(ind)`` -> ``submit(board)`` -> ``value()``；两次之后
``verdict()``。``read(ind, board)`` 是这三步的快捷写法。

数组约定
--------

* 位置是 ``1 .. size``（下标 0 不用），``size`` 一般是 2n。
* ``values[i]``：牌值；已取走的牌记 ``-1``。
* ``par[i]``：

  - ``-1``  已被取走
  - ``0``   未知
  - ``i``   已确定（值已知、搭档不在场）
  - ``j``   与 j 组成配对组（双向对称）

合法性
------

1. 第一份数组：``val`` 必须是「1..n 各两张」的排列（``size = 2n``），``par`` 全 0。
2. 之后每份数组与上一份比较：

   - ``par`` 为 ``i`` 的位置不可动（位置、值、par 都不能变）；
   - ``par`` 为 ``j``、``par[j] == i`` 的两个位置只允许「交换值」，par 结构不变；
   - ``par == 0`` 的位置可任意动；
   - 值的多重集必须保持不变（取走的牌除外）。

3. 回合头特判：若上一回合配对成功，这两张牌在本回合的数组里必须都是 ``-1``。
4. 玩家一回合里的两个 ind 不能相同。
"""


# 作用：非法输入异常。
# 输入：无。
# 输出：IllegalInput 实例。
class IllegalInput(Exception):
    """提交的下标 / 数组不合法。"""


# 作用：一张牌的 val + par 数组。
# 输入：values 牌值数组或位置取值表；par 配对状态数组
# 输出：Board 实例。
class Board:
    """``values`` 与 ``par`` 等长。"""

    # 作用：创建并做结构校验。
    # 输入：values 牌值数组或位置取值表；par 配对状态数组
    # 输出：无。
    def __init__(self, values, par):
        self.values = list(values)
        self.par = list(par)
        self.validate()

    # 作用：数组长度。
    # 输入：无。
    # 输出：int。
    def __len__(self):
        return len(self.values)

    # 作用：结构校验（长度、par 范围与对称性）。
    # 输入：无。
    # 输出：无。
    def validate(self):
        if len(self.values) != len(self.par):
            raise IllegalInput(
                f"val/par 长度不一致：{len(self.values)} vs {len(self.par)}")
        size = len(self.values) - 1
        for index, partner in enumerate(self.par):
            if index == 0:
                continue
            if not isinstance(partner, int) or not (-1 <= partner <= size):
                raise IllegalInput(
                    f"par[{index}]={partner} 越界（size={size}）")
            if partner in (0, -1, index):
                continue
            if self.par[partner] != index:
                raise IllegalInput(
                    f"par 不对称：par[{index}]={partner}，"
                    f"par[{partner}]={self.par[partner]}")

    # 作用：某个位置是否还在场上。
    # 输入：index 位置下标
    # 输出：布尔。
    def is_playable(self, index):
        return 1 <= index < len(self) and self.par[index] != -1

    # 作用：取某位置的牌值。
    # 输入：index 位置下标
    # 输出：牌值。
    def value_at(self, index):
        if not self.is_playable(index):
            raise IllegalInput(f"位置 {index} 不在场上")
        return self.values[index]


# 作用：统计非 -1 的牌值多重集。
# 输入：board 牌值与配对数组
# 输出：值 -> 个数。
def _multiset(board):
    counts = {}
    for index, value in enumerate(board.values):
        if index == 0 or value == -1:
            continue
        counts[value] = counts.get(value, 0) + 1
    return counts


# 作用：评测机。
# 输入：size 卡牌总数；mode 游戏模式
# 输出：Judge 实例。
class Judge:
    """按协议存数组、读值、判定。"""

    # 作用：创建评测机。
    # 输入：size 卡牌总数；mode 游戏模式
    # 输出：无。
    def __init__(self, size, mode="full"):
        self.size = size
        # full = 完全配对（配对后取走）；single = 单次配对（配成即结束）
        self.mode = mode
        self.finished = False
        self.board = None           # 当前存储的数组
        # init / pick1 / array1 / pick2 / array2 / head / over
        self.phase = "init"
        self.reads = []             # 本回合两次读取
        self.first_read = None      # 本回合第一张（用于中途保护）
        self.pending_ind = None     # 玩家给了位置，等魔女交数组
        self.last_value = None      # 最近一次提交数组后返回给玩家的值
        self.last_verdict = None
        self.turn = 0

    # 作用：魔女提交一份数组（回合头，或玩家给出 ind 后的数组）。
    # 输入：board 牌值与配对数组
    # 输出：存储后的 Board。
    def submit(self, board):
        board = board if isinstance(board, Board) else Board(*board)
        if len(board) != self.size + 1:
            raise IllegalInput(
                f"数组长度 {len(board)} 应为 size+1={self.size + 1}")
        if self.finished:
            raise IllegalInput("对局已经结束")

        if self.phase == "init":
            self._check_initial(board)
            self.board = board
            self.phase = "pick1"
            return board

        if self.phase == "head":
            self._check_transition(self.board, board)
            self._reset_turn()
            self.board = board
            self.phase = "pick1"
            return board

        if self.phase in ("array1", "array2"):
            self._check_transition(self.board, board)
            if self.phase == "array2":
                # 第二次读：第一张和它同组牌的值不能变
                self._check_first_protection(board)
            value = board.value_at(self.pending_ind)
            index = self.pending_ind
            self.board = board
            self.pending_ind = None
            self.last_value = value
            if self.phase == "array1":
                self.reads = [(index, value)]
                self.first_read = (index, value)
                self.phase = "pick2"
            else:
                self.reads.append((index, value))
                self.last_verdict = (
                    1 if self.reads[0][1] == value else 0)
                self._finish_turn()
                self.phase = "over" if self.finished else "head"
            return board

        if self.phase in ("pick1", "pick2"):
            raise IllegalInput("玩家还没给出 ind，魔女还不能交数组")
        raise IllegalInput(f"现在（{self.phase}）不接受魔女的数组")

    # 作用：清掉上一回合的读取状态。
    # 输入：无。
    # 输出：无。
    def _reset_turn(self):
        self.reads = []
        self.first_read = None
        self.pending_ind = None
        self.last_value = None
        self.last_verdict = None

    # 作用：初始化数组的规则。
    # 输入：board 牌值与配对数组
    # 输出：无。
    def _check_initial(self, board):
        values = board.values
        counts = {}
        for value in values[1:]:
            counts[value] = counts.get(value, 0) + 1
        pairs = self.size // 2
        if (list(values[:1]) != [0]
                or set(counts) != set(range(1, pairs + 1))
                or any(count != 2 for count in counts.values())):
            raise IllegalInput(
                f"初始 val 必须是 1..{pairs} 各两张的排列（下标 0 为 0）：{values}")
        if any(partner != 0 for partner in board.par):
            raise IllegalInput(f"初始 par 必须全 0：{board.par}")

    # 作用：与上一份数组比较，检查魔女这一步是否合法。
    # 输入：previous 上一份棋盘；board 牌值与配对数组
    # 输出：无。
    def _check_transition(self, previous, board):
        for index in range(1, self.size + 1):
            old_par = previous.par[index]
            new_par = board.par[index]
            if old_par == -1:
                if new_par != -1:
                    raise IllegalInput(f"位置 {index} 已取走，不能再出现")
                continue
            if old_par == index:
                # 已确定：位置、值、par 都不能变
                if new_par != index:
                    raise IllegalInput(
                        f"已确定的位置 {index} 的 par 被改成 {new_par}")
                if board.values[index] != previous.values[index]:
                    raise IllegalInput(
                        f"已确定的位置 {index} 的值被改动")
            elif old_par != 0:
                # 配对组：只允许交换值
                partner = old_par
                if index < partner:
                    continue
                if (board.par[index] != partner
                        or board.par[partner] != index):
                    raise IllegalInput(
                        f"配对组 {partner}-{index} 的结构被改动")
                old_pair = sorted([previous.values[partner],
                                   previous.values[index]])
                new_pair = sorted([board.values[partner],
                                   board.values[index]])
                if old_pair != new_pair:
                    raise IllegalInput(
                        f"配对组 {partner}-{index} 的值被改动"
                        f"（{old_pair} -> {new_pair}）")
            # 未知位置随意
        if _multiset(previous) != _multiset(board):
            raise IllegalInput(
                "牌值多重集发生变化："
                f"{_multiset(previous)} -> {_multiset(board)}")

    # 作用：中途数组的额外审查：第一张和它同组牌的值不能变。
    # 输入：board 牌值与配对数组
    # 输出：无。
    def _check_first_protection(self, board):
        if self.first_read is None:
            return
        index = self.first_read[0]
        protected = [index]
        partner = self.board.par[index]
        if partner not in (0, -1, index):
            protected.append(partner)
        for position in protected:
            if board.values[position] != self.board.values[position]:
                raise IllegalInput(
                    f"第一张 {index} 及其同组牌 {position} 的值不能变"
                    f"（{self.board.values[position]} -> "
                    f"{board.values[position]}）")

    # 作用：玩家给出本回合的 ind（只记位置，等魔女交数组）。
    # 输入：ind 位置下标
    # 输出：无。
    def pick(self, ind):
        if self.finished:
            raise IllegalInput("对局已经结束")
        if self.phase not in ("pick1", "pick2"):
            raise IllegalInput(f"现在（{self.phase}）不接受玩家的 ind")
        if not isinstance(ind, int) or not (1 <= ind <= self.size):
            raise IllegalInput(f"ind={ind} 越界（1..{self.size}）")
        if not self.board.is_playable(ind):
            raise IllegalInput(f"位置 {ind} 不在场上")
        if (self.phase == "pick2"
                and ind == self.reads[0][0]):
            raise IllegalInput(
                f"本回合两个 ind 不能相同（都是 {ind}）")
        self.pending_ind = ind
        self.last_value = None
        self.phase = "array1" if self.phase == "pick1" else "array2"

    # 作用：取最近一次魔女数组返回给玩家的值。
    # 输入：无。
    # 输出：牌值。
    def value(self):
        if self.last_value is None:
            raise IllegalInput("还没有可返回的牌值")
        return self.last_value

    # 作用：接收换牌类效果命令。 协议：第一个字符必须是 ``s``，第二个字符是操作码，后面是参数。 目前支持 ``("s", "swap", a, b)``。
    # 输入：code 效果命令
    # 输出：无。
    def apply_effect(self, code):
        if not code or code[0] != "s":
            raise IllegalInput(f"未知效果标识：{code!r}")
        if len(code) < 2:
            raise IllegalInput("效果命令缺少操作码")
        opcode = code[1]
        if opcode == "swap":
            if len(code) != 4:
                raise IllegalInput(f"swap 需要两个位置：{code!r}")
            return self.swap_positions(code[2], code[3])
        raise IllegalInput(f"未知效果操作码：{opcode!r}")

    # 作用：交换两张未取走牌的位置，不动 par 结构。
    # 输入：first 首个位置；second 次个位置或次张标记
    # 输出：无。
    def swap_positions(self, first, second):
        if self.board is None:
            raise IllegalInput("还没有牌桌")
        if first == second:
            raise IllegalInput("不能交换同一个位置")
        for position in (first, second):
            if not self.board.is_playable(position):
                raise IllegalInput(f"位置 {position} 不在场上")
        values = list(self.board.values)
        values[first], values[second] = values[second], values[first]
        self.board = Board(values, list(self.board.par))
        return self.board

    # 牌桌不变，只清掉这次未完成的读取状态，下一回合重新从 head 开始。
    # 作用：取消当前未完成的回合（玩家在翻第一张后直接结束回合）。
    # 输入：无。
    # 输出：无。
    def cancel_turn(self):
        self.reads = []
        self.first_read = None
        self.pending_ind = None
        self.last_value = None
        self.last_verdict = None
        self.phase = "head"

    # 作用：玩家给 ind、魔女交数组、评测机返回值的快捷写法。
    # 输入：ind 位置下标；board 牌值与配对数组
    # 输出：牌值。
    def read(self, ind, board):
        self.pick(ind)
        self.submit(board)
        return self.value()

    # 作用：两次读取之后返回 0 / 1。
    # 输入：无。
    # 输出：0 / 1。
    def verdict(self):
        if self.last_verdict is None:
            raise IllegalInput("本回合还没读满两次")
        return self.last_verdict

    # 作用：回合结束，更新状态并推进回合数。
    # 输入：无。
    # 输出：无。
    def _finish_turn(self):
        self._update_state()
        self.turn += 1

    # 作用：回合结束时的状态更新（原来对战规则里的那套）。
    # 输入：无。
    # 输出：无。
    def _update_state(self):
        first, second = self.reads[0][0], self.reads[1][0]
        values = list(self.board.values)
        par = list(self.board.par)
        if self.last_verdict == 1:
            if self.mode == "single":
                # 单次配对：配成即结束，不用取走
                self.finished = True
                self.board = Board(values, par)
                return
            # 配对成功：两张取走，原来的搭档变成确定
            for position in (first, second):
                partner = par[position]
                if partner not in (0, -1, position):
                    par[partner] = partner
                values[position] = -1
                par[position] = -1
        else:
            # 没配上：两张结成配对组，原来的搭档变成确定
            for position in (first, second):
                partner = par[position]
                if partner not in (0, -1, position):
                    par[partner] = partner
            par[first] = second
            par[second] = first
        self.board = Board(values, par)

    # 作用：跑完整一回合（供脚本 / 测试）。
    # 输入：head 回合头数组；ind1 首张下标；mid 半回合状态；ind2 次张下标
    # 输出：(第一次值, 第二次值, 0/1)。
    def play_turn(self, head, ind1, mid, ind2):
        self.submit(head)
        first = self.read(ind1, head)
        second = self.read(ind2, mid)
        return first, second, self.verdict()
