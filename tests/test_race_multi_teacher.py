import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np

from modes.tarot_race.agent.teachers import (
    ProgressGreedyRacePolicy,
    RobustTwoPlyRacePolicy,
)
from modes.tarot_race.multi_teacher import (
    TEACHERS,
    collect_demonstrations,
    run_training,
)
from modes.tarot_race.multi_teacher_continuation import run_continuation
from modes.tarot_race.judge.game import TarotRaceGame
from modes.tarot_race.relational import Policy
from modes.tarot_race.training import TarotRaceEnv


class MultiTeacherRaceTests(unittest.TestCase):
    def test_both_teachers_choose_legal_public_actions(self):
        observation = TarotRaceEnv(n=8, seed=31, max_steps=80).observe()
        for policy_type in (ProgressGreedyRacePolicy, RobustTwoPlyRacePolicy):
            action = policy_type(seed=9).choose_action(observation)
            self.assertIn(action, observation['legal_actions'])

    def test_gameplay_tiers_use_only_shared_public_observations(self):
        game = TarotRaceGame(
            n=8, seed=31, human_seats=[False, False], bot_tiers=[4, 5])
        self.assertIsInstance(game.public_agents[0], ProgressGreedyRacePolicy)
        self.assertIsInstance(game.public_agents[1], Policy)
        with patch.object(TarotRaceGame, "card_values",
                          side_effect=AssertionError("hidden board read")):
            game.auto_pick()
            game.auto_pick()
            self.assertEqual(game.phase, "settle")
            game.settle()
            game.auto_pick()
            game.auto_pick()
            observation = game.public_observer.observe(game, 4)
        self.assertEqual(len(observation["history"]), 4)
        self.assertEqual(observation["turns"], 1)
        self.assertEqual(observation["steps_remaining"], 508)
        self.assertNotIn("seed", observation)
        self.assertNotIn("board", observation)
        self.assertTrue(observation["legal_actions"])

    def test_takeover_reuses_public_history_without_judge_reads(self):
        game = TarotRaceGame(
            n=8, seed=39, human_seats=[True, True], bot_tiers=[0, 0])
        game.pick(1)
        game.pick(2)
        game.settle()
        with patch.object(game, "removed_positions",
                          side_effect=AssertionError("judge state read")), \
                patch.object(TarotRaceGame, "card_values",
                             side_effect=AssertionError("hidden board read")):
            self.assertTrue(game.take_over(1, tier=5))
            self.assertEqual(game.players[1].removed,
                             game.public_observer.state.removed)
            self.assertIsInstance(game.public_agents[1], Policy)
            game.auto_pick()
            game.auto_pick()
            game.settle()
        self.assertGreater(len(game.public_observer.history), 2)

    def test_collection_rotates_teachers_and_splits_by_episode(self):
        data = collect_demonstrations(
            episodes=4, seed=51, n=8, max_n=8, max_steps=64)
        train_ids = set(data['train']['episode_ids'])
        validation_ids = set(data['validation']['episode_ids'])
        self.assertTrue(train_ids)
        self.assertTrue(validation_ids)
        self.assertTrue(train_ids.isdisjoint(validation_ids))
        self.assertEqual(data['metadata']['teacher_names'], list(TEACHERS))
        self.assertTrue(all(sum(value) > 0 for value in
                            data['metadata']['teacher_seat_counts'].values()))
        total_samples = data['metadata']['teacher_sample_counts']
        for teacher_name in TEACHERS:
            self.assertGreater(
                total_samples['train'][teacher_name] +
                total_samples['validation'][teacher_name], 0)
        for split in ('train', 'validation'):
            self.assertTrue(data[split]['masks'].any(axis=1).all())
            self.assertTrue(data[split]['masks'][
                np.arange(len(data[split]['labels'])),
                data[split]['labels']].all())

    def test_small_training_saves_student_and_independent_evaluations(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / 'run'
            report = run_training(
                output, episodes=4, epochs=1, pairs=1, seed=70,
                n=8, max_n=8, eval_seed=200, max_steps=80, batch_size=16)
            self.assertTrue((output / 'demonstrations.npz').is_file())
            self.assertTrue((output / 'student.npz').is_file())
            self.assertTrue((output / 'report.json').is_file())
            self.assertEqual(set(report['evaluation']), set(TEACHERS))
            for result in report['evaluation'].values():
                self.assertEqual(result['pairs'], 1)
                self.assertEqual(len(result['games']), 2)

    def test_continuation_warm_starts_selects_and_evaluates(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'source'
            output = root / 'continued'
            run_training(
                source, episodes=4, epochs=1, pairs=1, seed=70,
                n=8, max_n=8, eval_seed=200, max_steps=80, batch_size=16)
            report = run_continuation(
                output, source_dir=source, episodes=4, seed=90, eval_seed=300,
                blocks=1, epochs_per_block=1, teacher_pairs=1,
                comparison_pairs=1, n=8, max_n=8, max_steps=80,
                batch_size=16, learning_rate=0.01)
            self.assertTrue((output / 'source_student.npz').is_file())
            self.assertTrue((output / 'new_demonstrations.npz').is_file())
            self.assertTrue((output / 'training_data.npz').is_file())
            self.assertTrue((output / 'student.npz').is_file())
            self.assertTrue((output / 'report.json').is_file())
            self.assertEqual(report['training']['validation_samples'],
                             report['training']['selected_validation']['samples'])
            self.assertIn(report['training']['selected_epochs'], (0, 1))
            self.assertEqual(
                set(report['evaluation']['continued_vs_teachers']), set(TEACHERS))
            self.assertEqual(report['evaluation']['continued_vs_source']['pairs'], 1)


if __name__ == '__main__':
    unittest.main()
