"""Export paired comparisons of TwoPlyGreedyRacePolicy with saved baselines."""
import argparse
import csv
from datetime import datetime, timezone
from functools import partial
import hashlib
import json
from pathlib import Path
import platform
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from modes.tarot_race import imitation, relational
from modes.tarot_race.agent.race_policy import HeuristicRacePolicy, RandomRacePolicy
from modes.tarot_race.agent.two_ply_greedy import TwoPlyGreedyRacePolicy
from modes.tarot_race.benchmark import summarize_evaluation
from modes.tarot_race.dual_policy import DualArrayRacePolicy
from modes.tarot_race.training import evaluate_paired


MODELS = {
    'snapshot_linear_v1': ('artifacts/race_dual_array_v1/linear.npz', 'linear'),
    'relational_dual_v1': ('artifacts/race_dual_array_v1/relational.npz', 'relational'),
    'relational_continuation_v2': (
        'artifacts/race_dual_continuation_v2/relational_final.npz', 'relational'),
}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summarize(result, bootstrap_seed):
    paired = summarize_evaluation(result, seed=bootstrap_seed)
    decisive = len(result['games']) - result['truncations']
    return {
        'board_pairs': result['pairs'],
        'games': len(result['games']),
        'two_ply_wins': result['wins'][0],
        'opponent_wins': result['wins'][1],
        'truncations': result['truncations'],
        'two_ply_win_rate_all_games': paired['win_fraction_all_games'],
        'two_ply_win_rate_decisive_games': (
            result['wins'][0] / decisive if decisive else None),
        'mean_two_ply_return': result['mean_a_return'],
        'paired_bootstrap_95_interval': paired['paired_bootstrap_95_interval'],
        'pair_win_fractions': paired['pair_win_fractions'],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', default='artifacts/race_two_ply_comparison_20261202')
    parser.add_argument('--pairs', type=int, default=20)
    parser.add_argument('--seed', type=int, default=120000)
    parser.add_argument('--eval-ns', type=int, nargs='+', default=[8, 12, 22])
    parser.add_argument('--max-steps', type=int, default=512)
    parser.add_argument('--bootstrap-seed', type=int, default=24301)
    args = parser.parse_args(argv)

    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = ROOT / output_dir
    output_dir = output_dir.resolve()
    if output_dir == ROOT or ROOT not in output_dir.parents:
        parser.error('output-dir must be a child of the project root')

    model_metadata = {}
    opponents = {
        'random': RandomRacePolicy,
        'memory_heuristic': HeuristicRacePolicy,
        'dual_array_teacher': DualArrayRacePolicy,
    }
    for name, (relative_path, kind) in MODELS.items():
        path = ROOT / relative_path
        model = (imitation.load_model(path) if kind == 'linear'
                 else relational.load_model(path))
        if model['metadata']['max_n'] < max(args.eval_ns):
            parser.error(f'{relative_path} does not support the requested board size')
        factory = (partial(imitation.BehaviorCloningPolicy, model) if kind == 'linear'
                   else partial(relational.Policy, model))
        opponents[name] = factory
        model_metadata[name] = {
            'path': relative_path.replace('\\', '/'),
            'sha256': sha256(path),
            'encoder_version': model['metadata'].get('encoder_version'),
            'max_n': model['metadata'].get('max_n'),
        }

    output_dir.mkdir(parents=True, exist_ok=False)
    comparisons = {}
    summary_rows = []
    game_rows = []
    total = len(args.eval_ns) * len(opponents)
    completed = 0
    for n in args.eval_ns:
        comparisons[str(n)] = {}
        for opponent_index, (opponent_name, opponent_factory) in enumerate(opponents.items()):
            result = evaluate_paired(
                TwoPlyGreedyRacePolicy, opponent_factory,
                pairs=args.pairs, seed=args.seed, n=n, max_steps=args.max_steps)
            summary = summarize(
                result, args.bootstrap_seed + n * 100 + opponent_index)
            comparisons[str(n)][opponent_name] = {
                'summary': summary,
                'games': result['games'],
            }
            interval = summary['paired_bootstrap_95_interval']
            summary_rows.append({
                'opponent': opponent_name,
                'n': n,
                'board_pairs': args.pairs,
                'games': len(result['games']),
                'two_ply_wins': result['wins'][0],
                'opponent_wins': result['wins'][1],
                'truncations': result['truncations'],
                'two_ply_win_rate_all_games': summary['two_ply_win_rate_all_games'],
                'two_ply_win_rate_decisive_games': summary['two_ply_win_rate_decisive_games'],
                'mean_two_ply_return': result['mean_a_return'],
                'paired_95_ci_low': interval[0],
                'paired_95_ci_high': interval[1],
            })
            for game in result['games']:
                a_seat = game['a_seat']
                a_score = game['scores'][a_seat]
                opponent_score = game['scores'][1 - a_seat]
                game_rows.append({
                    'opponent': opponent_name,
                    'n': n,
                    'pair': game['pair'],
                    'board_seed': game['board_seed'],
                    'two_ply_seat': a_seat,
                    'winner_seat': game['winner'],
                    'winner_identity': game['winner_identity'],
                    'two_ply_score': a_score,
                    'opponent_score': opponent_score,
                    'steps': game['steps'],
                    'terminated': game['terminated'],
                    'truncated': game['truncated'],
                    'two_ply_return': game['a_return'],
                })
            completed += 1
            print(f'n={n} vs {opponent_name}: {completed}/{total} comparisons', flush=True)

    code_paths = {
        'two_ply_policy': ROOT / 'modes/tarot_race/agent/two_ply_greedy.py',
        'evaluation_api': ROOT / 'modes/tarot_race/training.py',
    }
    report = {
        'format': 'tarot-race-two-ply-comparison-v1',
        'generated_at_utc': datetime.now(timezone.utc).isoformat(),
        'config': {
            'agent_under_test': 'TwoPlyGreedyRacePolicy',
            'opponents': list(opponents),
            'pairs_per_board_size_and_opponent': args.pairs,
            'eval_ns': args.eval_ns,
            'seed': args.seed,
            'max_steps': args.max_steps,
            'seat_swapped': True,
            'bootstrap_seed': args.bootstrap_seed,
        },
        'runtime': {'python': platform.python_version(), 'numpy': np.__version__},
        'source_files': {name: {'path': str(path.relative_to(ROOT)).replace('\\', '/'),
                                'sha256': sha256(path)}
                         for name, path in code_paths.items()},
        'opponent_models': model_metadata,
        'comparisons': comparisons,
    }
    with (output_dir / 'report.json').open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    with (output_dir / 'summary.csv').open('x', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summary_rows[0]))
        writer.writeheader()
        writer.writerows(summary_rows)
    with (output_dir / 'games.csv').open('x', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(game_rows[0]))
        writer.writeheader()
        writer.writerows(game_rows)
    print(json.dumps({'output_dir': str(output_dir),
                      'comparisons': len(summary_rows),
                      'games': len(game_rows)}, indent=2))


if __name__ == '__main__':
    main()
