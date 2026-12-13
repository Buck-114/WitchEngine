"""单张牌的动画状态：翻开 / 飞出 / 消失都用一个 0..1 的进度表示。"""


# 作用：保存单张牌的位置、牌值及动画进度状态。
# 输入：无。
# 输出：Card 状态对象。
class Card:
    """位置 + 牌值 + 几组动画进度；绘制见 ``game.style.draw_card``。"""

    # 作用：创建指定位置的牌并初始化动画状态。
    # 输入：position，牌在牌阵中的位置。
    # 输出：无。
    def __init__(self, position):
        self.position = position
        self.value = 0
        self.flip = 0.0
        self.flip_target = 0.0
        self.fly = 0.0
        self.fly_target = 0.0
        self.vanish = 0.0
        self.speed_scale = 1.0
        self.num_alpha = 1.0
        self.num_timer = 0.0

    # 作用：按帧间隔推进翻面和飞出动画进度。
    # 输入：dt，帧间隔（秒）。
    # 输出：无。
    def update(self, dt):
        sp = 5.0 * self.speed_scale
        delta = self.flip_target - self.flip
        if delta:
            step = sp * dt
            self.flip = (self.flip_target if abs(delta) <= step
                         else self.flip + (step if delta > 0 else -step))
        sp = 3.5 * self.speed_scale
        delta = self.fly_target - self.fly
        if delta:
            step = sp * dt
            self.fly = (self.fly_target if abs(delta) <= step
                        else self.fly + (step if delta > 0 else -step))
