"""Paired reporting and reproducible experiment protocol tests."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from modes.tarot_race.benchmark import (
    run_benchmark, snapshot_dataset, summarize_difference, summarize_evaluation,
)


# 作用：验证实验协议、种子隔离与报告。输入：unittest执行器。输出：断言结果。
class RaceBenchmarkTests(unittest.TestCase):
    # 作用：验证区间重采样单位是棋盘对。输入：两组模拟胜负。输出：断言结果。
    def test_bootstrap_uses_pairs_and_keeps_truncations_in_denominator(self):
        result = {'games': [
            {'pair': 0, 'winner_identity': 0}, {'pair': 0, 'winner_identity': 0},
            {'pair': 1, 'winner_identity': 1}, {'pair': 1, 'winner_identity': None}],
            'wins': [2, 1], 'truncations': 1}
        summary = summarize_evaluation(result, seed=2)
        self.assertEqual(summary['pair_win_fractions'], [1.0, 0.0])
        self.assertEqual(summary['win_fraction_all_games'], 0.5)
        self.assertEqual(summary['paired_bootstrap_95_interval'], [0.0, 1.0])
        self.assertEqual(summarize_evaluation(result, seed=2), summary)
        same = summarize_difference(summary, summary)
        self.assertEqual(same['win_fraction_difference'], 0.0)
        self.assertEqual(same['paired_bootstrap_95_interval'], [0.0, 0.0])

    # 作用：验证实验拒绝种子泄露且没有创建输出。输入：重叠种子。输出：断言结果。
    def test_seed_overlap_rejected_before_output_creation(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'rejected'
            with self.assertRaisesRegex(ValueError, 'overlap'):
                run_benchmark(output, episodes=4, seed=100, eval_seed=103, pairs=1)
            self.assertFalse(output.exists())

    # 作用：验证基线取用完全相同标签和数据划分。输入：伪造两份split。输出：断言结果。
    def test_snapshot_conversion_keeps_row_alignment(self):
        source = {'metadata': {'max_n': 22}}
        for split in ('train', 'validation'):
            source[split] = {'snapshot_features': np.ones((2, 1451)),
                             'labels': np.array([1, 2]), 'masks': np.ones((2, 44)),
                             'episode_ids': np.array([1, 1])}
        result = snapshot_dataset(source)
        self.assertEqual(result['metadata']['encoder_version'], 'snapshot-v1')
        for split in ('train', 'validation'):
            self.assertIs(result[split]['features'], source[split]['snapshot_features'])
            self.assertIs(result[split]['labels'], source[split]['labels'])
            self.assertIs(result[split]['episode_ids'], source[split]['episode_ids'])

    # 作用：验证小预算实际运行与文件重载评估。输入：临时新目录。输出：断言结果。
    def test_small_end_to_end_benchmark(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'experiment'
            result = run_benchmark(output, episodes=2, epochs=1, pairs=1,
                                   train_ns=(8,), eval_ns=(8,), seed=71, eval_seed=91)
            self.assertEqual(json.loads((output / 'report.json').read_text(encoding='utf-8')), result)
            for name in ('linear.npz', 'relational_initial.npz', 'relational.npz', 'demonstrations.npz'):
                self.assertTrue((output / name).is_file())
            self.assertFalse(result['protocol']['evaluation_used_for_training'])
            for opponent in ('random', 'heuristic'):
                policies = result['evaluations']['8'][opponent]
                self.assertEqual(set(policies), {'untrained_relational', 'linear', 'relational'})
                for stats in policies.values():
                    self.assertEqual(len(stats['games']), 2)
                    self.assertEqual(stats['config']['seed'], 91)
            with patch('modes.tarot_race.benchmark.relational.collect_relational_demonstrations') as collect:
                with self.assertRaises(FileExistsError):
                    run_benchmark(output)
                collect.assert_not_called()


if __name__ == '__main__':
    unittest.main()
