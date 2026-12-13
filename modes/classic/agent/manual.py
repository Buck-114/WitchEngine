"""手操占位：界面把玩家位置或魔女数组放进队列。

玩家侧把位置放进 ``pending``；魔女侧把 ``(val, par)`` 数组放进
``pending``。端口照常驱动回合，界面只需在 ``ManualInputRequired`` 时
补一条输入。
"""


# 作用：手操输入还没到。
# 输入：无。
# 输出：ManualInputRequired 实例。
class ManualInputRequired(RuntimeError):
    """界面还没有提供本回合需要的位置。"""


# 作用：手操玩家占位。
# 输入：无。
# 输出：ManualPlayer 实例。
class ManualPlayer:
    """从 ``pending`` 里取位置；pygame 接入后由点击事件填充。"""

    # 作用：初始化实例状态及配置。
    # 输入：无。
    # 输出：无。
    def __init__(self):
        self.pending = []

    # 作用：界面提交一次点击（pygame 后续调用这里）。
    # 输入：position 卡牌位置
    # 输出：无。
    def click(self, position):
        self.pending.append(position)

    # 作用：取第一张。
    # 输入：active_positions 场上可用位置；step 已结束回合数
    # 输出：位置；没有输入时抛 ManualInputRequired。
    def choose_first(self, active_positions, step):
        return self._take(active_positions, "第一张")

    # 作用：取第二张。
    # 输入：active_positions 场上可用位置；first_position 首张位置；first_value 首张牌值
    # 输出：位置；没有输入时抛 ManualInputRequired。
    def choose_second(self, active_positions, first_position, first_value):
        position = self._take(active_positions, "第二张")
        if position == first_position:
            raise ValueError(f"两张牌不能是同一个位置：{position}")
        return position

    # 作用：手操不记录牌值。
    # 输入：position 卡牌位置；value 牌值或待设置值
    # 输出：无。
    def observe(self, position, value):
        return None

    # 作用：手操不需要额外的回合收尾。
    # 输入：matched 是否配对成功；pair 本回合两张位置
    # 输出：无。
    def end_turn(self, matched, pair):
        return None

    # 作用：取一个待选位置并检查它仍在场上。
    # 输入：active_positions 场上可用位置；label 输入提示标签
    # 输出：队首输入；队列为空时抛出 ManualInputRequired。
    def _take(self, active_positions, label):
        if not self.pending:
            raise ManualInputRequired(f"等待玩家点击{label}")
        position = self.pending.pop(0)
        if position not in active_positions:
            raise ValueError(f"位置 {position} 不在场上")
        return position


# 作用：手操魔女占位。
# 输入：size 卡牌总数；mode 游戏或配对模式
# 输出：ManualWitch 实例。
class ManualWitch:
    """从 ``pending`` 里取 ``(val, par)`` 数组；界面负责让用户编辑。"""

    # 作用：初始化实例状态及配置。
    # 输入：size 卡牌总数；mode 游戏或配对模式
    # 输出：无。
    def __init__(self, size, mode="full"):
        self.size = size
        self.mode = mode
        self.pending = []

    # 作用：界面提交一份数组。
    # 输入：values 牌值数组或位置取值表；par 位置配对状态数组
    # 输出：无。
    def submit(self, values, par):
        self.pending.append((list(values), list(par)))

    # 作用：获取回合头的牌值与配对数组。
    # 输入：无。
    # 输出：(牌值列表, 配对列表)。
    def open_turn(self):
        return self._take("回合头数组")

    # 作用：处理玩家选位并提供当前数组。
    # 输入：position 卡牌位置
    # 输出：(牌值列表, 配对列表)。
    def after_pick(self, position):
        return self._take(f"玩家选 {position} 后的数组")

    # 作用：从待提交队列取出下一份输入。
    # 输入：label 输入提示标签
    # 输出：队首输入；队列为空时抛出 ManualInputRequired。
    def _take(self, label):
        if not self.pending:
            raise ManualInputRequired(f"等待魔女提交{label}")
        return self.pending.pop(0)

    # 作用：保留手操魔女结算接口，不修改状态。
    # 输入：verdict 配对判定 0 或 1；pair 本回合两张位置
    # 输出：无。
    def close_turn(self, verdict, pair):
        return None

    # 作用：手操魔女不自动判定牌局结束。
    # 输入：无。
    # 输出：False，由外部控制结束。
    def finished(self):
        return False
