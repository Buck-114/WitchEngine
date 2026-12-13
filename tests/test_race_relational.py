import tempfile
import unittest
from pathlib import Path

import numpy as np

from modes.tarot_race.relational import (
    FEATURE_DIM, Policy, _loss_grad, collect_relational_demonstrations,
    encode_relational_observation, initialize_model, load_model, save_model, train,
)
from modes.tarot_race.training import TarotRaceEnv


class RelationalPolicyTests(unittest.TestCase):
    def test_value_renaming_preserves_nontrivial_relations(self):
        env = TarotRaceEnv(n=8, seed=5)
        obs = env.observe()
        for _ in range(4):
            obs, _, _, _, _ = env.step(obs['legal_actions'][0])
            if obs['memory'] and obs['first'] is not None:
                break
        self.assertTrue(obs['memory'])
        self.assertIsNotNone(obs['first'])
        x, mask = encode_relational_observation(obs, 8)
        changed = {**obs, 'fate': 9 - obs['fate']}
        changed['memory'] = [{**m, 'value': 9 - m['value']} for m in obs['memory']]
        changed['first'] = {**obs['first'], 'value': 9 - obs['first']['value']}
        x_changed, mask_changed = encode_relational_observation(changed, 8)
        self.assertEqual(x.shape, (16, FEATURE_DIM))
        self.assertTrue(np.array_equal(mask, mask_changed))
        self.assertTrue(np.array_equal(x, x_changed))
        self.assertNotIn('board', obs)
        self.assertNotIn('hidden', obs)

    def test_masked_gradients_match_finite_difference_for_all_parameters(self):
        model = initialize_model(2, max_n=8, hidden_dim=4)
        x = np.zeros((2, 16, FEATURE_DIM))
        x[0, 1, 2] = 1
        x[1, 4, 0] = .5
        mask = np.zeros((2, 16), bool)
        mask[:, [1, 4, 9]] = True
        labels = np.array([4, 9])
        loss, grads = _loss_grad(model, x, mask, labels)
        self.assertTrue(np.isfinite(loss))
        eps = 1e-6
        for key, index in (('W1', (2, 1)), ('b1', (1,)), ('W2', (1, 0)), ('b2', (0,))):
            old = model[key][index]
            model[key][index] = old + eps
            plus = _loss_grad(model, x, mask, labels)[0]
            model[key][index] = old - eps
            minus = _loss_grad(model, x, mask, labels)[0]
            model[key][index] = old
            numeric = (plus - minus) / (2 * eps)
            self.assertAlmostEqual(float(grads[key][index]), numeric, delta=1e-6, msg=key)

    def test_collect_train_policy_save_load(self):
        data = collect_relational_demonstrations(
            episodes=4, seed=31, ns=(8, 12), max_n=12,
            include_snapshot=True, max_steps=80)
        self.assertEqual(data['train']['snapshot_features'].shape[0], len(data['train']['labels']))
        self.assertTrue(set(data['train']['episode_ids']).isdisjoint(data['validation']['episode_ids']))
        model = initialize_model(3, max_n=12)
        trained, report = train(model, data, epochs=3, batch_size=32, learning_rate=.03)
        self.assertLess(report['trained']['train']['loss'], report['untrained']['train']['loss'])
        obs = TarotRaceEnv(n=8, seed=88).observe()
        action = Policy(trained).choose_action(obs)
        self.assertIn(action, obs['legal_actions'])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'model.npz'
            save_model(trained, path)
            self.assertIn(Policy(load_model(path)).choose_action(obs), obs['legal_actions'])
            with self.assertRaises(FileExistsError):
                save_model(trained, path)

    def test_rejects_invalid_inputs(self):
        with self.assertRaises(ValueError):
            initialize_model(-1)
        with self.assertRaises(ValueError):
            encode_relational_observation({}, 8)
        model = initialize_model(0, max_n=8)
        split = {'features': np.zeros((1, 16, FEATURE_DIM)),
                 'masks': np.zeros((1, 16), bool), 'labels': np.array([0]),
                 'episode_ids': np.array([1])}
        data = {'train': split, 'validation': {**split, 'episode_ids': np.array([2])},
                'metadata': {'max_n': 8, 'feature_version': 1, 'encoder_version': 'relational-v1'}}
        with self.assertRaises(ValueError):
            train(model, data)
        with self.assertRaises(ValueError):
            collect_relational_demonstrations(episodes=2001)


if __name__ == '__main__':
    unittest.main()
