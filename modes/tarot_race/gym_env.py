"""Optional Gymnasium adapter for the single-seat tarot-race learner."""

try:
    import gymnasium as gym
    from gymnasium import spaces
    import numpy as np
except ImportError as error:
    gym = None
    spaces = None
    np = None
    _gymnasium_error = error
else:
    _gymnasium_error = None

from modes.tarot_race.learning import TarotRaceLearningEnv


# 作用：把公开学习环境转为 Gymnasium API。输入：棋盘和学习决策预算。输出：Dict observation、动作 mask 与 transition。
class TarotRaceGymEnv(gym.Env if gym is not None else object):
    """Gymnasium Env with learner-decision limits and public observations.

    ``max_decisions`` counts learner actions, not core card flips. The private
    core budget is deliberately larger, so time limits happen only at a learner
    decision boundary and never expose an opponent-turn bootstrap state.
    """

    metadata = {"render_modes": []}

    # 作用：校验 Gym 可选依赖并配置空间与底层环境。输入：棋盘、种子、座位及学习决策预算。输出：Gymnasium 环境。
    def __init__(self, n=12, seed=0, fate=None, max_decisions=256, seat=0,
                 opponent_factory=None, max_n=None):
        """Create the adapter; ``seed`` seeds Gym's RNG for future resets."""
        if gym is None:
            raise ImportError("TarotRaceGymEnv requires the optional 'gymnasium' package") from _gymnasium_error
        super().reset(seed=seed)
        if isinstance(max_decisions, (bool, np.bool_)) or not isinstance(max_decisions, (int, np.integer)) or max_decisions < 1:
            raise ValueError("max_decisions must be a positive integer")
        self.max_decisions = int(max_decisions)
        self.n = n
        self.max_n = max_n if max_n is not None else 22
        self._core_max_steps = 2 + 3 * self.max_decisions + 1
        self._config = dict(n=n, seed=seed, fate=fate,
                            max_steps=self._core_max_steps, seat=seat,
                            max_n=max_n)
        if opponent_factory is not None:
            self._config["opponent_factory"] = opponent_factory
        self._env = TarotRaceLearningEnv(**self._config)
        size = 2 * self.max_n
        feature_size = len(self._env.reset()[0]["observation"])
        self.observation_space = spaces.Dict({
            "observation": spaces.Box(low=0.0, high=1.0, shape=(feature_size,), dtype=np.float32),
            "action_mask": spaces.MultiBinary(size),
        })
        self.action_space = spaces.Discrete(size)
        self._decisions = 0
        self._ended = False

    # 作用：转换学习接口输出为 Gym 观测。输入：编码字典。输出：float32 特征与二进制 mask。
    def _observation(self, encoded):
        """Convert the encoded feature tuple and mask to declared spaces."""
        return {
            "observation": np.asarray(encoded["observation"], dtype=np.float32),
            "action_mask": np.asarray(encoded["action_mask"], dtype=np.int8),
        }

    # 作用：启动一局并初始化 Gym 随机状态。输入：可选 seed/options。输出：合法起始观测与公开信息。
    def reset(self, *, seed=None, options=None):
        """Reset the Gym RNG and return a learner decision state."""
        if options not in (None, {}):
            raise ValueError("reset options are not supported")
        super().reset(seed=seed)
        board_seed = int(self.np_random.integers(0, 2**63 - 1))
        encoded, info = self._env.reset(seed=board_seed)
        self._decisions = 0
        self._ended = False
        result_info = dict(info)
        result_info["public_budget"] = {
            "max_decisions": self.max_decisions,
            "decisions_used": 0,
            "core_max_steps": self._core_max_steps,
            "elapsed_core_steps": info["elapsed_core_steps"],
        }
        return self._observation(encoded), result_info

    # 作用：提交学习者动作并执行至下个学习决策边界。输入：0-based 动作。输出：Gymnasium 五元组。
    def step(self, action):
        """Apply a zero-based position; truncate only at a learner boundary."""
        if self._ended:
            raise RuntimeError("episode ended; call reset before stepping")
        if isinstance(action, (bool, np.bool_)) or not isinstance(action, (int, np.integer)):
            raise ValueError("action must be an integer, not bool")
        action = int(action)
        if not self.action_space.contains(action):
            raise ValueError("action is outside the Discrete action space")
        encoded, reward, terminated, core_truncated, info = self._env.step(action)
        if core_truncated:
            raise RuntimeError("internal core budget exhausted before learner decision cap")
        self._decisions += 1
        truncated = bool(not terminated and self._decisions >= self.max_decisions)
        self._ended = bool(terminated or truncated)
        result_info = dict(info)
        result_info["TimeLimit.truncated"] = truncated
        result_info["public_budget"] = {
            "max_decisions": self.max_decisions,
            "decisions_used": self._decisions,
            "core_max_steps": self._core_max_steps,
            "elapsed_core_steps": info["public_observation"]["steps"],
        }
        return self._observation(encoded), float(reward), bool(terminated), truncated, result_info


__all__ = ["TarotRaceGymEnv"]
