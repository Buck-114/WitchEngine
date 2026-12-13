"""动画与观察时间常量。"""

VANISH_TIME = 0.40
HOLD_TIME = 0.30
APPEAR_TIME = 0.18
STRICT_BUFFER = 0.30

MIN_ANIM_SCALE = 0.3
MAX_ANIM_SCALE = 1.0
OBS_SCALE_BASE = 2.0


# 作用：将观察时间映射为动画速度缩放，限制在 0.3 至 1.0。
# 输入：obs_time，观察时长（秒）。
# 输出：动画缩放系数。
def anim_scale(obs_time):
    return max(MIN_ANIM_SCALE,
               min(MAX_ANIM_SCALE, float(obs_time) / OBS_SCALE_BASE))


# 作用：计算指定动画阶段缩放后的持续时间。
# 输入：phase，阶段名；scale，动画缩放系数。
# 输出：阶段时长（秒）；未知阶段返回 0。
def phase_duration(phase, scale):
    base = {"vanish": VANISH_TIME, "hold": HOLD_TIME,
            "appear": APPEAR_TIME}.get(phase, 0.0)
    return base * scale
