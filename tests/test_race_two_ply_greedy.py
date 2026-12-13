import unittest

from modes.tarot_race.agent.two_ply_greedy import TwoPlyGreedyRacePolicy
from modes.tarot_race.training import TarotRaceEnv


class TwoPlyGreedyRacePolicyTests(unittest.TestCase):
    @staticmethod
    def observation(n=8):
        return {
            'n': n, 'target_score': 4, 'turn': 0, 'scores': [0, 0],
            'fate': n, 'phase': 'first', 'first': None,
            'legal_actions': list(range(1, 2 * n + 1)),
            'card_state': {
                'pair_map': [0] * (2 * n + 1),
                'possible_values': [[] for _ in range(2 * n + 1)],
                'removed': [],
            },
        }

    def test_score_potential_scales_with_remaining_race(self):
        potential = TwoPlyGreedyRacePolicy._score_potential
        self.assertEqual(potential(0, 0, 4), 0.0)
        early_point = potential(1, 0, 4)
        late_point = potential(3, 2, 4)
        self.assertAlmostEqual(early_point, 1 / 7)
        self.assertAlmostEqual(late_point, 1 / 3)
        self.assertGreater(late_point, early_point)

        for own_score in range(4):
            for enemy_score in range(4):
                value = potential(own_score, enemy_score, 4)
                self.assertAlmostEqual(
                    value, -potential(enemy_score, own_score, 4))
                if own_score < 3:
                    self.assertGreater(
                        potential(own_score + 1, enemy_score, 4), value)
                if enemy_score < 3:
                    self.assertLess(
                        potential(own_score, enemy_score + 1, 4), value)

    def test_score_potential_has_exact_terminal_values(self):
        potential = TwoPlyGreedyRacePolicy._score_potential
        self.assertEqual(potential(4, 2, 4), 1.0)
        self.assertEqual(potential(2, 4, 4), -1.0)

    def test_fate_match_can_win_two_points_before_reply(self):
        obs = self.observation()
        policy = TwoPlyGreedyRacePolicy(seed=2)
        state = policy._snapshot(obs)
        state[1][1] = {obs['fate']}
        state[1][2] = {obs['fate']}
        after_first = policy._apply_reveal(state, 1, obs['fate'])
        utility = policy._round_utility(
            after_first, 1, obs['fate'], 2, obs['fate'],
            own_score=2, enemy_score=0, n=obs['n'], fate=obs['fate'],
            target=4, cache={})
        self.assertEqual(utility, 1.0)

    def test_non_fate_match_at_two_points_is_not_terminal(self):
        obs = self.observation()
        policy = TwoPlyGreedyRacePolicy(seed=2)
        state = policy._snapshot(obs)
        state[1][1] = {1}
        state[1][2] = {1}
        state[2].update(range(3, 2 * obs['n'] + 1))
        after_first = policy._apply_reveal(state, 1, 1)
        utility = policy._round_utility(
            after_first, 1, 1, 2, 1, own_score=2, enemy_score=0,
            n=obs['n'], fate=obs['fate'], target=4, cache={})
        self.assertAlmostEqual(utility, 3 / 5)

    def test_first_pick_prefers_a_guaranteed_immediate_win(self):
        obs = self.observation()
        obs['scores'] = [3, 0]
        obs['card_state']['pair_map'][1:3] = [1, 2]
        obs['card_state']['possible_values'][1:3] = [[1], [1]]
        action = TwoPlyGreedyRacePolicy(seed=2).choose_action(obs)
        self.assertIn(action, (1, 2))

    def test_second_pick_completes_a_guaranteed_immediate_win(self):
        obs = self.observation()
        obs['scores'] = [3, 0]
        obs['phase'] = 'second'
        obs['first'] = {'position': 1, 'value': 1}
        obs['legal_actions'].remove(1)
        obs['card_state']['pair_map'][1:3] = [1, 2]
        obs['card_state']['possible_values'][1:3] = [[1], [1]]
        self.assertEqual(TwoPlyGreedyRacePolicy(seed=2).choose_action(obs), 2)

    def test_opponent_value_finds_certain_winning_pair(self):
        obs = self.observation()
        obs['card_state']['pair_map'][1:3] = [1, 2]
        obs['card_state']['possible_values'][1:3] = [[1], [1]]
        policy = TwoPlyGreedyRacePolicy(seed=2)
        state = policy._snapshot(obs)
        value = policy._opponent_next_value(
            state, obs['n'], own_score=0, enemy_score=3,
            fate=obs['fate'], target=4, cache={})
        self.assertEqual(value, -1.0)

    def test_failed_round_creates_public_fair_swap_block(self):
        obs = self.observation()
        policy = TwoPlyGreedyRacePolicy(seed=2)
        state = policy._snapshot(obs)
        after_first = policy._apply_reveal(state, 1, 2)
        after_second = policy._apply_reveal(after_first, 2, 4)
        after_fail = policy._settle(after_second, 1, 2, 2, 4)
        pair_map, possible, _ = after_fail
        self.assertEqual(pair_map[1:3], [2, 1])
        self.assertEqual(possible[1], {2, 4})
        self.assertEqual(possible[2], {2, 4})

    def test_policy_uses_only_public_observation_and_returns_legal_actions(self):
        env = TarotRaceEnv(n=8, seed=19, max_steps=40)
        policy = TwoPlyGreedyRacePolicy(seed=3)
        for _ in range(12):
            observation = env.observe()
            action = policy.choose_action(observation)
            self.assertIn(action, observation['legal_actions'])
            observation, _, terminated, truncated, _ = env.step(action)
            if terminated or truncated:
                break


if __name__ == '__main__':
    unittest.main()
