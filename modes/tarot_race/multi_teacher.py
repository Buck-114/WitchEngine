"""Train a public-snapshot student from two distinct race-policy teachers."""
import argparse
import json
from pathlib import Path

import numpy as np

from modes.tarot_race.agent.teachers import (
    ProgressGreedyRacePolicy,
    RobustTwoPlyRacePolicy,
)
from modes.tarot_race.imitation import (
    BehaviorCloningPolicy,
    encode_imitation_observation,
    save_model,
    train_behavior_cloning,
    validate_dataset,
)
from modes.tarot_race.learning import DEFAULT_MAX_N
from modes.tarot_race.training import TarotRaceEnv, evaluate_paired

TEACHERS = {
    'progress_greedy': ProgressGreedyRacePolicy,
    'robust_two_ply': RobustTwoPlyRacePolicy,
}


def collect_demonstrations(episodes=64, seed=7000, n=12,
                           max_n=DEFAULT_MAX_N, validation_fraction=0.2,
                           max_steps=512):
    """Collect seat-balanced self-play labels from both teachers.

    Each episode has one teacher per seat. Seat assignment alternates by episode,
    and entire board seeds are held out together for validation.
    """
    if (type(episodes) is not int or episodes < 2 or type(seed) is not int or
            seed < 0 or type(n) is not int or type(max_n) is not int or
            not 8 <= n <= max_n or type(max_steps) is not int or max_steps < 1):
        raise ValueError('invalid episode, seed, board-size, or step budget')
    if not 0.0 < validation_fraction < 1.0:
        raise ValueError('validation_fraction must be between 0 and 1')

    episode_seeds = np.arange(seed, seed + episodes, dtype=np.int64)
    shuffled = episode_seeds.copy()
    np.random.default_rng(seed).shuffle(shuffled)
    validation_count = min(episodes - 1,
                           max(1, round(episodes * validation_fraction)))
    validation_seeds = set(map(int, shuffled[:validation_count]))
    fields = ('features', 'masks', 'labels', 'episode_ids')
    buckets = {split: {field: [] for field in fields}
               for split in ('train', 'validation')}
    sample_counts = {split: {name: 0 for name in TEACHERS}
                     for split in buckets}
    seat_counts = {name: [0, 0] for name in TEACHERS}

    for episode_index, episode_seed in enumerate(episode_seeds):
        episode_seed = int(episode_seed)
        split = 'validation' if episode_seed in validation_seeds else 'train'
        names = list(TEACHERS)
        if episode_index % 2:
            names.reverse()
        policies = [TEACHERS[name](seed=episode_seed * 2 + seat)
                    for seat, name in enumerate(names)]
        seat_counts[names[0]][0] += 1
        seat_counts[names[1]][1] += 1
        env = TarotRaceEnv(n=n, seed=episode_seed, max_steps=max_steps)
        observation = env.observe()
        while not (env.terminated or env.truncated):
            seat = observation['turn']
            features, mask = encode_imitation_observation(observation, max_n)
            action = policies[seat].choose_action(observation)
            if not 1 <= action <= len(mask) or not mask[action - 1]:
                raise RuntimeError(f'{names[seat]} selected an illegal action')
            bucket = buckets[split]
            bucket['features'].append(features)
            bucket['masks'].append(mask)
            bucket['labels'].append(action - 1)
            bucket['episode_ids'].append(episode_seed)
            sample_counts[split][names[seat]] += 1
            observation, _, _, _, _ = env.step(action)

    result = {
        split: validate_dataset({field: np.asarray(values)
                                 for field, values in bucket.items()})
        for split, bucket in buckets.items()
    }
    train_ids = set(map(int, result['train']['episode_ids']))
    validation_ids = set(map(int, result['validation']['episode_ids']))
    if not train_ids or not validation_ids or train_ids & validation_ids:
        raise RuntimeError('training and validation episode seeds must be nonempty and disjoint')
    result['metadata'] = {
        'seed': seed,
        'episodes': episodes,
        'train_episode_seeds': sorted(train_ids),
        'validation_episode_seeds': sorted(validation_ids),
        'teacher_names': list(TEACHERS),
        'teacher_episode_counts': {name: episodes for name in TEACHERS},
        'teacher_seat_counts': seat_counts,
        'teacher_sample_counts': sample_counts,
        'max_n': max_n,
        'feature_version': 1,
        'encoder_version': 'snapshot-v1',
    }
    return result


def run_training(output_dir, *, episodes=64, epochs=16, pairs=10, seed=7000,
                 n=12, max_n=DEFAULT_MAX_N, eval_seed=None, max_steps=512,
                 batch_size=64, learning_rate=0.08):
    """Collect both teachers, train one student, and evaluate against each teacher."""
    if (type(epochs) is not int or epochs < 1 or type(pairs) is not int or
            not 1 <= pairs <= 10000 or type(batch_size) is not int or
            batch_size < 1 or not np.isfinite(learning_rate) or learning_rate <= 0):
        raise ValueError('invalid training or evaluation budget')
    if eval_seed is None:
        eval_seed = seed + episodes + 100000
    if type(eval_seed) is not int or eval_seed < 0:
        raise ValueError('eval_seed must be a non-negative integer')
    if not (eval_seed + pairs <= seed or eval_seed >= seed + episodes):
        raise ValueError('evaluation seeds must not overlap collection seeds')

    root = Path(output_dir).resolve()
    root.mkdir(parents=True, exist_ok=False)
    dataset = collect_demonstrations(episodes=episodes, seed=seed, n=n,
                                    max_n=max_n, max_steps=max_steps)
    dataset_path = root / 'demonstrations.npz'
    payload = {'metadata': np.asarray(json.dumps(dataset['metadata'], sort_keys=True))}
    for split in ('train', 'validation'):
        for key, value in dataset[split].items():
            payload[f'{split}_{key}'] = value
    with dataset_path.open('xb') as stream:
        np.savez_compressed(stream, **payload)

    model, metrics = train_behavior_cloning(
        dataset, epochs=epochs, batch_size=batch_size,
        learning_rate=learning_rate, seed=seed)
    model['metadata']['teacher_names'] = list(TEACHERS)
    model_path = root / 'student.npz'
    save_model(model, model_path)

    student_factory = lambda seed=0: BehaviorCloningPolicy(model_path, seed=seed)
    evaluations = {}
    for name, teacher in TEACHERS.items():
        evaluations[name] = evaluate_paired(
            student_factory, teacher, pairs=pairs, seed=eval_seed, n=n,
            max_steps=max_steps)

    report = {
        'format': 'tarot-race-two-teacher-training-v1',
        'config': {
            'episodes': episodes, 'epochs': epochs, 'pairs': pairs,
            'seed': seed, 'eval_seed': eval_seed, 'n': n,
            'max_n': max_n, 'max_steps': max_steps,
            'batch_size': batch_size, 'learning_rate': learning_rate,
            'teachers': list(TEACHERS),
        },
        'collection': dataset['metadata'],
        'training': metrics,
        'evaluation': evaluations,
        'artifacts': {
            'demonstrations': dataset_path.name,
            'student_model': model_path.name,
        },
    }
    report_path = root / 'report.json'
    with report_path.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--episodes', type=int, default=64)
    parser.add_argument('--epochs', type=int, default=16)
    parser.add_argument('--pairs', type=int, default=10)
    parser.add_argument('--seed', type=int, default=7000)
    parser.add_argument('--eval-seed', type=int)
    parser.add_argument('--n', type=int, default=12)
    parser.add_argument('--max-n', type=int, default=DEFAULT_MAX_N)
    parser.add_argument('--max-steps', type=int, default=512)
    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--learning-rate', type=float, default=0.08)
    args = parser.parse_args(argv)
    try:
        report = run_training(**vars(args))
    except (ValueError, OSError, RuntimeError) as error:
        parser.error(str(error))
    summary = {
        'output_dir': str(Path(args.output_dir).resolve()),
        'training': report['training'],
        'evaluation': {
            name: {'wins': result['wins'], 'truncations': result['truncations'],
                   'mean_student_return': result['mean_a_return']}
            for name, result in report['evaluation'].items()
        },
    }
    print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
