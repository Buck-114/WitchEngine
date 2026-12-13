"""Standalone, bounded continuation training for the dual-array relational model."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import platform
import shutil

import numpy as np

from . import benchmark, relational
from .agent.race_policy import HeuristicRacePolicy, RandomRacePolicy
from .dual_policy import DualArrayRacePolicy
from .training import evaluate_paired


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _seed_list(meta, key):
    values = meta.get(key, [])
    if not isinstance(values, list) or any(type(v) is not int or v < 0 for v in values):
        raise ValueError(f'source {key} must be a list of nonnegative integers')
    return set(values)


def _validate_config(config, source_model):
    if source_model['metadata'].get('encoder_version') != relational.DUAL_ARRAY_ENCODER_VERSION:
        raise ValueError('source model must use dual-array-v1')
    if source_model['metadata'].get('max_n') != 22:
        raise ValueError('source model max_n must be 22')
    train_source = _seed_list(source_model['metadata'], 'training_episode_seeds')
    valid_source = _seed_list(source_model['metadata'], 'validation_episode_seeds')
    if train_source & valid_source:
        raise ValueError('source training/validation episode seeds overlap')
    for key, low, high in (('episodes', 2, 2000), ('blocks', 1, 10),
                           ('epochs_per_block', 1, 10), ('pairs', 1, 200),
                           ('batch_size', 1, 1024)):
        if type(config[key]) is not int or not low <= config[key] <= high:
            raise ValueError(f'{key} must be an integer in {low}..{high}')
    for key in ('seed', 'eval_seed'):
        if type(config[key]) is not int or not 0 <= config[key] < 2**31:
            raise ValueError(f'{key} must be a nonnegative 31-bit integer')
    for key in ('train_ns', 'eval_ns'):
        values = config[key]
        if not values or len(set(values)) != len(values) or any(
                type(n) is not int or not 8 <= n <= 22 for n in values):
            raise ValueError(f'{key} must contain unique board sizes in 8..22')
    if not np.isfinite(config['learning_rate']) or config['learning_rate'] <= 0:
        raise ValueError('learning_rate must be finite and positive')
    new_seeds = set(range(config['seed'], config['seed'] + config['episodes']))
    eval_seeds = set(range(config['eval_seed'], config['eval_seed'] + config['pairs']))
    if new_seeds & eval_seeds:
        raise ValueError('evaluation seeds overlap collection seeds')
    if new_seeds & (set(range(60000, 60020)) | set(range(70000, 70100))):
        raise ValueError('new collection seeds overlap reserved prior evaluation seeds')
    if new_seeds & (train_source | valid_source):
        raise ValueError('new collection seeds overlap source training/validation seeds')
    forbidden_eval = train_source | valid_source | new_seeds
    forbidden_eval |= set(range(3000, 3512)) | set(range(2000, 2064))
    forbidden_eval |= set(range(60000, 60020)) | set(range(70000, 70100))
    if eval_seeds & forbidden_eval:
        raise ValueError('evaluation seeds overlap reserved, source, or collection seeds')
    return train_source, valid_source


def _save_demonstrations(data, path):
    payload = {'metadata': np.asarray(json.dumps(data['metadata'], sort_keys=True))}
    for split in ('train', 'validation'):
        for key, value in data[split].items():
            payload[f'{split}_{key}'] = value
    with Path(path).open('xb') as stream:
        np.savez_compressed(stream, **payload)


def run_continuation(output_dir, *, source_model='artifacts/race_dual_array_v1/relational.npz',
                     episodes=512, blocks=10, epochs_per_block=10, pairs=100,
                     seed=3000, eval_seed=80000, train_ns=(8, 12),
                     eval_ns=(8, 12, 22), batch_size=128, learning_rate=.01,
                     progress=True):
    """Warm-start dual-array continuation, select by held-out CE, then evaluate."""
    source_path, root = Path(source_model), Path(output_dir)
    if not source_path.is_file():
        raise FileNotFoundError(source_path)
    source_hash = _sha256(source_path)
    source = relational.load_model(source_path, max_n=22)
    config = {'source_model': str(source_path), 'output_dir': str(root),
              'episodes': episodes, 'blocks': blocks, 'epochs_per_block': epochs_per_block,
              'max_additional_epochs': blocks * epochs_per_block, 'pairs': pairs,
              'seed': seed, 'eval_seed': eval_seed, 'train_ns': list(train_ns),
              'eval_ns': list(eval_ns), 'max_n': 22, 'max_steps': 512,
              'include_snapshot': False, 'encoder_version': relational.DUAL_ARRAY_ENCODER_VERSION,
              'batch_size': batch_size, 'learning_rate': learning_rate,
              'block_shuffle_seeds': [17 + i for i in range(blocks)] if type(blocks) is int and blocks > 0 else []}
    source_train, source_valid = _validate_config(config, source)
    if root.exists():
        raise FileExistsError(root)

    root.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(source_path, root / 'initial.npz')
    data = relational.collect_relational_demonstrations(
        episodes=episodes, seed=seed, n_values=train_ns, max_n=22,
        include_snapshot=False, encoder_version=relational.DUAL_ARRAY_ENCODER_VERSION)
    if progress:
        print(json.dumps({'stage': 'collection_complete',
                          'episodes': data['metadata']['episodes'],
                          'games': data['metadata']['games'],
                          'train_samples': len(data['train']['labels']),
                          'validation_samples': len(data['validation']['labels'])}),
              flush=True)
    new_train = set(map(int, data['metadata']['train_episode_seeds']))
    new_valid = set(map(int, data['metadata']['validation_episode_seeds']))
    if new_train & new_valid or new_train & source_valid or new_valid & source_train:
        raise ValueError('source/new train/validation episode seeds overlap')
    cumulative_train = sorted(source_train | new_train)
    cumulative_valid = sorted(source_valid | new_valid)
    if set(cumulative_train) & set(cumulative_valid):
        raise ValueError('cumulative training/validation episode seeds overlap')
    _save_demonstrations(data, root / 'demonstrations.npz')

    candidate = deepcopy(source)
    epoch0_metrics = {split: relational.evaluate_imitation(candidate, data[split])
                      for split in ('train', 'validation')}
    epoch0_metric = epoch0_metrics['validation']['cross_entropy']
    selected, selected_ce, selected_label = deepcopy(candidate), epoch0_metric, 'epoch0'
    history = [{'checkpoint': 'epoch0', 'block': 0, 'additional_epochs': 0,
                'validation_cross_entropy': epoch0_metric}]
    final_report = None
    for block in range(blocks):
        candidate, final_report = relational.train(
            candidate, data, epochs=epochs_per_block, batch_size=batch_size,
            learning_rate=learning_rate, seed=17 + block)
        candidate['metadata']['training_episode_seeds'] = list(cumulative_train)
        candidate['metadata']['validation_episode_seeds'] = list(cumulative_valid)
        ce = relational.evaluate_imitation(candidate, data['validation'])['cross_entropy']
        entry = {'checkpoint': f'block{block + 1}', 'block': block + 1,
                 'additional_epochs': (block + 1) * epochs_per_block,
                 'validation_cross_entropy': ce}
        history.append(entry)
        if ce < selected_ce:
            selected, selected_ce = deepcopy(candidate), ce
            selected_label = entry['checkpoint']
        if progress:
            print(json.dumps({'stage': 'training_block', **entry,
                              'selected_checkpoint': selected_label,
                              'selected_validation_cross_entropy': selected_ce}),
                  flush=True)
    candidate['metadata']['training_episode_seeds'] = list(cumulative_train)
    candidate['metadata']['validation_episode_seeds'] = list(cumulative_valid)
    selected['metadata']['training_episode_seeds'] = list(cumulative_train)
    selected['metadata']['validation_episode_seeds'] = list(cumulative_valid)
    relational.save_model(selected, root / 'relational.npz')
    relational.save_model(candidate, root / 'relational_final.npz')

    selected_metrics = {split: relational.evaluate_imitation(selected, data[split])
                        for split in ('train', 'validation')}
    protocol = {
        'selection_metric': 'validation masked single-label cross_entropy',
        'selection_validation_caveat': 'validation metrics are used for checkpoint selection and are not an unbiased heldout performance estimate',
        'selection_includes_source_epoch0': True, 'strictly_better_only': True,
        'ties_keep_earlier_checkpoint': True, 'selected_checkpoint': selected_label,
        'evaluation_used_for_selection_or_training': False,
        'bootstrap_seed': 7, 'bootstrap_resamples': 2000,
        'uncertainty': 'paired bootstrap over board pairs; exploratory, no multiple-comparison correction',
        'unseen_board_sizes': sorted(set(eval_ns) - set(train_ns)),
        'paired_protocol': 'evaluate_paired; same board seeds with both seat assignments',
        'conditions_per_board_size': [
            'original_vs_random', 'original_vs_dual_array_teacher',
            'original_vs_heuristic', 'candidate_vs_random',
            'candidate_vs_dual_array_teacher', 'candidate_vs_heuristic',
            'candidate_vs_original'],
        'total_games': 7 * len(eval_ns) * pairs * 2,
        'opponent_names': {'original': 'baseline_source_model',
                           'candidate': 'selected_continuation_model'},
        'teacher_tie_limitation': 'cross entropy uses the collector teacher single action label; teacher tie choices are stochastic and CE is not win strength',
        'selection_metrics': {'source_epoch0': epoch0_metrics, 'selected_checkpoint': selected_metrics},
    }
    training = {'format': 'tarot-race-continuation-training-v1', 'config': config,
                'runtime': {'python': platform.python_version(), 'numpy': np.__version__},
                'source_sha256_pre': source_hash, 'selection_history': history,
                'selected_checkpoint': selected_label,
                'selected_validation_cross_entropy': selected_ce,
                'final_block_train_report': final_report, 'dataset': data['metadata'],
                'cumulative_training_episode_seeds': cumulative_train,
                'cumulative_validation_episode_seeds': cumulative_valid,
                'protocol': protocol}
    with (root / 'training.json').open('x', encoding='utf-8') as stream:
        json.dump(training, stream, indent=2, allow_nan=False)

    original_saved = relational.load_model(root / 'initial.npz')
    selected_saved = relational.load_model(root / 'relational.npz')
    original_factory = lambda seed=0: relational.Policy(original_saved, seed=seed)
    candidate_factory = lambda seed=0: relational.Policy(selected_saved, seed=seed)
    opponents = {'random': RandomRacePolicy,
                 'dual_array_teacher': DualArrayRacePolicy,
                 'heuristic': HeuristicRacePolicy}
    evaluations, differences = {}, {}
    for n in eval_ns:
        evaluations[str(n)], differences[str(n)] = {}, {}
        pairs_for_n = []
        for label, first, second in (
                [('original_vs_' + name, original_factory, opponent)
                 for name, opponent in opponents.items()] +
                [('candidate_vs_' + name, candidate_factory, opponent)
                 for name, opponent in opponents.items()] +
                [('candidate_vs_original', candidate_factory, original_factory)]):
            result = evaluate_paired(first, second, pairs=pairs, seed=eval_seed, n=n)
            summary = benchmark.summarize_evaluation(result, seed=7)
            result['summary'] = summary
            evaluations[str(n)][label] = result
            pairs_for_n.append((label, summary))
            if progress:
                print(json.dumps({'stage': 'evaluation_condition', 'n': n,
                                  'condition': label, 'games': len(result['games'])}),
                      flush=True)
        indexed = dict(pairs_for_n)
        for name in opponents:
            differences[str(n)][f'candidate_vs_original/{name}'] = benchmark.summarize_difference(
                indexed[f'candidate_vs_{name}'], indexed[f'original_vs_{name}'], seed=7)
    source_hash_post = _sha256(source_path)
    if source_hash_post != source_hash:
        raise RuntimeError('source model checksum changed during continuation')
    report = {'format': 'tarot-race-continuation-v1', 'config': config,
              'runtime': training['runtime'], 'source_sha256_pre': source_hash,
              'source_sha256_post': source_hash_post,
              'dataset': data['metadata'], 'selection_history': history,
              'selected_checkpoint': selected_label,
              'selected_validation_cross_entropy': selected_ce,
              'protocol': protocol, 'evaluations': evaluations,
              'differences': differences}
    with (root / 'report.json').open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-model', default='artifacts/race_dual_array_v1/relational.npz')
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--episodes', type=int, default=512)
    parser.add_argument('--blocks', type=int, default=10)
    parser.add_argument('--epochs-per-block', type=int, default=10)
    parser.add_argument('--pairs', type=int, default=100)
    parser.add_argument('--seed', type=int, default=3000)
    parser.add_argument('--eval-seed', type=int, default=80000)
    parser.add_argument('--train-ns', type=int, nargs='+', default=[8, 12])
    parser.add_argument('--eval-ns', type=int, nargs='+', default=[8, 12, 22])
    parser.add_argument('--batch-size', type=int, default=128)
    parser.add_argument('--learning-rate', type=float, default=.01)
    args = vars(parser.parse_args(argv))
    try:
        report = run_continuation(**args)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps({'output_dir': args['output_dir'],
                      'selected_checkpoint': report['selected_checkpoint'],
                      'selected_validation_cross_entropy': report['selected_validation_cross_entropy']},
                     indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
