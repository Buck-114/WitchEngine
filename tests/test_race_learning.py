"""塔罗竞速单座学习接口测试。"""
import pickle
import unittest
from unittest.mock import Mock

from modes.tarot_race.learning import (
    TarotRaceLearningEnv, encode_public_observation,
)


# 作用：验证编码和学习者回合封装。输入：测试运行器。输出：断言结果。
class RaceLearningTests(unittest.TestCase):
    """覆盖座位、奖励、mask、截断及可复现性。"""

    # 作用：验证两种学习座位自动推进对手。输入：测试实例。输出：断言结果。
    def test_seats_auto_advance_and_keep_public_events(self):
        """学习者每步后回到自己的决策点，并保留对手翻牌。"""
        for seat in (0, 1):
            env = TarotRaceLearningEnv(n=8, seed=4, seat=seat, max_steps=100)
            obs, reset_info = env.reset(seed=21)
            self.assertEqual(reset_info['turn'], seat)
            self.assertFalse(obs['episode_ended'])
            next_obs, reward, terminated, truncated, info = env.step(0)
            self.assertEqual(reward, 0.0)
            self.assertFalse(terminated or truncated)
            self.assertEqual(info['turn'], seat)
            if info['public_observation']['phase'] == 'first':
                self.assertEqual(info['elapsed_core_steps'], 1)
                env.step(next(i for i, ok in enumerate(next_obs['action_mask']) if ok))
                next_obs, _, _, _, info = env.step(next(i for i, ok in enumerate(env._snapshot()[0]['action_mask']) if ok))
                self.assertEqual(info['elapsed_core_steps'], 3)
                self.assertEqual(len(info['opponent_transitions']), 2)
            self.assertEqual(len(info['public_observation']['history']), info['public_observation']['steps'])
            self.assertEqual(len(next_obs['observation']), len(obs['observation']))

    # 作用：验证奖励随座位固定映射。输入：测试实例。输出：断言结果。
    def test_rewards_are_learner_view(self):
        """人为构造 fate 配对，确保两座分别收到正确的终局奖励。"""
        for seat in (0, 1):
            env = TarotRaceLearningEnv(n=8, seed=5, fate=8, seat=seat,
                                       max_steps=40)
            obs, _ = env.reset(seed=9)
            game = env.env._game
            game.scores[seat] = 3
            positions = env.env.legal_actions()
            values = game.witch.agent.values
            pair = next([p for p in positions if values[p] == value]
                        for value in range(1, 9)
                        if sum(values[p] == value for p in positions) == 2)
            env.step(pair[0] - 1)
            obs, reward, terminated, truncated, _ = env.step(pair[1] - 1)
            self.assertTrue(terminated)
            self.assertFalse(truncated)
            winner = env.env._game.winner
            self.assertEqual(reward, 1.0 if winner == seat else -1.0)

    # 作用：确定性验证对手终局奖励。输入：测试实例。输出：断言结果。
    def test_opponent_win_is_returned_for_both_seats(self):
        for seat in (0, 1):
            env = TarotRaceLearningEnv(n=8, seat=seat)
            env.reset(seed=41)
            game = env.env._game
            # Test oracle only: force a learner mismatch and an opponent pair.
            game.witch.agent.swap_probability = 0.0
            positions = env.env.legal_actions()
            values = game.witch.agent.values
            first = positions[0]
            second = next(p for p in positions if values[p] != values[first])
            pair = next([p for p in positions if values[p] == value]
                        for value in range(1, 9)
                        if sum(values[p] == value for p in positions) == 2)
            game.scores[1 - seat] = 3
            env.opponent = Mock()
            env.opponent.choose_action.side_effect = pair
            env.step(first - 1)
            obs, reward, terminated, truncated, info = env.step(second - 1)
            self.assertTrue(terminated)
            self.assertFalse(truncated)
            self.assertEqual(reward, -1.0)
            self.assertEqual(info['elapsed_core_steps'], 3)
            self.assertEqual(len(info['new_events']), 3)
            self.assertEqual(len(info['opponent_transitions']), 2)
            self.assertFalse(any(obs['action_mask']))
            self.assertFalse(info['bootstrap_ready'])

    # 作用：验证后手恰在决策边界截断。输入：测试实例。输出：断言结果。
    def test_reset_truncation_at_learner_boundary(self):
        env = TarotRaceLearningEnv(n=8, seat=1, max_steps=2, max_n=22)
        obs, info = env.reset(seed=4)
        self.assertTrue(info['truncated'])
        self.assertTrue(info['bootstrap_ready'])
        self.assertEqual(info['turn'], 1)
        self.assertEqual(len(info['bootstrap_action_mask']), 44)
        self.assertFalse(any(info['bootstrap_action_mask'][16:]))
        self.assertFalse(any(obs['action_mask']))
        before = pickle.dumps(env.__dict__)
        with self.assertRaises(ValueError):
            env.reset(seat=0, seed=True)
        self.assertEqual(before, pickle.dumps(env.__dict__))

    # 作用：确保非法动作不改变内部状态。输入：测试实例。输出：断言结果。
    def test_invalid_action_does_not_mutate_or_advance(self):
        """坏动作在触及核心或对手策略前被拒绝。"""
        env = TarotRaceLearningEnv(n=8, seed=3)
        env.reset(seed=17)
        before = pickle.dumps(env.__dict__)
        for action in (-1, 16, True, 1.0, '1'):
            with self.assertRaises(ValueError):
                env.step(action)
            self.assertEqual(before, pickle.dumps(env.__dict__))
        env.step(0)
        before = pickle.dumps(env.__dict__)
        with self.assertRaises(ValueError):
            env.step(0)
        self.assertEqual(before, pickle.dumps(env.__dict__))

    # 作用：验证padding和数值编码边界。输入：测试实例。输出：断言结果。
    def test_encoder_padding_detached_and_bounded(self):
        """较小棋盘 pad 至 max_n，向量长度固定且值有限有界。"""
        env = TarotRaceLearningEnv(n=8, max_n=12, seed=6)
        encoded, info = env.reset(seed=1)
        self.assertEqual(len(encoded['action_mask']), 24)
        self.assertEqual(sum(encoded['action_mask']), 16)
        self.assertEqual(len(encoded['observation']), 2 + 2 + 2 + 12 + 24 + 12 + 2 + 24 * (1 + 12 + 1 + 1 + 1) + 1 + 3 * (24 + 12 + 4))
        self.assertTrue(all(0.0 <= x <= 1.0 for x in encoded['observation']))
        changed = dict(info['public_observation'])
        changed['scores'] = [1, 0]
        again = encode_public_observation(changed, max_n=12)
        self.assertEqual(len(again['observation']), len(encoded['observation']))
        self.assertNotEqual(again['observation'], encoded['observation'])

    # 作用：验证动作 mask 各阶段和终止语义。输入：测试实例。输出：断言结果。
    def test_phase_masks_and_truncated_physical_mask(self):
        """首翻、次翻 mask 正确，预算截断保留物理 mask 且区分 ended。"""
        env = TarotRaceLearningEnv(n=8, seed=4, max_steps=1, max_n=8)
        obs, _ = env.reset(seed=7)
        self.assertEqual(sum(obs['action_mask']), 16)
        obs, reward, terminated, truncated, info = env.step(0)
        self.assertFalse(terminated)
        self.assertTrue(truncated)
        self.assertTrue(obs['episode_ended'])
        self.assertEqual(sum(obs['action_mask']), 0)
        self.assertEqual(sum(info['bootstrap_action_mask']), 15)
        self.assertTrue(info['bootstrap_ready'])
        # seat 1's initial opponent action can consume the whole budget.
        other = TarotRaceLearningEnv(n=8, seed=4, seat=1, max_steps=1)
        obs, info = other.reset(seed=7)
        self.assertTrue(info['truncated'])
        self.assertFalse(info['bootstrap_ready'])
        self.assertEqual(sum(obs['action_mask']), 0)
        self.assertEqual(sum(info['bootstrap_action_mask']), 15)
        with self.assertRaises(RuntimeError):
            other.step(0)
        midway = TarotRaceLearningEnv(n=8, seed=8, seat=0, max_steps=3, max_n=8)
        state, _ = midway.reset(seed=15)
        state, _, _, _, _ = midway.step(next(i for i, ok in enumerate(state['action_mask']) if ok))
        state, _, terminated, truncated, info = midway.step(
            next(i for i, ok in enumerate(state['action_mask']) if ok))
        self.assertFalse(terminated)
        self.assertTrue(truncated)
        self.assertEqual(info['elapsed_core_steps'], 2)
        self.assertFalse(info['bootstrap_ready'])
        self.assertEqual(info['turn'], 1)
        self.assertEqual(sum(info['bootstrap_action_mask']), 15)

    # 作用：验证 seed 管理和输入校验。输入：测试实例。输出：断言结果。
    def test_seed_reproducibility_and_validation(self):
        """显式 seed 重现轨迹，省略 seed 推进 RNG，错误输入被拒绝。"""
        def run():
            """运行一段固定动作轨迹，输入无，输出公开轨迹。"""
            env = TarotRaceLearningEnv(n=8, seed=2)
            obs, _ = env.reset(seed=77)
            trace = [obs]
            for _ in range(3):
                legal = [i for i, allowed in enumerate(obs['action_mask']) if allowed]
                obs, _, term, trunc, info = env.step(legal[0])
                trace.append((obs, term, trunc, info['public_observation']))
                if term or trunc:
                    break
            return trace
        self.assertEqual(run(), run())
        env = TarotRaceLearningEnv(n=8, seed=2)
        first = env.reset()[1]['public_observation']
        second = env.reset()[1]['public_observation']
        self.assertNotEqual(first, second)
        for kwargs in ({'n': 7}, {'seat': True}, {'max_n': 7}, {'seed': True},
                       {'max_steps': 0}):
            with self.assertRaises(ValueError):
                TarotRaceLearningEnv(**kwargs)
        for seat in (True, 2, '0'):
            with self.assertRaises(ValueError):
                env.reset(seat=seat)
        with self.assertRaises(ValueError):
            env.reset(seed=True)


if __name__ == '__main__':
    unittest.main()
