"""Bounded, reproducible comparison of snapshot and relational imitation."""
import argparse
from functools import partial
import json
from pathlib import Path
import platform

import numpy as np

from . import imitation, relational
from .agent.race_policy import HeuristicRacePolicy, RandomRacePolicy
from .training import evaluate_paired
from .dual_policy import DualArrayRacePolicy


# 作用：按整组交换座位对局估计胜率区间。输入：评估结果与种子。输出：胜率及配对bootstrap区间。
def summarize_evaluation(result, seed=0):
    """Resample board pairs, never individual correlated seat-swapped games."""
    games = result['games']
    groups = {}
    for game in games:
        groups.setdefault(game['pair'], []).append(float(game['winner_identity'] == 0))
    if not groups or any(len(values) != 2 for values in groups.values()):
        raise ValueError('expected exactly two games per board pair')
    pair_rates = np.asarray([np.mean(groups[key]) for key in sorted(groups)])
    rng = np.random.default_rng(seed)
    draws = rng.choice(pair_rates, size=(2000, len(pair_rates)), replace=True).mean(axis=1)
    return {
        'games': len(games), 'wins': result['wins'][0], 'losses': result['wins'][1],
        'truncations': result['truncations'],
        'win_fraction_all_games': float(pair_rates.mean()),
        'paired_bootstrap_95_interval': list(map(float, np.quantile(draws, [0.025, 0.975]))),
        'pair_win_fractions': pair_rates.tolist(),
    }


# 作用：比较相同起始牌局下两策略的胜率变化。输入：两个配对摘要及种子。输出：变化值与区间。
def summarize_difference(candidate, baseline, seed=0):
    """Keep board-seed alignment while bootstrapping paired differences."""
    a = np.asarray(candidate['pair_win_fractions'])
    b = np.asarray(baseline['pair_win_fractions'])
    if a.shape != b.shape or a.size == 0:
        raise ValueError('comparison requires aligned board pairs')
    delta = a - b
    draws = np.random.default_rng(seed).choice(delta, size=(2000, len(delta))).mean(axis=1)
    return {'win_fraction_difference': float(delta.mean()),
            'paired_bootstrap_95_interval': list(map(float, np.quantile(draws, [0.025, 0.975])))}


# 作用：为旧线性模型复用同一示范。输入：关系数据集。输出：兼容snapshot-v1的数据字典。
def snapshot_dataset(data):
    """Use identical episode split, masks and target labels for both models."""
    output = {'metadata': dict(data['metadata'])}
    output['metadata'].update(feature_version=imitation.FEATURE_VERSION,
                              encoder_version=imitation.ENCODER_VERSION)
    output['metadata'].pop('feature_names', None)
    for split in ('train', 'validation'):
        source = data[split]
        output[split] = {key: source[key] for key in ('masks', 'labels', 'episode_ids')}
        output[split]['features'] = source['snapshot_features']
    return output


# 作用：在创建文件前检查实验规模与种子隔离。输入：配置字典。输出：无，非法时抛出异常。
def validate_config(config):
    if config.get('encoder_version', relational.ENCODER_VERSION) not in (
            relational.ENCODER_VERSION, relational.DUAL_ARRAY_ENCODER_VERSION):
        raise ValueError('unsupported encoder_version')
    for key, lower, upper in (('episodes', 2, 512), ('epochs', 1, 200),
                              ('pairs', 1, 200), ('batch_size', 1, 1024),
                              ('hidden_dim', 1, 64)):
        if type(config[key]) is not int or not lower <= config[key] <= upper:
            raise ValueError(f'{key} must be an integer in {lower}..{upper}')
    for key in ('seed', 'eval_seed', 'model_seed'):
        if type(config[key]) is not int or not 0 <= config[key] < 2**31:
            raise ValueError(f'{key} must be a nonnegative 31-bit integer')
    for key in ('train_ns', 'eval_ns'):
        values = config[key]
        if not values or len(set(values)) != len(values):
            raise ValueError(f'{key} must contain unique board sizes')
        if any(type(n) is not int or not 8 <= n <= 22 for n in values):
            raise ValueError(f'{key} sizes must be integers in 8..22')
    for key in ('learning_rate', 'linear_learning_rate'):
        if not np.isfinite(config[key]) or config[key] <= 0:
            raise ValueError(f'{key} must be finite and positive')
    collected = set(range(config['seed'], config['seed'] + config['episodes']))
    evaluated = set(range(config['eval_seed'], config['eval_seed'] + config['pairs']))
    if collected & evaluated:
        raise ValueError('evaluation seeds overlap collection seeds (including validation)')


# 作用：执行有界采集训练和独立对战。输入：新目录与显式预算。输出：报告字典并保存数据模型。
def run_benchmark(output_dir, *, episodes=64, epochs=20, pairs=20,
                  train_ns=(8, 12), eval_ns=(8, 12, 22), seed=1000,
                  eval_seed=50000, model_seed=7, hidden_dim=16,
                  batch_size=128, learning_rate=0.01, linear_learning_rate=0.08,
                  encoder_version=relational.ENCODER_VERSION):
    """Train once, then evaluate fixed checkpoints without test-set tuning."""
    config = dict(episodes=episodes, epochs=epochs, pairs=pairs,
                  train_ns=list(train_ns), eval_ns=list(eval_ns), seed=seed,
                  eval_seed=eval_seed, model_seed=model_seed, hidden_dim=hidden_dim,
                  batch_size=batch_size, learning_rate=learning_rate,
                  linear_learning_rate=linear_learning_rate, encoder_version=encoder_version)
    validate_config(config)
    dual = encoder_version == relational.DUAL_ARRAY_ENCODER_VERSION
    teacher = DualArrayRacePolicy if dual else HeuristicRacePolicy
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=False)
    data = relational.collect_relational_demonstrations(
        episodes=episodes, seed=seed, n_values=train_ns, max_n=22, include_snapshot=True,
        encoder_version=encoder_version)
    payload = {'metadata': np.asarray(json.dumps(data['metadata'], sort_keys=True))}
    for split in ('train', 'validation'):
        for key, value in data[split].items():
            payload[f'{split}_{key}'] = value
    with (root / 'demonstrations.npz').open('xb') as stream:
        np.savez_compressed(stream, **payload)
    initial = relational.initialize_model(seed=model_seed, max_n=22, hidden_dim=hidden_dim,
                                         encoder_version=encoder_version)
    relational.save_model(initial, root / 'relational_initial.npz')
    before = {split: relational.evaluate_imitation(initial, data[split])
              for split in ('train', 'validation')}
    trained, relation_metrics = relational.train(
        initial, data, epochs=epochs, batch_size=batch_size,
        learning_rate=learning_rate, seed=model_seed)
    relational.save_model(trained, root / 'relational.npz')
    linear, linear_metrics = imitation.train_behavior_cloning(
        snapshot_dataset(data), epochs=epochs, batch_size=batch_size,
        learning_rate=linear_learning_rate, seed=model_seed)
    imitation.save_model(linear, root / 'linear.npz')
    # 从磁盘重载，确保对战验证实际保存的产物而不是内存副本。
    factories = {
        'untrained_relational': partial(relational.Policy, root / 'relational_initial.npz'),
        'linear': partial(imitation.BehaviorCloningPolicy, root / 'linear.npz'),
        'relational': partial(relational.Policy, root / 'relational.npz'),
    }
    report = {
        'format': 'tarot-race-benchmark-v1', 'config': config,
        'runtime': {'python': platform.python_version(), 'numpy': np.__version__},
        'parameter_counts': {
            'linear': sum(value.size for value in linear.values() if isinstance(value, np.ndarray)),
            'relational': sum(value.size for value in trained.values() if isinstance(value, np.ndarray)),
        },
        'data': data['metadata'],
        'imitation': {'untrained_relational': before, 'linear': linear_metrics,
                      'relational': relation_metrics},
        'protocol': {
            'teacher': teacher.__name__, 'encoder_version': encoder_version,
            'state_version': 'dual-array-v1' if dual else 'historical-memory-v1',
            'representation_caveat': 'snapshot baseline has historical memory; dual-array models have inferred public state',
            'max_n': 22, 'max_steps': 512, 'same_demonstrations_and_labels': True,
            'same_epochs_and_batch_size': True, 'evaluation_used_for_training': False,
            'unseen_board_sizes': sorted(set(eval_ns) - set(train_ns)),
            'uncertainty': '2000 bootstrap resamples of board pairs; exploratory, no multiple-comparison correction',
            'accuracy_caveat': 'teacher randomly breaks ties; exact label accuracy is not strategic equivalence',
            'truncation_caveat': 'truncated games remain in win-fraction denominator and are not wins',
        },
        'evaluations': {}, 'differences': {},
    }
    report['evaluations'], report['differences'] = evaluate_models(
        factories, teacher, dual=dual, eval_ns=eval_ns, pairs=pairs,
        eval_seed=eval_seed, bootstrap_seed=model_seed)
    with (root / 'report.json').open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    return report


def evaluate_models(factories, teacher, *, dual, eval_ns, pairs, eval_seed,
                    bootstrap_seed=7, progress=None):
    """Evaluate frozen factories using the same paired protocol in both entrypoints."""
    evaluations, differences = {}, {}

    def evaluate(label, first, second, n):
        result = evaluate_paired(first, second, pairs=pairs, seed=eval_seed, n=n)
        result['summary'] = summarize_evaluation(result, seed=bootstrap_seed)
        if progress is not None:
            progress(n, label, result)
        return result

    for n in eval_ns:
        results = evaluations[str(n)] = {}
        differences[str(n)] = {}
        opponents = [('random', RandomRacePolicy), ('heuristic', teacher)]
        if dual:
            opponents.append(('legacy_heuristic', HeuristicRacePolicy))
        for opponent_name, opponent in opponents:
            results[opponent_name] = {
                name: evaluate(f'{opponent_name}/{name}', factory, opponent, n)
                for name, factory in factories.items()
            }
            candidate = results[opponent_name]['relational']['summary']
            differences[str(n)][opponent_name] = {
                name: summarize_difference(candidate, results[opponent_name][name]['summary'],
                                           seed=bootstrap_seed)
                for name in ('untrained_relational', 'linear')
            }
        results['heuristic_vs_random_reference'] = evaluate(
            'heuristic_vs_random_reference', teacher, RandomRacePolicy, n)
        if dual:
            results['heuristic_vs_legacy_reference'] = evaluate(
                'heuristic_vs_legacy_reference', teacher, HeuristicRacePolicy, n)
    return evaluations, differences


# 作用：运行命令行有界对照实验。输入：可选参数列表。输出：摘要到stdout、完整结果到新目录。
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--encoder-version', default=relational.ENCODER_VERSION,
                        choices=(relational.ENCODER_VERSION, relational.DUAL_ARRAY_ENCODER_VERSION))
    parser.add_argument('--episodes', type=int, default=64)
    parser.add_argument('--epochs', type=int, default=20)
    parser.add_argument('--pairs', type=int, default=20)
    parser.add_argument('--seed', type=int, default=1000)
    parser.add_argument('--eval-seed', type=int, default=50000)
    parser.add_argument('--model-seed', type=int, default=7)
    parser.add_argument('--train-ns', type=int, nargs='+', default=[8, 12])
    parser.add_argument('--eval-ns', type=int, nargs='+', default=[8, 12, 22])
    parser.add_argument('--learning-rate', type=float, default=0.01)
    parser.add_argument('--linear-learning-rate', type=float, default=0.08)
    args = vars(parser.parse_args(argv))
    try:
        report = run_benchmark(**args)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps({'output_dir': args['output_dir'], 'imitation': report['imitation'],
                      'differences': report['differences']}, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
