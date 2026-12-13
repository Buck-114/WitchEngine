"""基于公开牌面关系特征的共享动作评分策略。"""
import json
from pathlib import Path
import numpy as np
from modes.tarot_race.agent.race_policy import HeuristicRacePolicy
from modes.tarot_race.imitation import encode_imitation_observation, masked_softmax
from modes.tarot_race.training import TarotRaceEnv

FEATURE_VERSION = 1
ENCODER_VERSION = 'relational-v1'
MODEL_FORMAT = 'tarot-race-relational-numpy-v1'
FEATURE_NAMES = (
    'memory_matches_first', 'known_mate_count', 'youngest_mate_age',
    'mean_mate_age', 'memory_matches_fate', 'own_score_urgent',
    'opponent_score_urgent', 'own_score_fraction', 'opponent_score_fraction',
    'candidate_age', 'candidate_unknown', 'board_present', 'first_phase',
)
FEATURE_DIM = len(FEATURE_NAMES)
DUAL_ARRAY_ENCODER_VERSION = 'dual-array-v1'
DUAL_ARRAY_FEATURE_NAMES = (
    'match_first_probability', 'expected_best_match_probability',
    'expected_pair_points', 'expected_own_win_probability',
    'expected_opponent_win_points_denial_probability', 'fate_probability',
    'determined', 'paired', 'unknown', 'own_score_fraction',
    'opponent_score_fraction', 'first_phase', 'normalized_candidate_entropy',
)


def encode_dual_array_observation(public_obs, max_n=22):
    """Encode public dual-array knowledge; no age or card identity features."""
    from modes.tarot_race.dual_policy import DualArrayRacePolicy
    if not isinstance(public_obs, dict):
        raise ValueError('public_obs must be a dict')
    n = public_obs.get('n')
    legal = public_obs.get('legal_actions')
    if type(max_n) is not int or max_n < 8 or type(n) is not int or not 1 <= n <= max_n:
        raise ValueError('invalid observation n/max_n')
    if not isinstance(legal, (list, tuple)) or not legal:
        raise ValueError('observation must contain legal actions')
    if any(type(a) is not int or not 1 <= a <= 2*n for a in legal):
        raise ValueError('invalid legal action')
    teacher = DualArrayRacePolicy(seed=0)
    pair_map, possible, removed = teacher._snapshot(public_obs)
    counts = teacher._counts(n, pair_map, possible, removed)
    scores, turn, target = public_obs.get('scores'), public_obs.get('turn'), public_obs.get('target_score')
    if (not isinstance(scores, (list, tuple)) or len(scores) != 2 or type(turn) is not int or turn not in (0,1) or
            type(target) not in (int,float) or target <= 0):
        raise ValueError('invalid score/turn fields')
    own, enemy = scores[turn], scores[1-turn]
    size = 2*max_n
    x = np.zeros((size, len(DUAL_ARRAY_FEATURE_NAMES)), dtype=np.float32)
    mask = np.zeros(size, dtype=np.bool_)
    first = public_obs.get('first')
    distributions = teacher.card_distributions(public_obs)
    actions = list(legal)
    for action in actions:
        mask[action-1] = True
        pfirst = 0.0 if first is None else teacher._p_match(first['position'], action, pair_map, possible, removed, counts)
        fate = public_obs.get('fate')
        fatep = distributions[action, fate] if type(fate) is int and 0 <= fate <= n else 0.0
        if first is None:
            _, best, pair_points, own_win_p, enemy_denial_p = teacher.expected_action_metrics(
                action, actions, pair_map, possible, removed, counts, fate, own, enemy, target)
        else:
            gain = 2 if first.get('value') == fate else 1
            pair_points = pfirst * gain
            own_win_p = pfirst * float(own + gain >= target)
            enemy_denial_p = pfirst * float(enemy + gain >= target)
            best = pfirst
        state = pair_map[action]
        probabilities = distributions[action]
        positive = probabilities[probabilities > 0]
        entropy = float(-np.sum(positive * np.log(positive)) / np.log(max(2, n)))
        x[action-1] = (pfirst, best, pair_points, own_win_p,
                       enemy_denial_p, fatep,
                       float(state == action), float(state not in (0, action)), float(state == 0),
                       own/target, enemy/target, float(first is None), entropy)
    if not mask.any() or not np.isfinite(x).all():
        raise ValueError('invalid dual-array feature output')
    return x, mask


def encode_relational_observation(public_obs, max_n=22):
    """输入公开快照和 padding 上限；输出固定候选特征矩阵及独立合法动作 mask。"""
    if not isinstance(public_obs, dict):
        raise ValueError('public_obs must be a dict')
    n = public_obs.get('n')
    if type(max_n) is not int or max_n < 8 or type(n) is not int or not 1 <= n <= max_n:
        raise ValueError('invalid observation n/max_n')
    legal = public_obs.get('legal_actions')
    if not isinstance(legal, (list, tuple)) or not legal:
        raise ValueError('observation must contain legal actions')
    if any(type(a) is not int or not 1 <= a <= 2*n for a in legal):
        raise ValueError('invalid legal action')
    size = 2 * max_n
    memory = {int(m['position']): m for m in public_obs.get('memory', [])
              if not m.get('removed', False)}
    scores, target = public_obs.get('scores'), public_obs.get('target_score')
    turn, fate, first = public_obs.get('turn'), public_obs.get('fate'), public_obs.get('first')
    if (type(turn) is not int or turn not in (0, 1) or scores is None or
            len(scores) != 2 or not np.isfinite(scores).all() or
            type(target) not in (int, float) or target <= 0 or type(fate) is not int):
        raise ValueError('invalid public score/turn/fate fields')
    if any(type(m.get('value')) is not int or not 1 <= m['value'] <= n or
           type(m.get('age')) is not int or m['age'] < 0 for m in memory.values()):
        raise ValueError('invalid memory value/age')
    scale = max(1, int(public_obs.get('steps', 1)))
    own, enemy = float(scores[turn]), float(scores[1-turn])
    actions = list(legal)
    features = np.zeros((size, FEATURE_DIM), dtype=np.float32)
    mask = np.zeros(size, dtype=np.bool_)
    for action in actions:
        mask[action - 1] = True
        item = memory.get(action)
        present = item is not None
        value = item['value'] if present else None
        mates = [memory[position] for position in actions
                 if position != action and position in memory and present and
                 memory[position]['value'] == value]
        gain = 2 if present and value == fate else 1
        features[action - 1] = (
            float(present and first is not None and value == first['value']),
            min(1, len(mates) / max(1, n - 1)),
            min(1, min((mate['age'] for mate in mates), default=0) / scale) if mates else 0,
            min(1, float(np.mean([mate['age'] for mate in mates])) / scale) if mates else 0,
            float(present and value == fate),
            float(own + gain >= target),
            float(enemy + gain >= target),
            own / target,
            enemy / target,
            min(1, item['age'] / scale) if present else 0,
            float(not present),
            float(action <= 2 * n),
            float(first is None),
        )
    if not mask.any() or not np.isfinite(features).all():
        raise ValueError('invalid feature/mask output')
    return features, mask


def initialize_model(seed, max_n=22, hidden_dim=16, encoder_version=ENCODER_VERSION):
    """输入随机种子及维度；输出初始化的共享 tanh MLP 参数字典。"""
    if (type(seed) is not int or seed < 0 or type(max_n) is not int or
            max_n < 8 or type(hidden_dim) is not int or hidden_dim < 1):
        raise ValueError('invalid model dimensions or seed')
    if encoder_version not in (ENCODER_VERSION, DUAL_ARRAY_ENCODER_VERSION):
        raise ValueError('unsupported encoder_version')
    rng = np.random.default_rng(seed)
    metadata = {
        'format': MODEL_FORMAT,
        'feature_version': FEATURE_VERSION,
        'encoder_version': encoder_version,
        'feature_names': list(FEATURE_NAMES if encoder_version == ENCODER_VERSION else DUAL_ARRAY_FEATURE_NAMES),
        'max_n': max_n,
        'hidden_dim': hidden_dim,
        'feature_dim': FEATURE_DIM,
        'action_dim': 2 * max_n,
        'training_episode_seeds': [],
        'validation_episode_seeds': [],
    }
    return {
        'W1': rng.normal(0, 1 / np.sqrt(FEATURE_DIM), (FEATURE_DIM, hidden_dim)),
        'b1': np.zeros(hidden_dim),
        'W2': rng.normal(0, 1 / np.sqrt(hidden_dim), (hidden_dim, 1)),
        'b2': np.zeros(1),
        'metadata': metadata,
    }


def _validate_model(model):
    """验证模型格式、版本、维度、参数形状及数值有限性。"""
    if not isinstance(model, dict) or not isinstance(model.get('metadata'), dict):
        raise ValueError('model and metadata must be dictionaries')
    meta = model['metadata']
    max_n, hidden = meta.get('max_n'), meta.get('hidden_dim')
    if (meta.get('format') != MODEL_FORMAT or meta.get('feature_version') != FEATURE_VERSION or
        meta.get('encoder_version') not in (ENCODER_VERSION, DUAL_ARRAY_ENCODER_VERSION) or type(max_n) is not int or max_n < 8 or
        type(hidden) is not int or hidden < 1 or meta.get('feature_dim') != FEATURE_DIM or
        meta.get('action_dim') != 2 * max_n or
        ('feature_names' in meta and meta['feature_names'] != list(FEATURE_NAMES if meta.get('encoder_version') == ENCODER_VERSION else DUAL_ARRAY_FEATURE_NAMES))):
        raise ValueError('invalid model metadata')
    expected = {'W1': (FEATURE_DIM, hidden), 'b1': (hidden,), 'W2': (hidden, 1), 'b2': (1,)}
    for key, shape in expected.items():
        value = np.asarray(model.get(key))
        if value.shape != shape or not np.isfinite(value).all():
            raise ValueError('invalid model parameter shape or values')
    return model


def _validate_data(data, max_n=None):
    """输入 split 数组及可选上限；输出类型规范化的特征、mask、标签和 episode id。"""
    try:
        raw_masks = np.asarray(data['masks'])
        labels = np.asarray(data['labels'])
        ids = np.asarray(data['episode_ids'])
        x = np.asarray(data['features'], dtype=np.float64)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('data requires features, masks, labels, episode_ids') from exc
    if raw_masks.dtype.kind != 'b' and (not np.isfinite(raw_masks).all() or not np.isin(raw_masks, (0, 1)).all()):
        raise ValueError('masks must contain only bool or 0/1 values')
    masks = raw_masks.astype(np.bool_)
    if (x.ndim != 3 or x.shape[2] != FEATURE_DIM or masks.shape != x.shape[:2] or
            labels.shape != (len(x),) or ids.shape != (len(x),) or not len(x) or
            not np.isfinite(x).all() or not masks.any(1).all() or
            labels.dtype.kind not in 'iu' or ids.dtype.kind not in 'iu' or np.any(ids < 0)):
        raise ValueError('invalid relational dataset shapes or values')
    labels = labels.astype(np.int64)
    if (np.any(labels < 0) or np.any(labels >= x.shape[1]) or
            not masks[np.arange(len(x)), labels].all()):
        raise ValueError('labels must select legal actions')
    if max_n is not None and x.shape[1] != 2 * max_n:
        raise ValueError('dataset max_n shape mismatch')
    return x, masks, labels, ids.astype(np.int64)


def _loss_grad(model, x, masks, labels):
    """输入模型、候选特征、mask 与零基标签；输出 masked CE 和全参数梯度。"""
    x = np.asarray(x, dtype=np.float64)
    masks = np.asarray(masks, dtype=np.bool_)
    labels = np.asarray(labels, dtype=np.int64)
    if (x.ndim != 3 or x.shape[2] != FEATURE_DIM or masks.shape != x.shape[:2] or
            labels.shape != (len(x),) or not len(x) or not masks.any(1).all() or
            not np.isfinite(x).all()):
        raise ValueError('invalid batch')
    h = np.tanh(x @ model['W1'] + model['b1'])
    probs = masked_softmax((h @ model['W2'] + model['b2'])[..., 0], masks)
    if (np.any(labels < 0) or np.any(labels >= masks.shape[1]) or
            not masks[np.arange(len(x)), labels].all()):
        raise ValueError('labels must select legal actions')
    loss = float(-np.log(np.maximum(probs[np.arange(len(x)), labels], 1e-30)).mean())
    dz = probs
    dz[np.arange(len(x)), labels] -= 1
    dz /= len(x)
    dh = dz[..., None] * model['W2'].reshape(1, 1, -1)
    dp = dh * (1 - h*h)
    gradients = {
        'W1': np.einsum('baf,bah->fh', x, dp),
        'b1': dp.sum((0, 1)),
        'W2': np.sum(h * dz[..., None], axis=(0, 1))[:, None],
        'b2': np.array([dz.sum()]),
    }
    return loss, gradients


def collect_relational_demonstrations(episodes=12, seed=0, ns=(8, 12), max_n=22,
                                     validation_fraction=.25, max_steps=512,
                                     include_snapshot=False, n_values=None,
                                     encoder_version=ENCODER_VERSION):
    """输入 seeds/n/采集配置；输出 train/validation 及元数据，可带对应 snapshot 特征。"""
    if n_values is not None:
        ns = n_values
    if encoder_version not in (ENCODER_VERSION, DUAL_ARRAY_ENCODER_VERSION):
        raise ValueError('unsupported encoder_version')
    ns = tuple(ns)
    if (type(episodes) is not int or not 2 <= episodes <= 2000 or
            type(seed) is not int or seed < 0):
        raise ValueError('episodes must be in 2..2000 and seed nonnegative')
    if (not ns or any(type(n) is not int or not 8 <= n <= max_n for n in ns) or
            not 0 < validation_fraction < 1):
        raise ValueError('invalid n list or validation fraction')
    seeds = list(range(seed, seed + episodes))
    shuffled = seeds.copy()
    np.random.default_rng(seed).shuffle(shuffled)
    nv = min(episodes - 1, max(1, round(episodes * validation_fraction)))
    valid = set(shuffled[:nv])
    buckets = {split: {key: [] for key in ('features', 'masks', 'labels', 'episode_ids')}
               for split in ('train', 'validation')}
    if include_snapshot:
        for bucket in buckets.values():
            bucket['snapshot_features'] = []
    game_count = 0
    terminated_count = 0
    truncated_count = 0
    for ep in seeds:
        bucket = buckets['validation' if ep in valid else 'train']
        for board_n in ns:
            env = TarotRaceEnv(n=board_n, seed=ep, max_steps=max_steps)
            if encoder_version == DUAL_ARRAY_ENCODER_VERSION:
                from modes.tarot_race.dual_policy import DualArrayRacePolicy
                teacher = DualArrayRacePolicy(seed=ep * 7 + board_n)
            else:
                teacher = HeuristicRacePolicy(seed=ep * 7 + board_n)
            obs = env.observe()
            game_count += 1
            while not (env.terminated or env.truncated):
                encoder = (encode_relational_observation if encoder_version == ENCODER_VERSION
                           else encode_dual_array_observation)
                feats, mask = encoder(obs, max_n)
                action = teacher.choose_action(obs)
                if not mask[action - 1]:
                    raise RuntimeError('teacher action is illegal')
                bucket['features'].append(feats)
                bucket['masks'].append(mask)
                bucket['labels'].append(action - 1)
                bucket['episode_ids'].append(ep)
                if include_snapshot:
                    snapshot, _ = encode_imitation_observation(obs, max_n)
                    bucket['snapshot_features'].append(snapshot)
                obs, _, _, _, _ = env.step(action)
            terminated_count += int(env.terminated)
            truncated_count += int(env.truncated)
    result = {}
    for split, bucket in buckets.items():
        core = {key: np.asarray(bucket[key])
                for key in ('features', 'masks', 'labels', 'episode_ids')}
        _validate_data(core, max_n)
        if include_snapshot:
            core['snapshot_features'] = np.asarray(bucket['snapshot_features'])
        result[split] = core
    if set(result['train']['episode_ids']) & set(result['validation']['episode_ids']):
        raise RuntimeError('episode leakage')
    result['metadata'] = {
        'seed': seed, 'episodes': episodes, 'ns': list(ns), 'max_n': max_n,
        'feature_version': FEATURE_VERSION, 'encoder_version': encoder_version,
        'feature_names': list(FEATURE_NAMES if encoder_version == ENCODER_VERSION else DUAL_ARRAY_FEATURE_NAMES),
        'teacher_version': encoder_version,
        'train_episode_seeds': sorted(map(int, set(result['train']['episode_ids']))),
        'validation_episode_seeds': sorted(map(int, set(result['validation']['episode_ids']))),
        'games': game_count, 'terminated_games': terminated_count,
        'truncated_games': truncated_count, 'max_steps': max_steps,
    }
    return result

collect_demonstrations=collect_relational_demonstrations


def train(model, data, epochs=20, batch_size=64, learning_rate=.01, seed=0):
    """输入模型、分组数据及 SGD 配置；输出已训练模型和训练/验证指标。"""
    _validate_model(model)
    meta = model['metadata']
    dmeta = data.get('metadata', {})
    version = meta['encoder_version']
    expected_names = list(FEATURE_NAMES if version == ENCODER_VERSION else DUAL_ARRAY_FEATURE_NAMES)
    if (dmeta.get('feature_version') != FEATURE_VERSION or
            dmeta.get('encoder_version') != version or
            dmeta.get('feature_names', expected_names) != expected_names or
            dmeta.get('max_n') != meta['max_n']):
        raise ValueError('dataset encoder/feature/max_n mismatch')
    train_data = _validate_data(data['train'], meta['max_n'])
    validation_data = _validate_data(data['validation'], meta['max_n'])
    if set(train_data[3]) & set(validation_data[3]):
        raise ValueError('train/validation episode ids must be disjoint')
    if (type(epochs) is not int or epochs < 1 or type(batch_size) is not int or
            batch_size < 1 or type(seed) is not int or seed < 0 or
            not np.isfinite(learning_rate) or learning_rate <= 0):
        raise ValueError('invalid training parameters')

    def metric(batch):
        x, masks, labels, _ = batch
        hidden = np.tanh(x @ model['W1'] + model['b1'])
        logits = (hidden @ model['W2'] + model['b2'])[..., 0]
        probabilities = masked_softmax(logits, masks)
        loss = -np.log(np.maximum(probabilities[np.arange(len(labels)), labels], 1e-30)).mean()
        return {
            'loss': float(loss),
            'accuracy': float(np.mean(probabilities.argmax(1) == labels)),
        }

    untrained = {
        'train': metric(train_data),
        'validation': metric(validation_data),
    }
    x, masks, labels, _ = train_data
    rng = np.random.default_rng(seed)
    for _ in range(epochs):
        order = rng.permutation(len(x))
        for start in range(0, len(x), batch_size):
            indices = order[start:start + batch_size]
            loss, gradients = _loss_grad(model, x[indices], masks[indices], labels[indices])
            if (not np.isfinite(loss) or
                    any(not np.isfinite(value).all() for value in gradients.values())):
                raise ValueError('nonfinite loss/gradient')
            for key in gradients:
                model[key] -= learning_rate * gradients[key]
    meta['training_episode_seeds'] = sorted(map(int, set(train_data[3])))
    meta['validation_episode_seeds'] = sorted(map(int, set(validation_data[3])))
    report = {
        'untrained': untrained,
        'trained': {'train': metric(train_data), 'validation': metric(validation_data)},
        'epochs': epochs,
        'train_samples': len(labels),
        'validation_samples': len(validation_data[2]),
        'metric_scope': 'heldout imitation fit; not win strength',
    }
    return model, report


def evaluate_imitation(model, split):
    """输入模型与数据 split；输出准确率和 masked cross entropy。"""
    _validate_model(model)
    x, masks, labels, _ = _validate_data(split, model['metadata']['max_n'])
    hidden = np.tanh(x @ model['W1'] + model['b1'])
    probabilities = masked_softmax((hidden @ model['W2'] + model['b2'])[..., 0], masks)
    cross_entropy = -np.log(np.maximum(
        probabilities[np.arange(len(labels)), labels], 1e-30)).mean()
    return {
        'accuracy': float(np.mean(probabilities.argmax(1) == labels)),
        'cross_entropy': float(cross_entropy),
    }


def train_behavior_cloning(data, model=None, epochs=20, batch_size=128,
                           learning_rate=.01, seed=0):
    """输入数据及可选模型；输出训练模型和指标，省略模型时按 seed 初始化。"""
    if model is None:
        model = initialize_model(seed, max_n=data['metadata']['max_n'])
    return train(model, data, epochs, batch_size, learning_rate, seed)


class Policy:
    """只使用公开观察，返回 1-based 合法动作。"""
    def __init__(self, model, seed=0):
        """输入模型或 NPZ 路径及 tie-break seed；初始化公开信息策略。"""
        self.model = load_model(model) if isinstance(model, (str, Path)) else model
        _validate_model(self.model)
        if type(seed) is not int or seed < 0:
            raise ValueError('seed must be nonnegative integer')
        self.rng = np.random.default_rng(seed)

    def choose_action(self, public_obs):
        """输入公开观察；输出模型评分最高的合法 1-based 动作。"""
        encoder = (encode_relational_observation
                   if self.model['metadata']['encoder_version'] == ENCODER_VERSION
                   else encode_dual_array_observation)
        features, mask = encoder(public_obs, self.model['metadata']['max_n'])
        hidden = np.tanh(features @ self.model['W1'] + self.model['b1'])
        logits = (hidden @ self.model['W2'] + self.model['b2'])[:, 0]
        logits = np.where(mask, logits, -np.inf)
        tied = np.flatnonzero(logits == logits.max())
        return int(self.rng.choice(tied)) + 1

RelationalPolicy=Policy


def save_model(model, path):
    """输入模型和目标路径；以安全 NPZ 保存，拒绝覆盖已有文件。"""
    path = Path(path)
    if path.suffix.lower() != '.npz':
        raise ValueError('path must end with .npz')
    Policy(model)
    parameters = {
        key: np.asarray(model[key], dtype=np.float64)
        for key in ('W1', 'b1', 'W2', 'b2')
    }
    with path.open('xb') as stream:
        np.savez_compressed(
            stream, **parameters,
            metadata=np.asarray(json.dumps(model['metadata'], sort_keys=True)))
    return path


def load_model(path, max_n=None):
    """输入 NPZ 路径及可选 max_n；禁用 pickle 并返回校验后的模型。"""
    with np.load(path, allow_pickle=False) as archive:
        model = {
            key: np.asarray(archive[key], dtype=np.float64)
            for key in ('W1', 'b1', 'W2', 'b2')
        }
        model['metadata'] = json.loads(str(archive['metadata'].item()))
    Policy(model)
    metadata = model['metadata']
    if ((max_n is not None and metadata['max_n'] != max_n) or
            metadata.get('feature_dim') != FEATURE_DIM or
            metadata.get('action_dim') != 2 * metadata['max_n']):
        raise ValueError('model metadata dimension/max_n mismatch')
    return model
