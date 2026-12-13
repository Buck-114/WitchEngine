"""Pure game rules for the three-card spread mode."""
from modes.classic.judge.game import MainGame

SLOTS = (
    ("过去", 1, 7),
    ("现在", 8, 15),
    ("未来", 16, 22),
)


# 作用：扩展完全配对规则，管理三牌阵放置与延迟结算。
# 输入：n 卡牌对数、obs_time 观察秒数、seed 随机种子、assist 辅助显示开关、recorder（构造参数）。
# 输出：ThreeSpreadGame 实例。
class ThreeSpreadGame(MainGame):
    """Classic full-match game extended with spread placement rules."""

    # 作用：初始化实例状态及所需的随机源或对局配置。
    # 输入：n 卡牌对数、obs_time 观察秒数、seed 随机种子、assist 辅助显示开关、recorder 回放记录器。
    # 输出：无（返回 None）。
    def __init__(self, n=22, obs_time=3.0, seed=0, assist=False,
                 recorder=None):
        if n < len(SLOTS):
            raise ValueError("three-spread games require at least three pairs")
        super().__init__(n, difficulty=1, seed=seed, obs_time=obs_time,
                         strict=False, mode="full", deck=1,
                         recorder=recorder)
        self.slots = [None, None, None]
        self.placements = []
        self.pending_value = None
        self._defer_recording_finish = False
        self._deferred_finish = False
        self.assist = bool(assist)

    # 作用：读取已进行的回合数。
    # 输入：无。
    # 输出：当前回合数。
    @property
    def turn_count(self):
        return self.step_count

    # 作用：设置回合数并转换为整数。
    # 输入：value 数值。
    # 输出：无（返回 None）。
    @turn_count.setter
    def turn_count(self, value):
        self.step_count = int(value)

    # 作用：判断是否已完成三个牌位的放置。
    # 输入：无。
    # 输出：是否已放满的布尔值。
    @property
    def complete(self):
        return len(self.placements) >= len(SLOTS)

    # 作用：收集尚未占用的牌位下标。
    # 输入：无。
    # 输出：空牌位下标元组。
    @property
    def empty_slots(self):
        return tuple(i for i, slot in enumerate(self.slots)
                     if slot is None)

    # 作用：仅在翻牌阶段检查该位置能否翻开。
    # 输入：position 牌位置。
    # 输出：是否可翻的布尔值。
    def is_playable(self, position):
        if self.phase not in ("first", "second"):
            return False
        return super().is_playable(position)

    # 作用：未延迟结算时完成回放记录。
    # 输入：无。
    # 输出：无（返回 None）。
    def _finish_recording(self):
        if not self._defer_recording_finish:
            super()._finish_recording()

    # 作用：结算配对并在成功后进入放置阶段，末对延迟结束回放。
    # 输入：无。
    # 输出：配对判定结果。
    def settle(self):
        final_pair = self.remaining() == 2
        self._defer_recording_finish = final_pair
        try:
            verdict = super().settle()
        finally:
            self._defer_recording_finish = False
        if verdict:
            self.pending_value = self.first_value
            self.phase = "placing"
            if final_pair:
                self.over = False
                self.won = False
                self._deferred_finish = True
        return verdict

    # 作用：优先选择可正位放置的空槽，否则选择首个空槽。
    # 输入：value 数值。
    # 输出：牌位下标；无空槽时为 None。
    def choose_slot(self, value):
        from modes.three_spread.agent.simple import choose_slot
        return choose_slot(self, value)

    # 作用：校验并放置待处理牌，更新正逆位及完成状态。
    # 输入：index 下标。
    # 输出：含 value 和 upright 的放置结果副本。
    def place(self, index):
        if self.phase != "placing" or self.pending_value is None:
            raise ValueError("there is no matched value to place")
        if not isinstance(index, int) or not 0 <= index < len(SLOTS):
            raise ValueError("slot index out of range")
        if self.slots[index] is not None:
            raise ValueError("slot is already occupied")
        value = self.pending_value
        _name, low, high = SLOTS[index]
        placement = {"value": value, "upright": low <= value <= high}
        self.slots[index] = placement
        self.placements.append(index)
        self.pending_value = None
        if self.complete:
            self.over = True
            self.won = True
            self.phase = "over"
            if self._deferred_finish:
                self._finish_recording()
                self._deferred_finish = False
        else:
            self.phase = "first"
        return dict(placement)
