"""Independent public-relation and artifact validation contracts."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import numpy as np

from modes.tarot_race import relational
from modes.tarot_race.training import TarotRaceEnv


# 作用：检查公开关系与训练数据契约。输入：unittest执行器。输出：断言结果。
class RelationalContractTests(unittest.TestCase):
    # 作用：创建具有真实可辨关系的公开测试快照。输入：无。输出：观察字典。
    def observation(self):
        obs = TarotRaceEnv(n=8, seed=7).observe()
        obs.update(fate=3, steps=6, memory=[
            {'position': 1, 'value': 3, 'age': 1, 'removed': False},
            {'position': 2, 'value': 3, 'age': 4, 'removed': False},
            {'position': 3, 'value': 5, 'age': 2, 'removed': False}])
        return obs

    # 作用：验证有配对和首翻匹配时牌值重命名保持关系。输入：公开测试快照。输出：断言结果。
    def test_value_renaming_with_known_pairs_and_first_match(self):
        for first in (None, {'position': 1, 'value': 3}):
            obs = self.observation()
            obs['first'] = first
            if first:
                obs['legal_actions'] = tuple(p for p in obs['legal_actions'] if p != 1)
            features, mask = relational.encode_relational_observation(obs)
            column = 'memory_matches_first' if first else 'known_mate_count'
            self.assertGreater(features[1, relational.FEATURE_NAMES.index(column)], 0)
            changed = deepcopy(obs)
            changed['fate'] = 9 - obs['fate']
            for entry in changed['memory']:
                entry['value'] = 9 - entry['value']
            if first:
                changed['first']['value'] = 9 - first['value']
            actual, actual_mask = relational.encode_relational_observation(changed)
            np.testing.assert_array_equal(features, actual)
            np.testing.assert_array_equal(mask, actual_mask)

    # 作用：验证共享编码不依赖牌位编号。输入：位置置换。输出：对应行一致断言。
    def test_position_permutation_equivariance_and_padding(self):
        obs = self.observation()
        original, mask = relational.encode_relational_observation(obs)
        permutation = np.random.default_rng(19).permutation(16)
        changed = deepcopy(obs)
        changed['legal_actions'] = tuple(int(permutation[p - 1]) + 1 for p in obs['legal_actions'])
        for entry in changed['memory']:
            entry['position'] = int(permutation[entry['position'] - 1]) + 1
        actual, actual_mask = relational.encode_relational_observation(changed)
        np.testing.assert_array_equal(original[:16], actual[permutation])
        self.assertFalse(actual[16:].any())
        self.assertFalse(actual_mask[16:].any())
        np.testing.assert_array_equal(mask, actual_mask)

    # 作用：验证训练拒绝非二进制mask和编码错配。输入：损坏的数据副本。输出：异常断言。
    def test_training_rejects_corrupt_data_contracts(self):
        data = relational.collect_relational_demonstrations(episodes=2, seed=90, ns=(8,), max_n=8)
        for value in (np.nan, -1, 0.5):
            bad = deepcopy(data)
            bad['train']['masks'] = bad['train']['masks'].astype(float)
            bad['train']['masks'][0, 0] = value
            with self.subTest(mask=value), self.assertRaises(ValueError):
                relational.train(relational.initialize_model(0, max_n=8), bad, epochs=1)
        bad = deepcopy(data)
        bad['metadata']['encoder_version'] = 'wrong-version'
        with self.assertRaises(ValueError):
            relational.train(relational.initialize_model(0, max_n=8), bad, epochs=1)
        bad = deepcopy(data)
        bad['validation'] = bad['train']
        with self.assertRaises(ValueError):
            relational.train(relational.initialize_model(0, max_n=8), bad, epochs=1)

    # 作用：验证内存模型和文件模型使用相同维度契约。输入：损坏元数据。输出：异常与往返断言。
    def test_model_metadata_and_roundtrip(self):
        model = relational.initialize_model(7, max_n=8)
        for key, value in (('feature_dim', 999), ('action_dim', 99), ('encoder_version', 'wrong')):
            bad = deepcopy(model)
            bad['metadata'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                relational.Policy(bad)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'model.npz'
            relational.save_model(model, path)
            loaded = relational.load_model(path)
            for key in ('W1', 'W2', 'b1', 'b2'):
                np.testing.assert_array_equal(model[key], loaded[key])
            obs = self.observation()
            left, right = relational.Policy(model, seed=3), relational.Policy(loaded, seed=3)
            self.assertEqual([left.choose_action(obs) for _ in range(8)],
                             [right.choose_action(obs) for _ in range(8)])

    # 作用：验证同种子训练可复现并报告截断。输入：小预算。输出：参数与统计断言。
    def test_repeatability_and_collection_truncation_counts(self):
        data = relational.collect_relational_demonstrations(episodes=2, seed=24, ns=(8, 12), max_steps=1)
        self.assertEqual(data['metadata']['games'], 4)
        self.assertEqual(data['metadata']['truncated_games'], 4)
        first, report = relational.train(relational.initialize_model(9), data, epochs=2, seed=2)
        second, again = relational.train(relational.initialize_model(9), data, epochs=2, seed=2)
        self.assertEqual(report, again)
        for key in ('W1', 'W2', 'b1', 'b2'):
            np.testing.assert_array_equal(first[key], second[key])


if __name__ == '__main__':
    unittest.main()
