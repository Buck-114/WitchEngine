"""Independent validation of the optional imitation artifact contracts."""
from contextlib import redirect_stderr
from copy import deepcopy
import io
from pathlib import Path
import tempfile
import unittest

import numpy as np

from modes.tarot_race.imitation import (
    BehaviorCloningPolicy, collect_demonstrations, main, masked_cross_entropy,
    save_model, load_model, train_behavior_cloning,
)


class ImitationContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = collect_demonstrations(episodes=2, seed=320, n=8, max_n=8)
        cls.model, _ = train_behavior_cloning(cls.data, epochs=1, seed=1)

    def test_nonfinite_training_rate_is_rejected(self):
        for rate in (float('nan'), float('inf'), -1.0, 0.0):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                train_behavior_cloning(self.data, epochs=1, learning_rate=rate)

    def test_model_encoder_and_shapes_are_validated_in_memory(self):
        for field, bad_value in (('encoder_version', 'wrong-version'),
                                 ('max_n', 9), ('feature_dim', 1)):
            bad = deepcopy(self.model)
            bad['metadata'][field] = bad_value
            with self.subTest(field=field), self.assertRaises(ValueError):
                BehaviorCloningPolicy(bad)
        bad = deepcopy(self.model)
        bad['weights'][0, 0] = np.nan
        with self.assertRaises(ValueError):
            BehaviorCloningPolicy(bad)

    def test_training_rejects_dataset_encoder_dimension_mismatch(self):
        bad = deepcopy(self.data)
        bad['metadata']['max_n'] = 9
        with self.assertRaises(ValueError):
            train_behavior_cloning(bad, epochs=1)

    def test_loss_rejects_negative_and_fractional_labels(self):
        for labels in ([-1], [2], [0.5]):
            with self.subTest(labels=labels), self.assertRaises(ValueError):
                masked_cross_entropy([[0.0, 1.0]], [[True, True]], labels)

    def test_save_path_does_not_gain_an_implicit_suffix(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'checkpoint'
            with self.assertRaises(ValueError):
                save_model(self.model, path)
            self.assertFalse(path.exists())
            self.assertFalse(path.with_suffix('.npz').exists())
            path = path.with_suffix('.npz')
            save_model(self.model, path)
            loaded = load_model(path)
            np.testing.assert_array_equal(loaded['weights'], self.model['weights'])
            with self.assertRaises(FileExistsError):
                save_model(self.model, path)

    def test_cli_checks_output_conflict_before_collecting(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            report = root / 'report.json'
            report.write_text('preserve this report', encoding='utf-8')
            data = root / 'data.npz'
            model = root / 'model.npz'
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(['all', '--episodes', '2', '--epochs', '1', '--n', '8',
                      '--data', str(data), '--model', str(model), '--report', str(report)])
            self.assertFalse(data.exists())
            self.assertFalse(model.exists())
            self.assertEqual(report.read_text(encoding='utf-8'), 'preserve this report')


if __name__ == '__main__':
    unittest.main()
