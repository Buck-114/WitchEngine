"""Warm-start and extend the TarotRace two-teacher student with fresh games."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from modes.tarot_race import imitation
from modes.tarot_race.imitation import BehaviorCloningPolicy
from modes.tarot_race.multi_teacher import TEACHERS, collect_demonstrations
from modes.tarot_race.training import evaluate_paired


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _load_demonstrations(path):
    with np.load(path, allow_pickle=False) as archive:
        metadata = json.loads(str(archive['metadata'].item()))
        data = {'metadata': metadata}
        for split in ('train', 'validation'):
            data[split] = imitation.validate_dataset({
                key: archive[f'{split}_{key}']
                for key in ('features', 'masks', 'labels', 'episode_ids')
            })
    if (metadata.get('encoder_version') != imitation.ENCODER_VERSION or
            metadata.get('feature_version') != imitation.FEATURE_VERSION):
        raise ValueError('source demonstrations use an incompatible encoder')
    return data


def _save_demonstrations(data, path):
    payload = {'metadata': np.asarray(json.dumps(data['metadata'], sort_keys=True))}
    for split in ('train', 'validation'):
        for key, value in data[split].items():
            payload[f'{split}_{key}'] = value
    with Path(path).open('xb') as stream:
        np.savez_compressed(stream, **payload)


def _merge_training_data(source, fresh):
    source_meta = source['metadata']
    fresh_meta = fresh['metadata']
    if source_meta.get('max_n') != fresh_meta.get('max_n'):
        raise ValueError('source and fresh demonstrations have different max_n')
    source_ids = (set(map(int, source['train']['episode_ids'])) |
                  set(map(int, source['validation']['episode_ids'])))
    fresh_train_ids = set(map(int, fresh['train']['episode_ids']))
    fresh_valid_ids = set(map(int, fresh['validation']['episode_ids']))
    if source_ids & (fresh_train_ids | fresh_valid_ids):
        raise ValueError('fresh demonstration seeds overlap source demonstrations')
    if fresh_train_ids & fresh_valid_ids:
        raise ValueError('fresh training and validation seeds overlap')

    train = {}
    for key in ('features', 'masks', 'labels', 'episode_ids'):
        train[key] = np.concatenate((source['train'][key],
                                     source['validation'][key],
                                     fresh['train'][key]), axis=0)
    train = imitation.validate_dataset(train)
    validation = imitation.validate_dataset(fresh['validation'])
    metadata = {
        'seed': fresh_meta['seed'],
        'episodes': fresh_meta['episodes'],
        'source_seed_range': sorted(source_ids),
        'train_episode_seeds': sorted(source_ids | fresh_train_ids),
        'validation_episode_seeds': sorted(fresh_valid_ids),
        'teacher_names': list(TEACHERS),
        'max_n': fresh_meta['max_n'],
        'feature_version': imitation.FEATURE_VERSION,
        'encoder_version': imitation.ENCODER_VERSION,
    }
    return {'train': train, 'validation': validation, 'metadata': metadata}


def _score(model, dataset):
    x, masks, labels = (dataset['features'], dataset['masks'], dataset['labels'])
    logits = x @ model['weights'] + model['bias']
    probabilities = imitation.masked_softmax(logits, masks)
    return {
        'samples': int(len(labels)),
        'accuracy': float(np.mean(probabilities.argmax(axis=1) == labels)),
        'cross_entropy': float(imitation.masked_cross_entropy(logits, masks, labels)),
        'uniform_cross_entropy': float(np.mean(np.log(masks.sum(axis=1)))),
    }


def _copy_model(model):
    return {
        'weights': np.asarray(model['weights'], dtype=np.float32).copy(),
        'bias': np.asarray(model['bias'], dtype=np.float32).copy(),
        'metadata': dict(model['metadata']),
    }


def run_continuation(output_dir, *, source_dir,
                     episodes=256, seed=8000, eval_seed=108000,
                     blocks=8, epochs_per_block=5, teacher_pairs=5,
                     comparison_pairs=10, n=12, max_n=22, max_steps=512,
                     batch_size=64, learning_rate=0.03):
    """Continue from a checkpoint, select on fresh episodes, and evaluate."""
    for name, value, lower, upper in (
            ('episodes', episodes, 2, 2000), ('blocks', blocks, 1, 20),
            ('epochs_per_block', epochs_per_block, 1, 20),
            ('teacher_pairs', teacher_pairs, 1, 10000),
            ('comparison_pairs', comparison_pairs, 1, 10000),
            ('batch_size', batch_size, 1, 4096),
            ('n', n, 8, 22), ('max_n', max_n, 8, 22),
            ('max_steps', max_steps, 1, 10000)):
        if type(value) is not int or not lower <= value <= upper:
            raise ValueError(f'{name} must be an integer in {lower}..{upper}')
    if n > max_n:
        raise ValueError('n cannot exceed max_n')
    if type(seed) is not int or type(eval_seed) is not int or seed < 0 or eval_seed < 0:
        raise ValueError('seed and eval_seed must be non-negative integers')
    if not np.isfinite(learning_rate) or learning_rate <= 0:
        raise ValueError('learning_rate must be finite and positive')

    source_root = Path(source_dir).resolve()
    source_model_path = source_root / 'student.npz'
    source_data_path = source_root / 'demonstrations.npz'
    if not source_model_path.is_file() or not source_data_path.is_file():
        raise ValueError('source_dir must contain student.npz and demonstrations.npz')
    source_model_hash = _sha256(source_model_path)
    initial_model = imitation.load_model(source_model_path, max_n=max_n)
    source_data = _load_demonstrations(source_data_path)
    if (initial_model['metadata'].get('teacher_names') != list(TEACHERS) or
            source_data['metadata'].get('teacher_names') != list(TEACHERS)):
        raise ValueError('source checkpoint must come from the same two teachers')
    root = Path(output_dir).resolve()
    if root.exists():
        raise FileExistsError(str(root))
    if source_data['metadata'].get('max_n') != max_n:
        raise ValueError('source demonstrations max_n does not match max_n')

    fresh = collect_demonstrations(episodes=episodes, seed=seed, n=n,
                                   max_n=max_n, max_steps=max_steps)
    data = _merge_training_data(source_data, fresh)
    train_ids = set(data['metadata']['train_episode_seeds'])
    validation_ids = set(data['metadata']['validation_episode_seeds'])
    eval_ids = set(range(eval_seed, eval_seed + max(teacher_pairs, comparison_pairs)))
    if train_ids & validation_ids or eval_ids & (train_ids | validation_ids):
        raise ValueError('evaluation seeds must be independent of all training seeds')

    initial_score = _score(initial_model, data['validation'])
    selected_model = _copy_model(initial_model)
    selected_score = initial_score
    working_model = _copy_model(initial_model)
    history = [{'block': 0, 'epochs_total': 0, 'selected': True,
                **initial_score}]
    for block in range(1, blocks + 1):
        working_model, metrics = imitation.train_behavior_cloning(
            data, epochs=epochs_per_block, batch_size=batch_size,
            learning_rate=learning_rate, seed=seed + block,
            initial_model=working_model)
        score = _score(working_model, data['validation'])
        improved = score['cross_entropy'] < selected_score['cross_entropy'] - 1e-12
        history.append({
            'block': block,
            'epochs_total': block * epochs_per_block,
            'selected': bool(improved),
            'train_samples': metrics['train_samples'],
            **score,
        })
        if improved:
            selected_model = _copy_model(working_model)
            selected_score = score

    selected_epochs = max(entry['epochs_total'] for entry in history if entry['selected'])
    selected_model['metadata']['teacher_names'] = list(TEACHERS)
    selected_model['metadata']['training_episode_seeds'] = sorted(train_ids)
    selected_model['metadata']['validation_episode_seeds'] = sorted(validation_ids)

    root.mkdir(parents=True, exist_ok=False)
    source_copy = root / 'source_student.npz'
    source_copy.write_bytes(source_model_path.read_bytes())
    fresh_path = root / 'new_demonstrations.npz'
    merged_path = root / 'training_data.npz'
    _save_demonstrations(fresh, fresh_path)
    _save_demonstrations(data, merged_path)
    selected_path = root / 'student.npz'
    imitation.save_model(selected_model, selected_path)

    continued_factory = lambda seed=0: BehaviorCloningPolicy(selected_path, seed=seed)
    source_factory = lambda seed=0: BehaviorCloningPolicy(source_model_path, seed=seed)
    evaluations = {
        'continued_vs_teachers': {
            name: evaluate_paired(continued_factory, teacher,
                                  pairs=teacher_pairs, seed=eval_seed, n=n,
                                  max_steps=max_steps)
            for name, teacher in TEACHERS.items()
        },
        'continued_vs_source': evaluate_paired(
            continued_factory, source_factory, pairs=comparison_pairs,
            seed=eval_seed, n=n, max_steps=max_steps),
    }
    if _sha256(source_model_path) != source_model_hash:
        raise RuntimeError('source model changed during continuation')

    report = {
        'format': 'tarot-race-two-teacher-continuation-v1',
        'config': {
            'source_dir': str(source_root),
            'episodes': episodes, 'seed': seed, 'eval_seed': eval_seed,
            'blocks': blocks, 'epochs_per_block': epochs_per_block,
            'teacher_pairs': teacher_pairs,
            'comparison_pairs': comparison_pairs, 'n': n,
            'max_n': max_n, 'max_steps': max_steps,
            'batch_size': batch_size, 'learning_rate': learning_rate,
            'teachers': list(TEACHERS),
        },
        'source_model_sha256': source_model_hash,
        'fresh_collection': fresh['metadata'],
        'training': {
            'initial_validation': initial_score,
            'selected_validation': selected_score,
            'selected_epochs': selected_epochs,
            'total_epochs_run': blocks * epochs_per_block,
            'train_samples': int(len(data['train']['labels'])),
            'validation_samples': int(len(data['validation']['labels'])),
            'selection_metric': 'lowest cross entropy on fresh held-out episodes',
            'history': history,
        },
        'evaluation': evaluations,
        'artifacts': {
            'source_model': source_copy.name,
            'new_demonstrations': fresh_path.name,
            'training_data': merged_path.name,
            'selected_model': selected_path.name,
        },
    }
    report_path = root / 'report.json'
    with report_path.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-dir', required=True)
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--episodes', type=int, default=256)
    parser.add_argument('--seed', type=int, default=8000)
    parser.add_argument('--eval-seed', type=int, default=108000)
    parser.add_argument('--blocks', type=int, default=8)
    parser.add_argument('--epochs-per-block', type=int, default=5)
    parser.add_argument('--teacher-pairs', type=int, default=5)
    parser.add_argument('--comparison-pairs', type=int, default=10)
    parser.add_argument('--n', type=int, default=12)
    parser.add_argument('--max-n', type=int, default=22)
    parser.add_argument('--max-steps', type=int, default=512)
    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--learning-rate', type=float, default=0.03)
    args = parser.parse_args(argv)
    try:
        report = run_continuation(**vars(args))
    except (ValueError, OSError, RuntimeError) as error:
        parser.error(str(error))
    summary = {
        'output_dir': str(Path(args.output_dir).resolve()),
        'initial_validation': report['training']['initial_validation'],
        'selected_validation': report['training']['selected_validation'],
        'selected_epochs': report['training']['selected_epochs'],
        'evaluation': {
            name: {'wins': result['wins'], 'truncations': result['truncations'],
                   'mean_student_return': result['mean_a_return']}
            for name, result in report['evaluation']['continued_vs_teachers'].items()
        },
        'continued_vs_source': {
            'wins': report['evaluation']['continued_vs_source']['wins'],
            'truncations': report['evaluation']['continued_vs_source']['truncations'],
            'mean_continued_return': report['evaluation']['continued_vs_source']['mean_a_return'],
        },
    }
    print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
