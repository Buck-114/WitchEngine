"""Focused contracts for bounded relational continuation training."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from modes.tarot_race import relational
from modes.tarot_race.continuation import run_continuation


class RaceContinuationTests(unittest.TestCase):
    def make_source(self, path):
        model = relational.initialize_model(91, max_n=22, hidden_dim=3,
                                            encoder_version=relational.DUAL_ARRAY_ENCODER_VERSION)
        model['metadata']['training_episode_seeds'] = [12000, 12001]
        model['metadata']['validation_episode_seeds'] = [12002]
        relational.save_model(model, path)
        return model

    @staticmethod
    def sha(path):
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()

    def test_tiny_end_to_end_preserves_source_and_cumulative_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            source_path = Path(folder) / 'source.npz'
            output = Path(folder) / 'run'
            source = self.make_source(source_path)
            before_hash = self.sha(source_path)
            result = run_continuation(
                output, source_model=source_path, episodes=2, blocks=2,
                epochs_per_block=1, pairs=1, seed=30000, eval_seed=90000,
                train_ns=(8,), eval_ns=(8,), progress=False)
            self.assertEqual(before_hash, self.sha(source_path))
            self.assertEqual(result['source_sha256_pre'], before_hash)
            self.assertEqual(result['source_sha256_post'], before_hash)
            self.assertEqual(result['protocol']['total_games'], 14)
            self.assertEqual(len(result['evaluations']['8']), 7)
            for filename in ('initial.npz', 'relational.npz', 'relational_final.npz',
                             'demonstrations.npz', 'training.json', 'report.json'):
                self.assertTrue((output / filename).is_file())
            loaded = relational.load_model(output / 'relational.npz')
            self.assertEqual(loaded['metadata']['training_episode_seeds'],
                             sorted(set(source['metadata']['training_episode_seeds']) |
                                    set(json.loads((output / 'training.json').read_text())['dataset']['train_episode_seeds'])))
            self.assertEqual(loaded['metadata']['validation_episode_seeds'],
                             sorted(set(source['metadata']['validation_episode_seeds']) |
                                    set(json.loads((output / 'training.json').read_text())['dataset']['validation_episode_seeds'])))
            self.assertEqual(source['metadata']['training_episode_seeds'], [12000, 12001])
            with self.assertRaises(FileExistsError):
                run_continuation(output, source_model=source_path, episodes=2, blocks=2,
                                 epochs_per_block=1, pairs=1, seed=30000,
                                 eval_seed=90000, train_ns=(8,), eval_ns=(8,), progress=False)

    def test_selection_includes_epoch0_and_saves_best_block_weights(self):
        with tempfile.TemporaryDirectory() as folder:
            source_path = Path(folder) / 'source.npz'
            output = Path(folder) / 'run'
            self.make_source(source_path)
            actual_train = relational.train
            trained_models = []

            def train_and_capture(model, *args, **kwargs):
                trained, report = actual_train(model, *args, **kwargs)
                trained_models.append(deepcopy(trained))
                return trained, report

            with patch('modes.tarot_race.continuation.relational.train', side_effect=train_and_capture), \
                 patch('modes.tarot_race.continuation.relational.evaluate_imitation',
                       side_effect=[{'cross_entropy': 0.7}, {'cross_entropy': 0.5},
                                    {'cross_entropy': 0.4}, {'cross_entropy': 0.6},
                                    {'cross_entropy': 0.8}, {'cross_entropy': 0.4}]):
                result = run_continuation(
                    output, source_model=source_path, episodes=2, blocks=2,
                    epochs_per_block=1, pairs=1, seed=31000, eval_seed=91000,
                    train_ns=(8,), eval_ns=(8,), progress=False)
            self.assertEqual([entry['validation_cross_entropy']
                              for entry in result['selection_history']], [0.5, 0.4, 0.6])
            self.assertEqual(result['selected_checkpoint'], 'block1')
            selected = relational.load_model(output / 'relational.npz')
            final = relational.load_model(output / 'relational_final.npz')
            for key in ('W1', 'b1', 'W2', 'b2'):
                np.testing.assert_array_equal(selected[key], trained_models[0][key])
                np.testing.assert_array_equal(final[key], trained_models[1][key])

    def test_tied_or_worse_validation_keeps_epoch0(self):
        with tempfile.TemporaryDirectory() as folder:
            source_path = Path(folder) / 'source.npz'
            output = Path(folder) / 'run'
            source = self.make_source(source_path)
            with patch('modes.tarot_race.continuation.relational.evaluate_imitation',
                       side_effect=[{'cross_entropy': 0.8}, {'cross_entropy': 0.5},
                                    {'cross_entropy': 0.5}, {'cross_entropy': 0.6},
                                    {'cross_entropy': 0.9}, {'cross_entropy': 0.5}]):
                result = run_continuation(
                    output, source_model=source_path, episodes=2, blocks=2,
                    epochs_per_block=1, pairs=1, seed=33000, eval_seed=93000,
                    train_ns=(8,), eval_ns=(8,), progress=False)
            self.assertEqual(result['selected_checkpoint'], 'epoch0')
            selected = relational.load_model(output / 'relational.npz')
            for key in ('W1', 'b1', 'W2', 'b2'):
                np.testing.assert_array_equal(selected[key], source[key])

    def test_overlap_rejected_before_output_creation_and_source_overlap_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            source_path = Path(folder) / 'source.npz'
            source = self.make_source(source_path)
            output = Path(folder) / 'rejected'
            with self.assertRaisesRegex(ValueError, 'overlap'):
                run_continuation(output, source_model=source_path, episodes=2, blocks=1,
                                 epochs_per_block=1, pairs=1, seed=30000,
                                 eval_seed=30001, train_ns=(8,), eval_ns=(8,), progress=False)
            self.assertFalse(output.exists())
            source['metadata']['validation_episode_seeds'] = [12001]
            invalid_path = Path(folder) / 'invalid.npz'
            relational.save_model(source, invalid_path)
            with self.assertRaisesRegex(ValueError, 'source training/validation'):
                run_continuation(output, source_model=invalid_path, episodes=2, blocks=1,
                                 epochs_per_block=1, pairs=1, seed=32000,
                                 eval_seed=92000, train_ns=(8,), eval_ns=(8,), progress=False)
            self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
