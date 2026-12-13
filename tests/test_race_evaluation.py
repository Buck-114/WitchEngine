"""Frozen-checkpoint evaluation contracts and artifact isolation."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from modes.tarot_race import relational
from modes.tarot_race.benchmark import run_benchmark
from modes.tarot_race.evaluation import run_evaluation


class CheckpointEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'source'
        run_benchmark(self.source, episodes=2, epochs=1, pairs=1,
                      train_ns=(8,), eval_ns=(8,), seed=100, eval_seed=200,
                      encoder_version=relational.DUAL_ARRAY_ENCODER_VERSION)

    def test_evaluation_does_not_train_or_modify_artifacts(self):
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in self.source.iterdir()}
        output = self.root / 'evaluation'
        progress = []
        with patch('modes.tarot_race.relational.train', side_effect=AssertionError('training')):
            with patch('modes.tarot_race.relational.collect_relational_demonstrations',
                       side_effect=AssertionError('collection')):
                report = run_evaluation(self.source, output, pairs=2, eval_seed=300,
                                        eval_ns=(8,), progress=lambda *args: progress.append(args))
        self.assertEqual(len(progress), 11)
        self.assertEqual(sum(row[2]['summary']['games'] for row in progress), 44)
        self.assertFalse(report['protocol']['training_performed'])
        self.assertEqual(report['protocol']['unseen_board_sizes'], [])
        self.assertEqual(report['config']['encoder_version'], 'dual-array-v1')
        self.assertEqual({p.name for p in output.iterdir()}, {'report.json'})
        self.assertEqual(json.loads((output / 'report.json').read_text(encoding='utf-8')), report)
        for path in self.source.iterdir():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before[path.name])
        for source in report['source_artifacts'].values():
            self.assertEqual(source['sha256'], before[Path(source['path']).name])
        again = run_evaluation(self.source, self.root / 'again', pairs=2,
                               eval_seed=300, eval_ns=(8,))
        self.assertEqual(report, again)

    def test_overlap_and_invalid_budget_rejected_before_output_creation(self):
        cases = [dict(eval_seed=100), dict(eval_seed=200), dict(eval_seed=199, pairs=2),
                 dict(pairs=0), dict(pairs=201), dict(pairs=True),
                 dict(eval_ns=(8, 8)), dict(eval_ns=(23,)), dict(eval_seed=-1)]
        for number, case in enumerate(cases):
            output = self.root / f'rejected{number}'
            with self.subTest(case=case), self.assertRaises(ValueError):
                run_evaluation(self.source, output, **case)
            self.assertFalse(output.exists())

    def test_existing_output_rejected_before_games_start(self):
        output = self.root / 'existing'
        output.mkdir()
        with patch('modes.tarot_race.evaluation.evaluate_models') as evaluate:
            with self.assertRaises(FileExistsError):
                run_evaluation(self.source, output, eval_ns=(8,))
            evaluate.assert_not_called()

    def test_legacy_report_without_encoder_config_still_loads(self):
        source = self.root / 'legacy'
        run_benchmark(source, episodes=2, epochs=1, pairs=1,
                      train_ns=(8,), eval_ns=(8,), seed=100, eval_seed=200)
        path = source / 'report.json'
        original = json.loads(path.read_text(encoding='utf-8'))
        original['config'].pop('encoder_version')
        path.write_text(json.dumps(original), encoding='utf-8')
        report = run_evaluation(source, self.root / 'legacy_eval', pairs=1, eval_ns=(8,))
        self.assertEqual(report['config']['encoder_version'], relational.ENCODER_VERSION)
        self.assertEqual(report['protocol']['teacher'], 'HeuristicRacePolicy')
        self.assertNotIn('legacy_heuristic', report['evaluations']['8'])
        self.assertNotIn('heuristic_vs_legacy_reference', report['evaluations']['8'])

    def test_changed_source_detected(self):
        def change_source(*_):
            with (self.source / 'report.json').open('a', encoding='utf-8') as stream:
                stream.write(' ')
        output = self.root / 'changed'
        with self.assertRaisesRegex(RuntimeError, 'changed'):
            run_evaluation(self.source, output, pairs=1, eval_ns=(8,), progress=change_source)
        self.assertFalse((output / 'report.json').exists())


if __name__ == '__main__':
    unittest.main()
