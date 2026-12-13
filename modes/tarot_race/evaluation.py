"""Evaluate saved benchmark checkpoints without collecting or training."""
import argparse
from functools import partial
import hashlib
import json
from pathlib import Path
import platform

import numpy as np

from . import imitation, relational
from .agent.race_policy import HeuristicRacePolicy
from .benchmark import evaluate_models
from .dual_policy import DualArrayRacePolicy


def run_evaluation(checkpoint_dir, output_dir, *, pairs=100, eval_seed=70000,
                   eval_ns=(8, 12, 22), bootstrap_seed=7, progress=None):
    if type(pairs) is not int or not 1 <= pairs <= 200:
        raise ValueError('pairs must be an integer in 1..200')
    for seed in (eval_seed, bootstrap_seed):
        if type(seed) is not int or not 0 <= seed < 2**31:
            raise ValueError('seeds must be nonnegative 31-bit integers')
    if (not eval_ns or any(type(n) is not int or not 8 <= n <= 22 for n in eval_ns)
            or len(set(eval_ns)) != len(eval_ns)):
        raise ValueError('eval_ns must contain unique integer sizes in 8..22')

    source = Path(checkpoint_dir).resolve()
    paths = {name: source / filename for name, filename in (
        ('report', 'report.json'), ('untrained_relational', 'relational_initial.npz'),
        ('linear', 'linear.npz'), ('relational', 'relational.npz'))}
    hashes = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in paths.items()}
    previous = json.loads(paths['report'].read_text(encoding='utf-8'))
    if previous.get('format') != 'tarot-race-benchmark-v1':
        raise ValueError('checkpoint directory must contain a training benchmark report')
    config = previous['config']
    models = {
        'untrained_relational': relational.load_model(paths['untrained_relational']),
        'linear': imitation.load_model(paths['linear']),
        'relational': relational.load_model(paths['relational']),
    }
    encoder = models['relational']['metadata']['encoder_version']
    if (models['untrained_relational']['metadata']['encoder_version'] != encoder
            or config.get('encoder_version', relational.ENCODER_VERSION) != encoder):
        raise ValueError('checkpoint and source report encoder versions differ')
    if any(model['metadata']['max_n'] < max(eval_ns) for model in models.values()):
        raise ValueError('evaluation board exceeds checkpoint max_n')

    seeds = set(range(eval_seed, eval_seed + pairs))
    used = set(range(config['seed'], config['seed'] + config['episodes']))
    used.update(range(config['eval_seed'], config['eval_seed'] + config['pairs']))
    for metadata in [previous['data']] + [model['metadata'] for model in models.values()]:
        for key in ('train_episode_seeds', 'training_episode_seeds', 'validation_episode_seeds'):
            used.update(metadata.get(key, ()))
    if seeds & used:
        raise ValueError('evaluation seeds overlap source collection or evaluation seeds')

    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=False)
    dual = encoder == relational.DUAL_ARRAY_ENCODER_VERSION
    teacher = DualArrayRacePolicy if dual else HeuristicRacePolicy
    factories = {name: partial(imitation.BehaviorCloningPolicy if name == 'linear'
                               else relational.Policy, model)
                 for name, model in models.items()}
    evaluations, differences = evaluate_models(
        factories, teacher, dual=dual, eval_ns=eval_ns, pairs=pairs,
        eval_seed=eval_seed, bootstrap_seed=bootstrap_seed, progress=progress)
    after = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in paths.items()}
    if after != hashes:
        raise RuntimeError('source artifacts changed during evaluation')
    report = {
        'format': 'tarot-race-checkpoint-evaluation-v1',
        'config': {'pairs': pairs, 'eval_seed': eval_seed, 'eval_ns': list(eval_ns),
                   'bootstrap_seed': bootstrap_seed, 'encoder_version': encoder},
        'runtime': {'python': platform.python_version(), 'numpy': np.__version__},
        'source_artifacts': {name: {'path': str(path), 'sha256': hashes[name]}
                             for name, path in paths.items()},
        'source_config': config,
        'protocol': dict(previous['protocol'], training_performed=False,
                         unseen_board_sizes=sorted(set(eval_ns) - set(config['train_ns'])),
                         source_artifacts_unchanged=True,
                         checkpoint_selection='fixed before evaluation; no new training'),
        'evaluations': evaluations, 'differences': differences,
    }
    with (root / 'report.json').open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint-dir', required=True)
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--pairs', type=int, default=100)
    parser.add_argument('--eval-seed', type=int, default=70000)
    parser.add_argument('--eval-ns', type=int, nargs='+', default=[8, 12, 22])
    parser.add_argument('--bootstrap-seed', type=int, default=7)
    args = vars(parser.parse_args(argv))
    completed = 0

    def progress(n, label, result):
        nonlocal completed
        completed += result['summary']['games']
        print(f'n={n} {label}: {completed} total games completed', flush=True)

    try:
        report = run_evaluation(**args, progress=progress)
    except (ValueError, OSError, RuntimeError) as error:
        parser.error(str(error))
    print(json.dumps({'output_dir': args['output_dir'], 'differences': report['differences']},
                     indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
