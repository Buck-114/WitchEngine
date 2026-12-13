import unittest

import numpy as np

from modes.tarot_race.dual_policy import DualArrayRacePolicy
from modes.tarot_race.relational import (
    DUAL_ARRAY_ENCODER_VERSION, DUAL_ARRAY_FEATURE_NAMES,
    encode_dual_array_observation, initialize_model, Policy,
)


class DualArrayPolicyTests(unittest.TestCase):
    def obs(self):
        n = 8
        return {
            'n': n, 'target_score': 10, 'turn': 0, 'scores': [0, 0],
            'fate': 3, 'phase': 'first', 'first': None,
            'legal_actions': list(range(1, 17)), 'steps': 0,
            'card_state': {'pair_map': [0] * 17,
                           'possible_values': [[] for _ in range(17)],
                           'removed': []},
        }

    def test_age_not_used_and_value_renaming_is_equivariant(self):
        obs = self.obs()
        obs['card_state']['possible_values'][1] = [3]
        obs['card_state']['pair_map'][1] = 1
        a = encode_dual_array_observation(obs, 8)[0]
        changed = dict(obs, memory=[{'age': 999, 'value': 99}])
        b = encode_dual_array_observation(changed, 8)[0]
        np.testing.assert_array_equal(a, b)
        renamed = self.obs()
        renamed['fate'] = 5
        renamed['card_state']['possible_values'][1] = [5]
        renamed['card_state']['pair_map'][1] = 1
        c = encode_dual_array_observation(renamed, 8)[0]
        np.testing.assert_array_equal(a, c)
        self.assertEqual(len(DUAL_ARRAY_FEATURE_NAMES), 13)

    def test_unknown_match_probability_uses_remaining_multiplicity(self):
        obs = self.obs()
        features, _ = encode_dual_array_observation(obs, 8)
        expected = 1 / 15  # after drawing one of sixteen unknown cards
        self.assertAlmostEqual(features[0, 1], expected, places=6)
        self.assertAlmostEqual(features[0, 12], 1.0, places=6)

    def test_public_distribution_and_seat_relative_features(self):
        obs = self.obs()
        obs['card_state']['pair_map'][1:3] = [2, 1]
        obs['card_state']['possible_values'][1:3] = [[2, 5], [2, 5]]
        distributions = DualArrayRacePolicy.card_distributions(obs)
        np.testing.assert_array_equal(distributions[1, [2, 5]], [0.5, 0.5])
        self.assertEqual(distributions.shape, (17, 9))
        baseline, _ = encode_dual_array_observation(obs, 8)
        swapped = dict(obs, turn=1, scores=[0, 0])
        mirrored, _ = encode_dual_array_observation(swapped, 8)
        np.testing.assert_array_equal(baseline, mirrored)

    def test_known_paired_group_cannot_match_itself(self):
        obs = self.obs()
        obs['card_state']['pair_map'][1:3] = [2, 1]
        obs['card_state']['possible_values'][1] = [2, 5]
        obs['card_state']['possible_values'][2] = [2, 5]
        obs['legal_actions'] = list(range(1, 17))
        policy = DualArrayRacePolicy(seed=1)
        pairs, possible, removed = policy._snapshot(obs)
        counts = policy._counts(8, pairs, possible, removed)
        self.assertEqual(policy._p_match(1, 2, pairs, possible, removed, counts), 0)

    def test_known_deterministic_winning_pair_selected(self):
        obs = self.obs()
        obs['scores'] = [9, 0]
        obs['first'] = {'position': 1, 'value': 4}
        obs['phase'] = 'second'
        obs['legal_actions'].remove(1)
        obs['card_state']['possible_values'][1] = [4]
        obs['card_state']['possible_values'][2] = [4]
        obs['card_state']['pair_map'][1:3] = [1, 2]
        self.assertEqual(DualArrayRacePolicy(seed=3).choose_action(obs), 2)

    def test_v2_model_dispatch_uses_encoder_contract(self):
        model = initialize_model(2, max_n=8, encoder_version=DUAL_ARRAY_ENCODER_VERSION)
        self.assertEqual(model['metadata']['encoder_version'], DUAL_ARRAY_ENCODER_VERSION)
        self.assertEqual(model['metadata']['feature_names'], list(DUAL_ARRAY_FEATURE_NAMES))
        obs = self.obs()
        action = Policy(model, seed=1).choose_action(obs)
        self.assertIn(action, obs['legal_actions'])


if __name__ == '__main__':
    unittest.main()
