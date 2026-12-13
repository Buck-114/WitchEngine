"""Public-information, transition and reproducibility tests for race training."""
from copy import deepcopy
import contextlib
import io
import json
import pickle
import subprocess
import sys
import unittest
from unittest.mock import patch

from modes.tarot_race.agent.race_policy import HeuristicRacePolicy, RandomRacePolicy
from modes.tarot_race.training import TarotRaceEnv, evaluate_paired, main


# 作用：验证训练信息边界与状态转换。输入：测试运行器。输出：断言结果。
class RaceTrainingTests(unittest.TestCase):
    """Exercise the public API and use private state only as a test oracle."""

    # 作用：执行下述专项验证。输入：测试实例。输出：断言成功或异常。
    def test_initial_information_and_hidden_state_independence(self):
        """Verify initial public keys and independence from unrevealed board data."""
        with patch('modes.tarot_race.training.TarotRaceGame.card_values',
                   side_effect=AssertionError('hidden board read')):
            env = TarotRaceEnv(n=8, seed=42)
            obs = env.observe()
            self.assertEqual(set(obs), {
                'n', 'target_score', 'turn', 'phase', 'scores', 'fate',
                'claimed', 'removed', 'first', 'steps', 'turns',
                'steps_remaining', 'legal_actions', 'action_mask', 'history', 'memory',
                'terminated', 'truncated', 'winner', 'card_state'})
            self.assertEqual(obs['history'], [])
            self.assertEqual(obs['memory'], [])
            self.assertEqual(obs['legal_actions'], list(range(1, 17)))
            self.assertNotIn('seed', json.dumps(obs))
            self.assertEqual(env._game.human_seats, [True, True])
            env._game.witch.agent.values[1], env._game.witch.agent.values[2] = (
                env._game.witch.agent.values[2], env._game.witch.agent.values[1])
            self.assertEqual(obs, env.observe())
            env.step(1)
            env.step(2)

    # 作用：执行下述专项验证。输入：测试实例。输出：断言成功或异常。
    def test_public_history_shared_and_old_memory_not_refreshed(self):
        """Force a hidden mismatch swap; old public values persist and age."""
        env = TarotRaceEnv(n=8, seed=3)
        env._game.witch.agent.swap_probability = 1.0
        first = 1
        second = next(position for position in env.legal_actions()
                      if env._game.witch.agent.values[position] !=
                      env._game.witch.agent.values[first])
        obs, reward, terminated, truncated, info = env.step(first)
        first_value = info['reveal']['value']
        self.assertEqual(obs['first'], {'position': first, 'value': first_value})
        self.assertFalse(obs['action_mask'][first - 1])
        self.assertEqual([index + 1 for index, allowed in enumerate(obs['action_mask'])
                          if allowed], obs['legal_actions'])
        obs, reward, terminated, truncated, info = env.step(second)
        self.assertFalse(info['matched'])
        self.assertEqual(obs['turn'], 1)
        self.assertEqual(obs['phase'], 'first')
        self.assertEqual([event['seat'] for event in obs['history']], [0, 0])
        memory = {item['position']: item for item in obs['memory']}
        self.assertEqual(memory[first]['value'], first_value)
        self.assertNotEqual(memory[first]['value'], env._game.witch.agent.values[first])
        self.assertEqual(memory[first]['age'], 1)
        third = next(position for position in env.legal_actions()
                     if position not in (first, second))
        obs, *_ = env.step(third)
        memory = {item['position']: item for item in obs['memory']}
        self.assertEqual(memory[first]['age'], 2)
        self.assertEqual(memory[first]['value'], first_value)
        self.assertEqual(obs['history'][-1]['seat'], 1)
        self.assertEqual(len(obs['history']), 3)
        self.assertEqual(reward, (0.0, 0.0))
        self.assertFalse(terminated or truncated)

    # 作用：执行下述专项验证。输入：测试实例。输出：断言成功或异常。
    def test_observation_and_info_are_detached(self):
        """Mutate returned containers and verify environment state is unchanged."""
        env = TarotRaceEnv(n=8)
        obs, _, _, _, info = env.step(1)
        expected = env.observe()
        obs['history'][0]['value'] = 999
        obs['memory'][0]['value'] = 999
        obs['first']['value'] = 999
        obs['scores'][0] = 999
        obs['legal_actions'].clear()
        obs['card_state']['pair_map'][1] = 999
        obs['card_state']['possible_values'][1].clear()
        info['reveal']['value'] = 999
        self.assertEqual(env.observe(), expected)

    # 作用：执行下述专项验证。输入：测试实例。输出：断言成功或异常。
    def test_invalid_actions_do_not_mutate(self):
        """Reject bad types/ranges/repeated/removed positions without RNG changes."""
        env = TarotRaceEnv(n=8, seed=9)
        for action in (0, -1, 17, True, False, 1.0, '1', None, [], {}):
            before = pickle.dumps(env.__dict__)
            with self.assertRaises(ValueError):
                env.step(action)
            self.assertEqual(pickle.dumps(env.__dict__), before)
        env.step(1)
        before = pickle.dumps(env.__dict__)
        with self.assertRaises(ValueError):
            env.step(1)
        self.assertEqual(pickle.dumps(env.__dict__), before)
        mate = next(position for position in env.legal_actions()
                    if env._game.witch.agent.values[position] == env._game.first_value)
        obs, *_ = env.step(mate)
        self.assertIn(1, obs['removed'])
        before = pickle.dumps(env.__dict__)
        with self.assertRaises(ValueError):
            env.step(1)
        self.assertEqual(pickle.dumps(env.__dict__), before)

    # 作用：执行下述专项验证。输入：测试实例。输出：断言成功或异常。
    def test_seed_reproduces_complete_episode_and_reset(self):
        """Repeat fixed policy/environment seeds and compare every transition."""
        trajectories = []
        env = TarotRaceEnv(n=8, seed=13, max_steps=150)
        initial = env.observe()
        for _ in range(2):
            self.assertEqual(env.reset(seed=13), initial)
            policy = RandomRacePolicy(seed=11)
            transitions = []
            while not (env.terminated or env.truncated):
                result = env.step(policy.choose_action(env.observe()))
                transitions.append(result)
            trajectories.append(transitions)
        self.assertEqual(trajectories[0], trajectories[1])
        self.assertEqual(env.reset(), initial)

    # 作用：执行下述专项验证。输入：测试实例。输出：断言成功或异常。
    def test_truncation_and_ended_step(self):
        """Budget is measured in flips; truncation has zero rewards and freezes."""
        for budget in (1, 2):
            env = TarotRaceEnv(n=8, max_steps=budget)
            for _ in range(budget):
                obs, rewards, terminated, truncated, _ = env.step(env.legal_actions()[0])
            self.assertFalse(terminated)
            self.assertTrue(truncated)
            self.assertIsNone(obs['winner'])
            self.assertEqual(rewards, (0.0, 0.0))
            self.assertEqual(obs['steps'], budget)
            self.assertEqual(obs['legal_actions'], [])
            self.assertEqual(obs['action_mask'], [False] * 16)
            self.assertEqual(obs['phase'], 'second' if budget == 1 else 'first')
            before = pickle.dumps(env.__dict__)
            with self.assertRaises(RuntimeError):
                env.step(1)
            self.assertEqual(pickle.dumps(env.__dict__), before)
            self.assertFalse(env.reset()['truncated'])

    # 作用：执行下述专项验证。输入：测试实例。输出：断言成功或异常。
    def test_both_winner_rewards_and_terminal_budget_priority(self):
        """Use oracle pairs to reach each winner; termination wins budget tie."""
        for desired_winner in (0, 1):
            env = TarotRaceEnv(n=8, seed=5, fate=8, max_steps=14 + 2 * desired_winner)
            if desired_winner == 1:
                env.step(1)
                mismatch = next(position for position in env.legal_actions()
                                if env._game.witch.agent.values[position] != env._game.first_value)
                env.step(mismatch)
            while not env.terminated:
                values = env._game.witch.agent.values
                first = next(position for position in env.legal_actions()
                             if values[position] != 8)
                env.step(first)
                second = next(position for position in env.legal_actions()
                              if values[position] == env._game.first_value)
                obs, rewards, terminated, truncated, info = env.step(second)
                self.assertTrue(info['matched'])
                if not terminated:
                    self.assertEqual(rewards, (0.0, 0.0))
            self.assertEqual(obs['winner'], desired_winner)
            self.assertEqual(rewards[desired_winner], 1.0)
            self.assertEqual(rewards[1 - desired_winner], -1.0)
            self.assertEqual(sum(rewards), 0)
            self.assertFalse(truncated)
            self.assertEqual(obs['steps_remaining'], 0)
            with self.assertRaises(RuntimeError):
                env.step(1)

    # 作用：执行下述专项验证。输入：测试实例。输出：断言成功或异常。
    def test_fate_pair_awards_two_points(self):
        """Pick the fate pair using a test oracle; verify public score/claims."""
        env = TarotRaceEnv(n=8, fate=3)
        pair = [position for position in env.legal_actions()
                if env._game.witch.agent.values[position] == 3]
        env.step(pair[0])
        obs, rewards, _, _, info = env.step(pair[1])
        self.assertTrue(info['matched'])
        self.assertEqual(obs['scores'], [2, 0])
        self.assertEqual(obs['claimed'], [[3], []])
        self.assertEqual(rewards, (0.0, 0.0))
        self.assertEqual(obs['turn'], 1)

    # 作用：执行下述专项验证。输入：测试实例。输出：断言成功或异常。
    def test_policies_use_public_data_and_race_freshness(self):
        """Synthetic public observations suffice for seeded scoring decisions."""
        obs = TarotRaceEnv(n=8).observe()
        obs['fate'] = 8
        obs['legal_actions'] = [1, 2, 3, 4]
        obs['memory'] = [dict(position=p, value=1 if p < 3 else 8,
                              seen_step=0, age=0, removed=False) for p in range(1, 5)]
        original = deepcopy(obs)
        self.assertIn(HeuristicRacePolicy(4).choose_action(obs), (3, 4))
        self.assertEqual(obs, original)
        for entry in obs['memory'][2:]:
            entry['age'] = 20
        self.assertIn(HeuristicRacePolicy(4).choose_action(obs), (1, 2))
        obs['first'] = {'position': 4, 'value': 8}
        obs['legal_actions'] = [1, 2, 3]
        self.assertEqual(HeuristicRacePolicy(4).choose_action(obs), 3)
        for policy_type in (RandomRacePolicy, HeuristicRacePolicy):
            a, b = policy_type(10), policy_type(10)
            self.assertEqual([a.choose_action(obs) for _ in range(12)],
                             [b.choose_action(obs) for _ in range(12)])
            obs_empty = dict(obs, legal_actions=[])
            with self.assertRaises(ValueError):
                a.choose_action(obs_empty)

    # 作用：执行下述专项验证。输入：测试实例。输出：断言成功或异常。
    def test_paired_evaluation_swaps_seats_and_reproduces(self):
        """Check paired boards/identity seeds, reproducibility and truncations."""
        calls = []

        # 作用：记录A随机源。输入：种子。输出：随机策略。
        def factory_a(seed):
            """Record identity-A RNG seed; return a public random policy."""
            calls.append(('a', seed))
            return RandomRacePolicy(seed)

        # 作用：记录B随机源。输入：种子。输出：随机策略。
        def factory_b(seed):
            """Record identity-B RNG seed; return a public random policy."""
            calls.append(('b', seed))
            return RandomRacePolicy(seed)

        report = evaluate_paired(factory_a, factory_b, pairs=3, seed=5, n=8, max_steps=3)
        self.assertEqual(report, evaluate_paired(factory_a, factory_b,
                                                pairs=3, seed=5, n=8, max_steps=3))
        self.assertEqual(report['truncations'], 6)
        self.assertEqual(report['wins'], [0, 0])
        self.assertEqual(report['mean_a_return'], 0)
        for index in range(3):
            first, second = report['games'][2 * index:2 * index + 2]
            self.assertEqual((first['a_seat'], second['a_seat']), (0, 1))
            self.assertEqual(first['board_seed'], second['board_seed'])
            self.assertEqual(calls[4 * index:4 * index + 2],
                             calls[4 * index + 2:4 * index + 4])
        normal = evaluate_paired(pairs=2, seed=7, n=8, max_steps=150)
        self.assertEqual(sum(normal['wins']) + normal['truncations'], 4)
        self.assertEqual(sum(normal['seat_wins']), sum(normal['wins']))
        self.assertEqual(normal['mean_a_return'],
                         (normal['wins'][0] - normal['wins'][1]) / 4)

    # 作用：执行下述专项验证。输入：测试实例。输出：断言成功或异常。
    def test_validation_and_cli(self):
        """Reject unbounded/invalid configuration and parse actual CLI JSON."""
        for kwargs in ({'n': 7}, {'n': 8.5}, {'max_steps': 0}, {'max_steps': True},
                       {'fate': 0}, {'fate': 13}, {'seed': None}):
            with self.assertRaises(ValueError):
                TarotRaceEnv(**kwargs)
        for kwargs in ({'pairs': 0}, {'pairs': 10001}, {'pairs': True},
                       {'max_steps': 10001}, {'max_steps': 0}):
            with self.assertRaises(ValueError):
                evaluate_paired(**kwargs)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main(['--pairs', '1', '--n', '8', '--max-steps', '2', '--seed', '9'])
        report = json.loads(output.getvalue())
        self.assertEqual(report['truncations'], 2)
        self.assertEqual(report['policies'], ['heuristic', 'random'])

    # 作用：执行下述专项验证。输入：测试实例。输出：断言成功或异常。
    def test_import_and_episode_without_ui_dependencies(self):
        """Block pygame/game imports in a fresh interpreter; run public policies."""
        code = '''
import importlib.abc
import sys
# 作用：阻断界面依赖。输入：无。输出：导入检查器。
class NoUI(importlib.abc.MetaPathFinder):
    """Fail imports outside the pure engine boundary."""
    # 作用：检查导入名称。输入：名称与导入上下文。输出：无或异常。
    def find_spec(self, fullname, path=None, target=None):
        """Reject UI package names; otherwise allow normal import resolution."""
        if fullname in ('pygame', 'game') or fullname.startswith(('pygame.', 'game.')) or '.pygame' in fullname:
            raise AssertionError(fullname)
sys.meta_path.insert(0, NoUI())
from modes.tarot_race.training import evaluate_paired
assert evaluate_paired(pairs=1, n=8, max_steps=2)['truncations'] == 2
'''
        result = subprocess.run([sys.executable, '-B', '-c', code], check=False)
        self.assertEqual(result.returncode, 0)


if __name__ == '__main__':
    unittest.main()
