"""玩家 / 魔女端口：对局循环只认这两个端口。

端口负责和评测机交互；真正的决策对象（agent）可以替换：

* ``greedy``：现在移植过来的两种 case 贪心；
* ``manual``：手操占位，pygame 接入后由界面往 ``pending`` 里放点击；
* ``ai``：后续接入。

玩家侧一个 ``PlayerPort``，魔女侧一个 ``WitchPort``，不再为每种模式写
一个玩家类。
"""
from modes.classic.agent.greedy import make_player, make_witch
from modes.classic.agent.manual import ManualPlayer, ManualWitch

MODES = ("full", "single")



# 作用：检查牌数。
# 输入：size 卡牌总数
# 输出：无。
def _check_size(size):
    if size < 2 or size % 2:
        raise ValueError(f"牌数必须是正偶数：{size}")


# 作用：检查模式。
# 输入：mode 游戏模式
# 输出：无。
def _check_mode(mode):
    if mode not in MODES:
        raise ValueError(f"mode 必须是 full / single：{mode}")


# 作用：检查 0..1 的概率。
# 输入：name 名称；value 牌值或待设置值
# 输出：无。
def _check_probability(name, value):
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} 必须在 0..1：{value}")


# 作用：玩家端口：输出两个位置，接收两个牌值和一次判定。
# 输入：size 卡牌总数；agent 决策代理；removes_matched 是否移除成功配对
# 输出：PlayerPort 实例。
class PlayerPort:
    """维护场上位置与回合数，把四个接入点转发给 ``self.agent``。"""

    # 作用：初始化实例状态及配置。
    # 输入：size 卡牌总数；agent 决策代理；removes_matched 是否移除成功配对
    # 输出：无。
    def __init__(self, size, agent, removes_matched=False):
        _check_size(size)
        self.size = size
        self.agent = agent
        self.removes_matched = removes_matched
        self.removed = set()
        self.step_count = 0
        self._first = None
        self._second = None
        self._first_value = None
        self._seen_first = False

    @property
    # 作用：当前仍在场上的位置。
    # 输入：无。
    # 输出：升序位置列表。
    def active_positions(self):
        return [position for position in range(1, self.size + 1)
                if position not in self.removed]

    # 作用：输出第一个下标。
    # 输入：无。
    # 输出：位置。
    def first(self):
        if self._first is not None:
            raise RuntimeError("上一回合还没结算")
        self._first = self.agent.choose_first(
            self.active_positions, self.step_count)
        self._first_value = None
        self._seen_first = False
        return self._first

    # 作用：输出第二个下标。
    # 输入：无。
    # 输出：位置。
    def second(self):
        if self._first is None:
            raise RuntimeError("还没有翻第一张")
        if self._second is not None:
            raise RuntimeError("本回合第二张已经选过")
        self._second = self.agent.choose_second(
            self.active_positions, self._first, self._first_value)
        return self._second

    # 作用：接收本回合读到的值（两次）。
    # 输入：value 牌值或待设置值
    # 输出：无。
    def observe(self, value):
        if self._first is None:
            raise RuntimeError("还没有翻第一张")
        if not self._seen_first:
            self._first_value = value
            self.agent.observe(self._first, value)
            self._seen_first = True
            return
        if self._second is None:
            raise RuntimeError("还没有选第二张")
        self.agent.observe(self._second, value)

    # 作用：取消尚未结算的本回合（玩家翻了一张后直接结束回合）。
    # 输入：无。
    # 输出：无。
    def cancel_turn(self):
        self._first = None
        self._second = None
        self._first_value = None
        self._seen_first = False

    # 作用：接收判定并结束本回合。
    # 输入：verdict 配对判定
    # 输出：无。
    def result(self, verdict):
        if self._second is None:
            raise RuntimeError("还没有选第二张")
        matched = bool(verdict)
        pair = (self._first, self._second)
        if matched and self.removes_matched:
            self.removed.update(pair)
            mark_removed = getattr(self.agent, "mark_removed", None)
            if mark_removed is not None:
                mark_removed(pair)
        self.agent.end_turn(matched, pair)
        self.step_count += 1
        self._first = None
        self._second = None
        self._first_value = None
        self._seen_first = False


# 作用：魔女端口：转发回合头、选位后数组与结算。
# 输入：agent 决策代理
# 输出：WitchPort 实例。
class WitchPort:
    """把魔女的四个接入点转发给 ``self.agent``。"""

    # 作用：初始化实例状态及配置。
    # 输入：agent 决策代理
    # 输出：无。
    def __init__(self, agent):
        self.agent = agent

    # 作用：获取回合头牌值与配对数组。
    # 输入：无。
    # 输出：(牌值列表, 配对列表)。
    def open_turn(self):
        return self.agent.open_turn()

    # 作用：处理玩家选位并提供当前数组。
    # 输入：position 卡牌位置
    # 输出：(牌值列表, 配对列表)。
    def after_pick(self, position):
        return self.agent.after_pick(position)

    # 作用：转交本回合判定和选位。
    # 输入：verdict 配对判定；pair 本回合两张位置
    # 输出：底层代理返回值，通常为 None。
    def close_turn(self, verdict, pair):
        return self.agent.close_turn(verdict, pair)

    # 作用：查询场上是否清空。
    # 输入：无。
    # 输出：是否已清空场上卡牌。
    def finished(self):
        return self.agent.finished()

    # 作用：把换牌类效果命令转给魔女 agent。
    # 输入：code 效果命令
    # 输出：底层代理返回值，通常为 None。
    def apply_effect(self, code):
        return self.agent.apply_effect(code)


# 作用：创建玩家端口。
# 输入：mode 游戏模式；size 卡牌总数；seed 随机种子；new 新版策略开关；forget 遗忘开关；a 永久记忆槽数；b 必遗忘年龄；k 曲线形状；forget_probability 遗忘概率函数；kind 代理类型
# 输出：PlayerPort。
def create_player(mode, size, seed=None, new=True, forget=False, a=2, b=2,
                  k=1.2, forget_probability=None, *, kind="greedy"):
    _check_size(size)
    _check_mode(mode)
    if kind == "greedy":
        agent = make_player(size // 2, mode=mode, new=new, forget=forget,
                            a=a, b=b, k=k, seed=seed,
                            forget_probability=forget_probability)
    elif kind == "manual":
        agent = ManualPlayer()
    elif kind == "ai":
        raise NotImplementedError("AI 玩家尚未接入")
    else:
        raise ValueError(f"kind 必须是 greedy / manual / ai：{kind}")
    return PlayerPort(size, agent, removes_matched=(mode == "full"))


# 作用：按配置创建魔女端口。
# 输入：size 卡牌总数；seed 随机种子；mode 游戏模式；search 搜索开关；p_swap 回合末换牌概率；top_k 高分候选数；weights 评估权重；depth 搜索深度；blunder 失误概率；temperature 采样温度；kind 代理类型
# 输出：WitchPort 实例。
def create_witch(size, seed=None, mode="full", *, search=False,
                 p_swap=0.0, top_k=1, weights=None,
                 depth=1, blunder=0.0, temperature=0.0, kind="greedy"):
    _check_size(size)
    _check_mode(mode)
    _check_probability("换牌概率", p_swap)
    if kind == "greedy":
        agent = make_witch(size // 2, mode=mode, search=search,
                           p_swap=p_swap, top_k=top_k,
                           seed=seed, weights=weights, depth=depth,
                           blunder=blunder, temperature=temperature)
    elif kind == "manual":
        agent = ManualWitch(size, mode=mode)
    elif kind == "ai":
        raise NotImplementedError("AI 魔女尚未接入")
    else:
        raise ValueError(f"kind 必须是 greedy / manual / ai：{kind}")
    return WitchPort(agent)
