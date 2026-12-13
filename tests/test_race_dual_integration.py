"""Public dual-array integration, version isolation and experiment contracts."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from modes.tarot_race import relational
from modes.tarot_race.agent.race_policy import RandomRacePolicy
from modes.tarot_race.benchmark import run_benchmark
from modes.tarot_race.public_state import public_state_from_observation
from modes.tarot_race.training import TarotRaceEnv


class DualArrayIntegrationTests(unittest.TestCase):
    def test_incremental_state_matches_public_replay_and_true_support(self):
        for n in (8, 12, 22):
            for seed in range(3):
                env = TarotRaceEnv(n=n, seed=seed, max_steps=80)
                policy = RandomRacePolicy(seed=seed + 70)
                while not (env.terminated or env.truncated):
                    obs, *_ = env.step(policy.choose_action(env.observe()))
                    replay_input = deepcopy(obs)
                    replay_input.pop('card_state')
                    self.assertEqual(obs['card_state'], public_state_from_observation(replay_input))
                    state = obs['card_state']
                    for position in range(1, 2 * n + 1):
                        if position in obs['removed']:
                            continue
                        values = state['possible_values'][position]
                        if values:
                            self.assertIn(env._game.witch.agent.values[position], values)
                        partner = state['pair_map'][position]
                        if partner not in (0, position):
                            self.assertEqual(state['pair_map'][partner], position)
                            actual = {env._game.witch.agent.values[position],
                                      env._game.witch.agent.values[partner]}
                            self.assertEqual(actual, set(values))

    def test_dual_observation_and_policy_do_not_read_hidden_board(self):
        with patch('modes.tarot_race.training.TarotRaceGame.card_values',
                   side_effect=AssertionError('hidden read')):
            env = TarotRaceEnv(n=8, seed=42, max_steps=50)
            model = relational.initialize_model(3, encoder_version='dual-array-v1')
            policy = relational.Policy(model, seed=9)
            initial = env.observe()
            while not (env.terminated or env.truncated):
                obs = env.observe()
                self.assertIn(policy.choose_action(obs), obs['legal_actions'])
                env.step(policy.choose_action(obs))
            self.assertEqual(env.reset(), initial)

    def test_same_shape_wrong_encoder_cannot_train(self):
        data = relational.collect_relational_demonstrations(
            episodes=2, ns=(8,), seed=710, encoder_version='dual-array-v1')
        old = relational.initialize_model(4)
        with self.assertRaises(ValueError):
            relational.train(old, data, epochs=1)
        new = relational.initialize_model(4, encoder_version='dual-array-v1')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'dual.npz'
            relational.save_model(new, path)
            restored = relational.load_model(path)
            self.assertEqual(restored['metadata']['encoder_version'], 'dual-array-v1')
            obs = TarotRaceEnv(n=8, seed=17).observe()
            features, mask = relational.encode_dual_array_observation(obs)
            self.assertEqual(features.shape, (44, 13))
            self.assertEqual(int(mask.sum()), 16)
            changed = deepcopy(obs)
            changed['steps'] = 10000
            changed['memory'] = [{'position': 1, 'value': 8, 'age': 999, 'removed': False}]
            same, same_mask = relational.encode_dual_array_observation(changed)
            np.testing.assert_array_equal(features, same)
            np.testing.assert_array_equal(mask, same_mask)

    def test_fate_pair_immediate_win_and_seat_reversal(self):
        from modes.tarot_race.dual_policy import DualArrayRacePolicy
        obs = TarotRaceEnv(n=8, fate=3).observe()
        obs['scores'] = [2, 1]
        state = obs['card_state']
        state['pair_map'][1:5] = [1, 2, 3, 4]
        state['possible_values'][1:5] = [[1], [1], [3], [3]]
        policy = DualArrayRacePolicy(1)
        self.assertIn(policy.choose_action(obs), (3, 4))
        features, mask = relational.encode_dual_array_observation(obs)
        self.assertEqual(features[0, 2], 1.0)
        self.assertEqual(features[2, 2], 2.0)
        self.assertEqual(features[0, 3], 0.0)
        self.assertEqual(features[2, 3], 1.0)
        mirrored = deepcopy(obs)
        mirrored['turn'] = 1
        mirrored['scores'] = list(reversed(obs['scores']))
        other, other_mask = relational.encode_dual_array_observation(mirrored)
        np.testing.assert_array_equal(features, other)
        np.testing.assert_array_equal(mask, other_mask)

    def test_position_permutation_preserves_candidate_features(self):
        env = TarotRaceEnv(n=8, seed=25)
        policy = RandomRacePolicy(17)
        for _ in range(17):
            env.step(policy.choose_action(env.observe()))
        obs = env.observe()
        permutation = [0] + list(range(16, 0, -1))
        changed = deepcopy(obs)
        state = changed['card_state']
        for old in range(1, 17):
            new = permutation[old]
            state['pair_map'][new] = permutation[obs['card_state']['pair_map'][old]]
            state['possible_values'][new] = list(obs['card_state']['possible_values'][old])
        state['removed'] = sorted(permutation[p] for p in obs['removed'])
        changed['legal_actions'] = [permutation[p] for p in obs['legal_actions']]
        changed['first']['position'] = permutation[obs['first']['position']]
        features, mask = relational.encode_dual_array_observation(obs)
        permuted, permuted_mask = relational.encode_dual_array_observation(changed)
        for old in range(1, 17):
            np.testing.assert_array_equal(features[old - 1], permuted[permutation[old] - 1])
            self.assertEqual(mask[old - 1], permuted_mask[permutation[old] - 1])

    def test_new_benchmark_records_teacher_versions_and_fresh_seed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'dual'
            report = run_benchmark(root, episodes=2, epochs=1, pairs=1,
                                   train_ns=(8,), eval_ns=(8,), seed=700,
                                   eval_seed=60000, encoder_version='dual-array-v1')
            self.assertEqual(report['protocol']['teacher'], 'DualArrayRacePolicy')
            self.assertEqual(report['data']['encoder_version'], 'dual-array-v1')
            results = report['evaluations']['8']
            self.assertIn('legacy_heuristic', results)
            self.assertIn('heuristic_vs_legacy_reference', results)
            self.assertEqual(json.loads((root / 'report.json').read_text()), report)
            for opponent in ('random', 'heuristic', 'legacy_heuristic'):
                for result in results[opponent].values():
                    self.assertEqual(result['config']['seed'], 60000)
                    self.assertEqual(len(result['games']), 2)
            rejected = Path(directory) / 'bad'
            with self.assertRaises(ValueError):
                run_benchmark(rejected, encoder_version='not-a-version')
            self.assertFalse(rejected.exists())


if __name__ == '__main__':
    unittest.main()
