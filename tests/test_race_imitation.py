"""NumPy imitation baseline coverage for Tarot Race."""
import tempfile
import unittest
from pathlib import Path

import numpy as np

from modes.tarot_race.imitation import (
    BehaviorCloningPolicy, collect_demonstrations, encode_imitation_observation,
    load_model, masked_cross_entropy, masked_softmax, save_model,
    train_behavior_cloning, validate_dataset,
)
from modes.tarot_race.training import TarotRaceEnv, evaluate_paired


# 作用：验证采集、训练、掩码推理和 checkpoint。输入：unittest runner。输出：测试结果。
class RaceImitationTests(unittest.TestCase):
    """以小预算覆盖可复现的公开信息行为克隆工作流。"""

    # 作用：验证 episode 分组与两座位采样统计。输入：无。输出：断言结果。
    def test_episode_group_split_and_seat_counts(self):
        """确认 episode seed 不跨集合，且采集报告统计两个 seat。"""
        data = collect_demonstrations(episodes=4, seed=31, n=8, max_n=8)
        train_ids = set(data['train']['episode_ids'])
        valid_ids = set(data['validation']['episode_ids'])
        self.assertTrue(train_ids and valid_ids)
        self.assertTrue(train_ids.isdisjoint(valid_ids))
        self.assertEqual(set(data['metadata']['seat_sample_counts']), {'train', 'validation'})
        for split in ('train', 'validation'):
            self.assertGreater(sum(data['metadata']['seat_sample_counts'][split]), 0)

    # 作用：验证固定 seed 的采集和优化可重现。输入：无。输出：断言结果。
    def test_reproducible_collection_and_training(self):
        """相同 seed 产生相同数据、参数与 heldout 指标。"""
        first = collect_demonstrations(episodes=3, seed=5, n=8, max_n=8)
        second = collect_demonstrations(episodes=3, seed=5, n=8, max_n=8)
        for split in ('train', 'validation'):
            for key in ('features', 'masks', 'labels', 'episode_ids'):
                np.testing.assert_array_equal(first[split][key], second[split][key])
        model_a, report_a = train_behavior_cloning(first, epochs=2, seed=9)
        model_b, report_b = train_behavior_cloning(second, epochs=2, seed=9)
        np.testing.assert_array_equal(model_a['weights'], model_b['weights'])
        self.assertEqual(report_a, report_b)

    # 作用：验证 masked softmax 损失和非法标签拒绝。输入：无。输出：断言结果。
    def test_masked_loss_and_label_validation(self):
        """非法动作概率为零，损失在合法集合归一化且非法 label 报错。"""
        logits = np.asarray([[0.0, 3.0, 1.0]])
        masks = np.asarray([[True, False, True]])
        probs = masked_softmax(logits, masks)
        self.assertEqual(probs[0, 1], 0.0)
        self.assertAlmostEqual(float(probs[0, 0] + probs[0, 2]), 1.0)
        self.assertAlmostEqual(masked_cross_entropy(logits, masks, np.asarray([2])), -np.log(probs[0, 2]))
        with self.assertRaises(ValueError):
            validate_dataset({'features': [[0.0]], 'masks': [[True, False]], 'labels': [1], 'episode_ids': [1]})
        with self.assertRaises(ValueError):
            validate_dataset({'features': [[0.0]], 'masks': [[True]], 'labels': [0.5], 'episode_ids': [1]})

    # 作用：验证策略动作不会落在非法或 padding 位置。输入：无。输出：断言结果。
    def test_inference_respects_legal_mask_and_padding(self):
        """对较大 max_n padding，重复推理仍只返回物理合法位置。"""
        data = collect_demonstrations(episodes=2, seed=2, n=8, max_n=10)
        model, _ = train_behavior_cloning(data, epochs=1, seed=3)
        policy = BehaviorCloningPolicy(model, seed=4)
        obs = TarotRaceEnv(n=8, seed=12).observe()
        features, mask = encode_imitation_observation(obs, max_n=10)
        self.assertEqual(len(features), model['weights'].shape[0])
        for _ in range(20):
            action = policy.choose_action(obs)
            self.assertTrue(1 <= action <= 16)
            self.assertTrue(mask[action - 1])
            self.assertIn(action, obs['legal_actions'])

    # 作用：验证 NPZ 往返兼容与拒绝覆盖。输入：无。输出：断言结果。
    def test_npz_roundtrip_and_overwrite_guard(self):
        """checkpoint 参数及推理一致，重复写入同一路径被拒绝。"""
        data = collect_demonstrations(episodes=2, seed=13, n=8, max_n=8)
        model, _ = train_behavior_cloning(data, epochs=1, seed=6)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'model.npz'
            save_model(model, path)
            loaded = load_model(path, max_n=8)
            np.testing.assert_array_equal(model['weights'], loaded['weights'])
            obs = TarotRaceEnv(n=8, seed=21).observe()
            self.assertEqual(BehaviorCloningPolicy(model, seed=1).choose_action(obs),
                             BehaviorCloningPolicy(loaded, seed=1).choose_action(obs))
            with self.assertRaises(FileExistsError):
                save_model(model, path)

    # 作用：验证 paired evaluator 端到端接口。输入：无。输出：断言结果。
    def test_end_to_end_paired_evaluation(self):
        """小样本采集、训练后可被 paired evaluator 使用。"""
        data = collect_demonstrations(episodes=2, seed=42, n=8, max_n=8)
        model, report = train_behavior_cloning(data, epochs=1, batch_size=16, seed=0)
        self.assertGreater(report['validation_samples'], 0)
        self.assertEqual(report['metric_scope'], 'heldout imitation fit; not win strength')
        factory = lambda seed=0: BehaviorCloningPolicy(model, seed=seed)
        result = evaluate_paired(factory, pairs=1, seed=101, n=8, max_steps=128)
        self.assertEqual(len(result['games']), 2)
        self.assertEqual(result['pairs'], 1)

    # 作用：验证训练拒绝重叠 episode 和缺失验证集。输入：无。输出：断言结果。
    def test_training_requires_disjoint_heldout_split(self):
        """训练只接受显式、无 episode 泄漏的 validation。"""
        data = collect_demonstrations(episodes=2, seed=8, n=8, max_n=8)
        overlap = {'train': data['train'], 'validation': data['train'], 'metadata': data['metadata']}
        with self.assertRaises(ValueError):
            train_behavior_cloning(overlap, epochs=1)
        with self.assertRaises(ValueError):
            train_behavior_cloning(data['train'], epochs=1)


if __name__ == '__main__':
    unittest.main()
