"""Gymnasium adapter tests using only the standard unittest framework."""

import importlib.util
from pathlib import Path
import subprocess
import sys
import unittest


HAS_GYMNASIUM = importlib.util.find_spec("gymnasium") is not None


class MissingGymnasiumTests(unittest.TestCase):
    def test_module_import_remains_optional(self):
        script = r'''
import builtins
original_import = builtins.__import__
def blocked(name, *args, **kwargs):
    if name == "gymnasium" or name.startswith("gymnasium."):
        raise ImportError("blocked for optional-dependency test")
    return original_import(name, *args, **kwargs)
builtins.__import__ = blocked
from modes.tarot_race.gym_env import TarotRaceGymEnv
try:
    TarotRaceGymEnv()
except ImportError:
    pass
else:
    raise AssertionError("constructing without Gymnasium must fail")
'''
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run([sys.executable, "-c", script], cwd=root,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(HAS_GYMNASIUM, "Gymnasium is an optional dependency")
class GymnasiumAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import numpy as np
        from gymnasium.utils.env_checker import check_env
        from modes.tarot_race.gym_env import TarotRaceGymEnv
        cls.np = np
        cls.check_env = staticmethod(check_env)
        cls.Env = TarotRaceGymEnv

    def test_spaces_reset_and_numpy_action(self):
        env = self.Env(n=8, max_n=8, max_decisions=2, seed=7)
        observation, info = env.reset(seed=11)
        self.assertTrue(env.observation_space.contains(observation))
        self.assertEqual(observation["observation"].dtype, self.np.float32)
        self.assertEqual(observation["action_mask"].dtype, self.np.int8)
        self.assertGreater(observation["action_mask"].sum(), 0)
        self.assertEqual(info["public_budget"]["core_max_steps"], 9)

        action = int(self.np.flatnonzero(observation["action_mask"])[0])
        next_observation, reward, terminated, truncated, info = env.step(self.np.int64(action))
        self.assertTrue(env.observation_space.contains(next_observation))
        self.assertIsInstance(reward, float)
        self.assertFalse(terminated and truncated)
        self.assertIs(info["TimeLimit.truncated"], False)

    def test_decision_cap_truncates_at_learner_boundary_with_bootstrap_mask(self):
        env = self.Env(n=8, max_n=8, max_decisions=1, seat=1, seed=3)
        observation, _ = env.reset(seed=13)
        action = int(self.np.flatnonzero(observation["action_mask"])[0])
        observation, _, terminated, truncated, info = env.step(action)
        self.assertFalse(terminated)
        self.assertTrue(truncated)
        self.assertIs(info["TimeLimit.truncated"], True)
        self.assertEqual(info["public_observation"]["turn"], 1)
        self.assertGreater(observation["action_mask"].sum(), 0)
        self.assertEqual(info["public_budget"]["decisions_used"], 1)
        with self.assertRaises(RuntimeError):
            env.step(action)

    def test_rejects_bool_action_and_accepts_numpy_integer(self):
        env = self.Env(n=8, max_n=8, max_decisions=3)
        observation, _ = env.reset(seed=2)
        with self.assertRaisesRegex(ValueError, "not bool"):
            env.step(True)
        action = int(self.np.flatnonzero(observation["action_mask"])[0])
        env.step(self.np.int32(action))

    # 作用：确认最后决策胜利优先于截断。输入：测试实例。输出：断言结果。
    def test_terminal_win_has_priority_over_decision_cap(self):
        for seat in (0, 1):
            env = self.Env(n=8, max_n=8, seat=seat, max_decisions=2)
            env.reset(seed=71)
            game = env._env.env._game
            game.scores[seat] = 3
            positions = env._env.env.legal_actions()
            values = game.witch.agent.values
            pair = next([p for p in positions if values[p] == value]
                        for value in range(1, 9)
                        if sum(values[p] == value for p in positions) == 2)
            env.step(pair[0] - 1)
            obs, reward, terminated, truncated, info = env.step(pair[1] - 1)
            self.assertTrue(terminated)
            self.assertFalse(truncated)
            self.assertEqual(reward, 1.0)
            self.assertFalse(obs['action_mask'].any())
            self.assertFalse(info['TimeLimit.truncated'])

    # 作用：检查默认padding与双座位多种预算。输入：测试实例。输出：断言结果。
    def test_padded_decision_caps_and_constructor_seed(self):
        for seat in (0, 1):
            for cap in (1, 2, 3):
                env = self.Env(n=8, seat=seat, max_decisions=cap, seed=31)
                other = self.Env(n=8, seat=seat, max_decisions=cap, seed=31)
                obs, _ = env.reset()
                duplicate, _ = other.reset()
                self.np.testing.assert_array_equal(obs['observation'], duplicate['observation'])
                for _ in range(cap):
                    obs, _, term, trunc, info = env.step(self.np.flatnonzero(obs['action_mask'])[0])
                    self.assertFalse(obs['action_mask'][16:].any())
                    self.assertTrue(env.observation_space.contains(obs))
                self.assertFalse(term)
                self.assertTrue(trunc)
                self.assertEqual(info['public_observation']['turn'], seat)
                self.assertTrue(info['bootstrap_ready'])

    def test_gymnasium_checker(self):
        env = self.Env(n=8, max_n=8, max_decisions=3, seed=1)
        self.check_env(env, skip_render_check=True)


if __name__ == "__main__":
    unittest.main()
