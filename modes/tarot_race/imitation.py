"""基于公开快照与 NumPy 的 Tarot Race 行为克隆小基线。

数据特征采用 stateless snapshot 编码：最近事件固定取 public history[-3:]，
训练和推理完全相同，不依赖 TarotRaceLearningEnv 的 new_events。
"""
import argparse
import json
from pathlib import Path

import numpy as np

from modes.tarot_race.agent.race_policy import HeuristicRacePolicy
from modes.tarot_race.learning import DEFAULT_MAX_N, encode_public_observation
from modes.tarot_race.training import TarotRaceEnv, evaluate_paired

FEATURE_VERSION = 1
ENCODER_VERSION = 'snapshot-v1'
MODEL_FORMAT = 'tarot-race-numpy-bc-v1'


# 作用：将公开快照编码为固定维特征和位置 mask。输入：公开观察、padding 上限。输出：float32 特征、bool mask。
def encode_imitation_observation(observation, max_n=DEFAULT_MAX_N):
    """只编码公开快照；输出特征按当前行动方视角、mask 对齐 1-based 位置。"""
    if not isinstance(observation, dict) or type(observation.get('turn')) is not int:
        raise ValueError('observation must be a public snapshot with turn')
    encoded = encode_public_observation(observation, max_n=max_n,
                                        seat=observation['turn'])
    features = np.asarray(encoded['observation'], dtype=np.float32)
    mask = np.asarray(encoded['action_mask'], dtype=np.bool_)
    if not np.isfinite(features).all() or not mask.any():
        raise ValueError('observation features must be finite and have legal actions')
    return features, mask


# 作用：验证示范数据集结构、标签与合法性。输入：data 字典。输出：规范化数组字典。
def validate_dataset(data):
    """验证 features/masks/labels/episode_ids 数组以及标签对应合法动作。"""
    try:
        raw_labels = np.asarray(data['labels'])
        raw_episode_ids = np.asarray(data['episode_ids'])
        raw_masks = np.asarray(data['masks'])
        if raw_labels.dtype.kind not in 'iu' or raw_episode_ids.dtype.kind not in 'iu':
            raise ValueError('labels and episode_ids must be integers')
        if raw_masks.dtype.kind != 'b' and (not np.isfinite(raw_masks).all() or not np.isin(raw_masks, (0, 1)).all()):
            raise ValueError('masks must contain only booleans or 0/1')
        x = np.asarray(data['features'], dtype=np.float32)
        masks = np.asarray(raw_masks, dtype=np.bool_)
        labels = np.asarray(raw_labels, dtype=np.int64)
        episode_ids = np.asarray(raw_episode_ids, dtype=np.int64)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('dataset must contain features, masks, labels, episode_ids') from exc
    if x.ndim != 2 or masks.ndim != 2 or len(x) == 0 or len(x) != len(masks):
        raise ValueError('features and masks must be nonempty 2D arrays of equal length')
    if labels.shape != (len(x),) or episode_ids.shape != (len(x),):
        raise ValueError('labels and episode_ids must have one value per row')
    if not np.isfinite(x).all() or not masks.any(axis=1).all():
        raise ValueError('features must be finite and every row must have legal actions')
    if masks.shape[1] < 1 or np.any(labels < 0) or np.any(labels >= masks.shape[1]):
        raise ValueError('labels must be zero-based action indices in range')
    if not masks[np.arange(len(x)), labels].all():
        raise ValueError('every demonstration label must be legal under its mask')
    return {'features': x, 'masks': masks, 'labels': labels,
            'episode_ids': episode_ids}


# 作用：按 episode seed 收集启发策略示范并切分数据。输入：预算与 seed 配置。输出：train/validation 分组数据及元信息。
def collect_demonstrations(episodes=12, seed=0, n=12, max_n=DEFAULT_MAX_N,
                           validation_fraction=0.25, max_steps=512):
    """完整 episode 先按 seed 分组后采集；每局两座位各一条轨迹。"""
    if type(episodes) is not int or episodes < 2:
        raise ValueError('episodes must be an integer >= 2')
    if type(seed) is not int or seed < 0 or type(n) is not int or type(max_n) is not int or max_n < n:
        raise ValueError('invalid seed/n/max_n')
    if not 0.0 < validation_fraction < 1.0:
        raise ValueError('validation_fraction must be between 0 and 1')
    rng = np.random.default_rng(seed)
    episode_seeds = np.arange(seed, seed + episodes, dtype=np.int64)
    shuffled = episode_seeds.copy()
    rng.shuffle(shuffled)
    validation_count = min(episodes - 1, max(1, round(episodes * validation_fraction)))
    validation_seeds = set(int(v) for v in shuffled[:validation_count])
    buckets = {name: {key: [] for key in ('features', 'masks', 'labels', 'episode_ids')}
               for name in ('train', 'validation')}
    seat_counts = {'train': [0, 0], 'validation': [0, 0]}
    for episode_seed in episode_seeds:
        split = 'validation' if int(episode_seed) in validation_seeds else 'train'
        for seat in (0, 1):
            env = TarotRaceEnv(n=n, seed=int(episode_seed), max_steps=max_steps)
            policy = HeuristicRacePolicy(seed=int(episode_seed) * 2 + seat)
            obs = env.observe()
            while not (env.terminated or env.truncated):
                features, mask = encode_imitation_observation(obs, max_n)
                action = policy.choose_action(obs)
                if not 1 <= action <= len(mask) or not mask[action - 1]:
                    raise RuntimeError('expert selected an illegal action')
                if obs['turn'] == seat:
                    bucket = buckets[split]
                    bucket['features'].append(features)
                    bucket['masks'].append(mask)
                    bucket['labels'].append(action - 1)
                    bucket['episode_ids'].append(int(episode_seed))
                    seat_counts[split][seat] += 1
                obs, _, _, _, _ = env.step(action)
    result = {}
    for split, bucket in buckets.items():
        result[split] = validate_dataset({key: np.asarray(value) for key, value in bucket.items()})
    if set(result['train']['episode_ids']) & set(result['validation']['episode_ids']):
        raise RuntimeError('episode leakage across train and validation')
    result['metadata'] = {'seed': seed, 'episodes': episodes, 'train_episode_seeds': sorted(set(map(int, result['train']['episode_ids']))),
                          'validation_episode_seeds': sorted(set(map(int, result['validation']['episode_ids']))),
                          'seat_sample_counts': seat_counts, 'max_n': max_n, 'feature_version': FEATURE_VERSION,
                          'encoder_version': ENCODER_VERSION}
    return result


# 作用：对动作 logits 使用合法 mask 计算稳定 softmax。输入：logits 与 mask。输出：概率矩阵。
def masked_softmax(logits, masks):
    """将非法动作概率严格置零，并对每行合法动作归一化。"""
    logits = np.asarray(logits, dtype=np.float64)
    masks = np.asarray(masks, dtype=np.bool_)
    if (logits.shape != masks.shape or logits.ndim != 2 or not np.isfinite(logits).all()
            or not masks.any(axis=1).all()):
        raise ValueError('logits must be finite and match nonempty 2D masks')
    masked = np.where(masks, logits, -np.inf)
    maximum = np.max(masked, axis=1, keepdims=True)
    exp = np.where(masks, np.exp(masked - maximum), 0.0)
    return exp / exp.sum(axis=1, keepdims=True)


# 作用：计算带合法动作 mask 的交叉熵。输入：logits、mask、零基标签。输出：标量损失。
def masked_cross_entropy(logits, masks, labels):
    """计算只在合法动作集合上归一化的平均负对数似然。"""
    masks = np.asarray(masks, dtype=np.bool_)
    probs = masked_softmax(logits, masks)
    raw_labels = np.asarray(labels)
    if raw_labels.dtype.kind not in 'iu':
        raise ValueError('labels must be integers')
    labels = np.asarray(raw_labels, dtype=np.int64)
    if (labels.shape != (len(probs),) or np.any(labels < 0) or
            np.any(labels >= probs.shape[1]) or not masks[np.arange(len(probs)), labels].all()):
        raise ValueError('labels must select legal actions')
    return float(-np.log(np.maximum(probs[np.arange(len(probs)), labels], 1e-30)).mean())


# 作用：保存线性策略参数与受校验 metadata。输入：模型字典和目标路径。输出：实际保存路径。
def save_model(model, path, overwrite=False):
    """以不含 pickle 的压缩 NPZ 保存参数；默认拒绝覆盖已有文件。"""
    path = Path(path)
    if path.exists() and not overwrite:
        raise FileExistsError(str(path))
    weights = np.asarray(model['weights'], dtype=np.float32)
    bias = np.asarray(model['bias'], dtype=np.float32)
    metadata = model.get('metadata', {})
    expected = (metadata.get('feature_dim'), metadata.get('action_dim'))
    if weights.ndim != 2 or bias.shape != (weights.shape[1],) or expected != weights.shape:
        raise ValueError('model parameter shapes do not match metadata')
    if (metadata.get('format') != MODEL_FORMAT or metadata.get('feature_version') != FEATURE_VERSION
            or metadata.get('encoder_version') != ENCODER_VERSION):
        raise ValueError('unsupported model metadata')
    if path.suffix.lower() != '.npz':
        raise ValueError('model path must end with .npz')
    with path.open('xb' if not overwrite else 'wb') as stream:
        np.savez_compressed(stream, weights=weights, bias=bias,
                            metadata=np.asarray(json.dumps(metadata, sort_keys=True)))
    return path


# 作用：安全加载 NPZ 并验证格式、版本、最大 n 和参数形状。输入：模型路径及可选 max_n。输出：numpy 模型字典。
def load_model(path, max_n=None):
    """禁用 pickle 加载参数，并拒绝不兼容的特征版本/维度元信息。"""
    with np.load(path, allow_pickle=False) as archive:
        weights = np.asarray(archive['weights'], dtype=np.float32)
        bias = np.asarray(archive['bias'], dtype=np.float32)
        metadata = json.loads(str(archive['metadata'].item()))
    if (metadata.get('format') != MODEL_FORMAT or metadata.get('feature_version') != FEATURE_VERSION
            or metadata.get('encoder_version') != ENCODER_VERSION):
        raise ValueError('unsupported model format or encoder/feature version')
    if type(metadata.get('max_n')) is not int or (max_n is not None and max_n != metadata['max_n']):
        raise ValueError('model max_n mismatch')
    if weights.ndim != 2 or bias.shape != (weights.shape[1],):
        raise ValueError('invalid model parameter shapes')
    max_n_value = metadata['max_n']
    if (metadata.get('feature_dim'), metadata.get('action_dim')) != weights.shape:
        raise ValueError('model metadata shape mismatch')
    if weights.shape != (2 * max_n_value * max_n_value + 21 * max_n_value + 21, 2 * max_n_value):
        raise ValueError('model dimensions do not match max_n encoder shape')
    if not np.isfinite(weights).all() or not np.isfinite(bias).all():
        raise ValueError('model parameters must be finite')
    return {'weights': weights, 'bias': bias, 'metadata': metadata}


# 作用：训练 masked softmax 线性行为克隆器并报告 heldout imitation 指标。输入：训练/验证集、epochs、种子。输出：模型与指标报告。
def train_behavior_cloning(data, epochs=8, batch_size=64, learning_rate=0.08, seed=0,
                            initial_model=None):
    """训练线性策略，可从兼容 checkpoint 暖启动；验证指标只表示示范拟合度。"""
    if not isinstance(data, dict) or 'train' not in data or 'validation' not in data:
        raise ValueError('training requires explicit train and validation splits')
    if data.get('metadata', {}).get('encoder_version') != ENCODER_VERSION or data.get('metadata', {}).get('feature_version') != FEATURE_VERSION:
        raise ValueError('dataset encoder/feature version mismatch')
    metadata = data.get('metadata', {})
    max_n = metadata.get('max_n')
    if type(max_n) is not int or max_n < 8:
        raise ValueError('dataset metadata max_n must be an integer >= 8')
    train = validate_dataset(data['train'])
    validation = validate_dataset(data['validation'])
    expected_shape = (2 * max_n * max_n + 21 * max_n + 21, 2 * max_n)
    if train['features'].shape[1] != expected_shape[0] or train['masks'].shape[1] != expected_shape[1]:
        raise ValueError('dataset array shapes do not match metadata max_n')
    if set(train['episode_ids']) & set(validation['episode_ids']):
        raise ValueError('train and validation episode ids must be disjoint')
    if train['features'].shape[1] != validation['features'].shape[1] or train['masks'].shape[1] != validation['masks'].shape[1]:
        raise ValueError('train/validation dimensions differ')
    if (type(epochs) is not int or epochs < 1 or type(batch_size) is not int or batch_size < 1
            or not np.isfinite(learning_rate) or learning_rate <= 0
            or type(seed) is not int or seed < 0):
        raise ValueError('invalid training budget or seed')
    x, masks, labels = train['features'], train['masks'], train['labels']
    rng = np.random.default_rng(seed)
    if initial_model is None:
        weights = rng.normal(0.0, 0.01, (x.shape[1], masks.shape[1])).astype(np.float64)
        bias = np.zeros(masks.shape[1], dtype=np.float64)
    else:
        if not isinstance(initial_model, dict) or not isinstance(initial_model.get('metadata'), dict):
            raise ValueError('initial_model must contain weights, bias, and metadata')
        source_meta = initial_model['metadata']
        source_weights = np.asarray(initial_model.get('weights'), dtype=np.float64)
        source_bias = np.asarray(initial_model.get('bias'), dtype=np.float64)
        if (source_meta.get('format') != MODEL_FORMAT or
                source_meta.get('encoder_version') != ENCODER_VERSION or
                source_meta.get('feature_version') != FEATURE_VERSION or
                source_meta.get('max_n') != max_n or
                source_weights.shape != expected_shape or
                source_bias.shape != (masks.shape[1],) or
                not np.isfinite(source_weights).all() or
                not np.isfinite(source_bias).all()):
            raise ValueError('initial_model is incompatible with the dataset')
        weights = source_weights.copy()
        bias = source_bias.copy()
    for _ in range(epochs):
        order = rng.permutation(len(x))
        for start in range(0, len(x), batch_size):
            ids = order[start:start + batch_size]
            batch_masks = masks[ids]
            probs = masked_softmax(x[ids] @ weights + bias, batch_masks)
            probs[np.arange(len(ids)), labels[ids]] -= 1.0
            probs /= len(ids)
            weights -= learning_rate * (x[ids].T @ probs)
            bias -= learning_rate * probs.sum(axis=0)
    model = {'weights': weights.astype(np.float32), 'bias': bias.astype(np.float32),
             'metadata': {'format': MODEL_FORMAT, 'feature_version': FEATURE_VERSION,
                          'encoder_version': ENCODER_VERSION,
                          'max_n': int(data.get('metadata', {}).get('max_n', DEFAULT_MAX_N)),
                          'model_kind': 'linear masked-softmax behavioral cloning',
                          'training_episode_seeds': sorted(set(map(int, train['episode_ids']))),
                          'feature_dim': int(x.shape[1]), 'action_dim': int(masks.shape[1])}}
    validation_probs = masked_softmax(validation['features'] @ model['weights'] + model['bias'], validation['masks'])
    report = {'epochs': epochs, 'train_samples': int(len(x)), 'validation_samples': int(len(validation['labels'])),
              'validation_imitation_accuracy': float(np.mean(validation_probs.argmax(axis=1) == validation['labels'])),
              'validation_imitation_cross_entropy': masked_cross_entropy(validation['features'] @ model['weights'] + model['bias'], validation['masks'], validation['labels']),
              'metric_scope': 'heldout imitation fit; not win strength'}
    return model, report


# 作用：提供可供 paired evaluator 调用的公开快照策略。输入：模型或路径。输出：策略对象。
class BehaviorCloningPolicy:
    """以公开 snapshot 特征与合法 mask 选择 1-based action。"""

    # 作用：加载或接收参数。输入：NPZ 路径/模型字典及随机种子。输出：策略实例。
    def __init__(self, model, seed=0):
        """初始化只读取特征维度一致的线性模型。"""
        self.model = load_model(model) if isinstance(model, (str, Path)) else model
        metadata = self.model.get('metadata', {})
        weights = np.asarray(self.model.get('weights'))
        bias = np.asarray(self.model.get('bias'))
        max_n = metadata.get('max_n')
        if (metadata.get('format') != MODEL_FORMAT or metadata.get('feature_version') != FEATURE_VERSION
                or metadata.get('encoder_version') != ENCODER_VERSION or type(max_n) is not int
                or metadata.get('feature_dim') != 2 * max_n * max_n + 21 * max_n + 21
                or metadata.get('action_dim') != 2 * max_n
                or weights.shape != (2 * max_n * max_n + 21 * max_n + 21, 2 * max_n)
                or bias.shape != (2 * max_n,) or not np.isfinite(weights).all()
                or not np.isfinite(bias).all()):
            raise ValueError('invalid in-memory model metadata or shape')
        self.rng = np.random.default_rng(seed)

    # 作用：基于公开观察选择合法位置。输入：公开 snapshot。输出：1-based 合法动作。
    def choose_action(self, observation):
        """合法动作中取最高 logit；并列时由本地 RNG 可复现地打破。"""
        max_n = self.model['metadata']['max_n']
        features, mask = encode_imitation_observation(observation, max_n)
        if features.shape[0] != self.model['weights'].shape[0] or len(mask) != self.model['weights'].shape[1]:
            raise ValueError('observation shape does not match model')
        logits = features @ self.model['weights'] + self.model['bias']
        logits = np.where(mask, logits, -np.inf)
        choices = np.flatnonzero(logits == np.max(logits))
        return int(self.rng.choice(choices)) + 1


# 作用：执行 imitation 子命令。输入：命令行参数。输出：报告 JSON。
def main(argv=None):
    """运行 collect/train/evaluate/all 小预算工作流并写出明确指定的文件。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('collect', 'train', 'evaluate', 'all'))
    parser.add_argument('--data', default='race_imitation_data.npz')
    parser.add_argument('--model', default='race_imitation_model.npz')
    parser.add_argument('--report', default='race_imitation_report.json')
    parser.add_argument('--episodes', type=int, default=8)
    parser.add_argument('--pairs', type=int, default=2)
    parser.add_argument('--epochs', type=int, default=4)
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--n', type=int, default=12)
    args = parser.parse_args(argv)
    try:
        report = {}
        write_paths = []
        if args.command in ('collect', 'all'):
            if Path(args.data).suffix.lower() != '.npz':
                raise ValueError('--data must end with .npz')
            write_paths.append(Path(args.data).resolve())
        if args.command in ('train', 'all'):
            if Path(args.model).suffix.lower() != '.npz':
                raise ValueError('--model must end with .npz')
            write_paths.append(Path(args.model).resolve())
        write_paths.append(Path(args.report).resolve())
        read_paths = []
        if args.command == 'train':
            read_paths.append(Path(args.data).resolve())
        if args.command == 'evaluate':
            read_paths.append(Path(args.model).resolve())
        if len(set(write_paths)) != len(write_paths) or set(write_paths) & set(read_paths):
            raise ValueError('data/model/report paths must be distinct')
        for output_path in write_paths:
            if output_path.exists():
                raise FileExistsError(str(output_path))
        if args.command in ('collect', 'all'):
            dataset = collect_demonstrations(args.episodes, args.seed, args.n)
            data_path = Path(args.data)
            np.savez_compressed(data_path, train_features=dataset['train']['features'], train_masks=dataset['train']['masks'], train_labels=dataset['train']['labels'], train_episode_ids=dataset['train']['episode_ids'], validation_features=dataset['validation']['features'], validation_masks=dataset['validation']['masks'], validation_labels=dataset['validation']['labels'], validation_episode_ids=dataset['validation']['episode_ids'], metadata=np.asarray(json.dumps(dataset['metadata'])))
            report['collection'] = dataset['metadata']
        if args.command in ('train', 'all'):
            if args.command == 'train':
                with np.load(args.data, allow_pickle=False) as archive:
                    metadata = json.loads(str(archive['metadata'].item()))
                    dataset = {'metadata': metadata}
                    for split in ('train', 'validation'):
                        dataset[split] = {key: archive[f'{split}_{suffix}'] for key, suffix in (('features', 'features'), ('masks', 'masks'), ('labels', 'labels'), ('episode_ids', 'episode_ids'))}
            model, metrics = train_behavior_cloning(dataset, epochs=args.epochs, seed=args.seed)
            save_model(model, args.model)
            report['training'] = metrics
        if args.command == 'evaluate':
            policy = lambda seed=0: BehaviorCloningPolicy(args.model, seed=seed)
            trained = load_model(args.model)
            evaluation_seed = args.seed
            training_seeds = set(map(int, trained['metadata'].get('training_episode_seeds', [])))
            overlap = training_seeds.intersection(range(evaluation_seed, evaluation_seed + args.pairs))
            if overlap:
                raise ValueError(f'evaluation seed range overlaps training episodes {sorted(overlap)}; choose another --seed')
            report['evaluation'] = evaluate_paired(policy, HeuristicRacePolicy, pairs=args.pairs, seed=evaluation_seed, n=args.n)
            report['evaluation_seed'] = evaluation_seed
        if args.command == 'all':
            policy = lambda seed=0: BehaviorCloningPolicy(args.model, seed=seed)
            evaluation_seed = args.seed + args.episodes
            report['evaluation'] = evaluate_paired(policy, HeuristicRacePolicy, pairs=args.pairs, seed=evaluation_seed, n=args.n)
            report['evaluation_seed'] = evaluation_seed
        report['seed'] = args.seed
        report_path = Path(args.report)
        if report_path.exists():
            raise FileExistsError(str(report_path))
        report_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report, indent=2))
    except (ValueError, FileExistsError, OSError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
