"""无依赖固定维度公开观测编码与单座学习接口。"""
import random

DEFAULT_MAX_N = 22

from modes.tarot_race.agent.race_policy import RandomRacePolicy
from modes.tarot_race.training import TarotRaceEnv


# 作用：把公开快照编码成固定维度。输入：快照、padding 上限、学习座位与新增事件。输出：特征、可执行 mask 和结束标志。
def encode_public_observation(observation, max_n=None, seat=0, new_events=None):
    """编码公开快照为定长浮点 tuple、可执行动作 mask 和结束标志。"""
    if not isinstance(observation, dict):
        raise ValueError("observation must be a public observation dict")
    n = observation.get('n')
    if type(n) is not int or n < 1:
        raise ValueError("observation n must be a positive integer")
    if max_n is None:
        max_n = DEFAULT_MAX_N
    if type(max_n) is not int or max_n < n:
        raise ValueError("max_n must be an integer >= observation n")
    if type(seat) is not int or seat not in (0, 1):
        raise ValueError("seat must be 0 or 1")
    size = 2 * max_n
    values = []
    # 作用：生成定宽类别编码。输入：类别索引与宽度。输出：浮点 one-hot 列表。
    def onehot(index, width):
        """将类别索引映射到定长 one-hot 数值列表。"""
        return [float(i == index) for i in range(width)]
    values.extend(onehot(observation['phase'] == 'second', 2))
    values.extend(onehot(observation['turn'] == seat, 2))
    scores = observation['scores']
    target = observation['target_score']
    values.extend([min(1.0, float(scores[seat]) / target),
                   min(1.0, float(scores[1 - seat]) / target)])
    values.extend(onehot(observation['fate'] - 1, max_n))
    first = observation['first']
    values.extend(onehot(-1 if first is None else first['position'] - 1, size))
    values.extend(onehot(-1 if first is None else first['value'] - 1, max_n))
    steps = observation['steps']
    remaining = observation['steps_remaining']
    values.extend([float(steps) / max(1, steps + remaining),
                   float(remaining) / max(1, steps + remaining)])
    memory = {item['position']: item for item in observation['memory']}
    max_age = max(1, steps)
    removed = set(observation['removed'])
    for position in range(1, size + 1):
        item = memory.get(position)
        present = item is not None
        values.append(float(present))
        values.extend(onehot(item['value'] - 1, max_n) if present else [0.0] * max_n)
        values.append(min(1.0, item['age'] / max_age) if present else 0.0)
        values.append(float(position in removed))
        values.append(float(position <= observation['n'] * 2))
    # 最近三个事件槽带有效位；封装器传入本次新增事件，独立编码器默认取快照末尾。
    events = observation['history'][-3:] if new_events is None else list(new_events)[-3:]
    values.append(len(events) / 3.0)
    for event in events:
        values.append(1.0)
        values.extend(onehot(event['position'] - 1, size))
        values.extend(onehot(event['value'] - 1, max_n))
        values.extend(onehot(event['seat'] == seat, 2))
        values.append(min(1.0, (steps - event['step']) / max_age))
    for _ in range(3 - len(events)):
        values.extend([0.0] * (1 + size + max_n + 3))
    legal = [False] * size
    for position in observation['legal_actions']:
        legal[position - 1] = True
    ended = bool(observation['terminated'] or observation['truncated'])
    if ended:
        legal = [False] * size
    return {'observation': tuple(values), 'action_mask': tuple(legal),
            'episode_ended': ended}


# 作用：提供单座学习者的竞速回合接口。输入：棋盘、种子、对手与预算配置。输出：可 reset/step 的环境对象。
class TarotRaceLearningEnv:
    """单学习座封装；动作 0-based，观测只编码公开信息。"""
    # 作用：校验并保存环境配置。输入：棋盘、随机种子、座位与对手工厂。输出：初始化环境。
    def __init__(self, n=12, seed=0, fate=None, max_steps=512, seat=0,
                 opponent_factory=RandomRacePolicy, max_n=None):
        """校验固定配置并保存对手工厂；返回可 reset 的训练接口。"""
        if type(n) is not int or not 8 <= n <= DEFAULT_MAX_N:
            raise ValueError("n must be an integer in 8..22")
        if type(max_steps) is not int or max_steps < 1:
            raise ValueError("max_steps must be a positive integer")
        if type(seed) is not int:
            raise ValueError("seed must be an integer")
        if type(seat) is not int or seat not in (0, 1):
            raise ValueError("seat must be 0 or 1")
        if fate is not None and (type(fate) is not int or not 1 <= fate <= n):
            raise ValueError("fate must be None or an integer in 1..n")
        if max_n is None:
            max_n = DEFAULT_MAX_N
        if type(max_n) is not int or max_n < n:
            raise ValueError("max_n must be an integer >= n")
        if not callable(opponent_factory):
            raise ValueError("opponent_factory must be callable")
        self.n, self.seed, self.fate = n, seed, fate
        self.max_steps, self.seat, self.max_n = max_steps, seat, max_n
        self.opponent_factory = opponent_factory
        self._rng = random.Random(seed)
        self.reset()

    # 作用：编码当前公开状态并构造 bootstrap mask。输入：本次新事件。输出：编码观测、公开快照与 padded 物理 mask。
    def _snapshot(self, new_events=()):
        """编码公开快照并返回截断时的 padded 物理合法 mask。"""
        public = self.env.observe()
        encoded = encode_public_observation(public, self.max_n, self.seat,
                                            new_events=new_events)
        physical = [False] * (2 * self.max_n)
        if not public['terminated']:
            removed = set(public['removed'])
            first_pos = (public['first']['position']
                         if public['phase'] == 'second' and public['first'] else None)
            for position in range(1, 2 * self.n + 1):
                physical[position - 1] = position not in removed and position != first_pos
        return encoded, public, tuple(physical)

    # 作用：按可选座位或种子开启一局。输入：座位与种子。输出：编码观测及公开 reset 信息。
    def reset(self, seat=None, seed=None):
        """按可选座位和种子重开；省略 seed 时推进本地 episode RNG。"""
        if seat is not None and (type(seat) is not int or seat not in (0, 1)):
            raise ValueError("seat must be 0 or 1")
        if seed is not None and type(seed) is not int:
            raise ValueError("seed must be an integer")
        next_seat = self.seat if seat is None else seat
        if seed is not None:
            self._rng.seed(seed)
        board_seed = self._rng.getrandbits(63)
        opponent_seed = self._rng.getrandbits(63)
        self.seat = next_seat
        self.env = TarotRaceEnv(n=self.n, seed=board_seed, fate=self.fate,
                                max_steps=self.max_steps)
        self.opponent = self.opponent_factory(seed=opponent_seed)
        reset_transitions = []
        while self.env.observe()['turn'] != self.seat and not (self.env.terminated or self.env.truncated):
            reset_transitions.append(self._advance_opponent())
        new_events = [result[4]['reveal'] for result in reset_transitions]
        encoded, public, physical = self._snapshot(new_events)
        info = {'public_observation': public, 'terminated': self.env.terminated,
                'truncated': self.env.truncated,
                'bootstrap_ready': not self.env.terminated and public['turn'] == self.seat,
                'bootstrap_action_mask': physical,
                'turn': public['turn'], 'elapsed_core_steps': public['steps'],
                'transitions': reset_transitions, 'new_events': new_events}
        return encoded, info

    # 作用：执行一次对手翻牌。输入：当前公开状态。输出：核心 transition 元组。
    def _advance_opponent(self):
        """自动执行一次对手翻牌并返回其公开 transition。"""
        obs = self.env.observe()
        action = self.opponent.choose_action(obs)
        return self.env.step(action)

    # 作用：应用学习者 0-based 动作并推进至下一决策点。输入：动作索引。输出：观测、学习者奖励、结束标志和公开信息。
    def step(self, action):
        """提交 0-based 合法动作；返回编码、固定座奖励、结束标志和公开信息。"""
        if self.env.terminated or self.env.truncated:
            raise RuntimeError("episode ended; call reset before stepping")
        if self.env.observe()['turn'] != self.seat:
            raise RuntimeError("not the learner's decision")
        if type(action) is not int or not 0 <= action < 2 * self.n:
            raise ValueError("action must be a 0-based integer position")
        position = action + 1
        if position not in self.env.legal_actions():
            raise ValueError("action is not physically legal")
        learner_result = self.env.step(position)
        transitions = [learner_result]
        while not (self.env.terminated or self.env.truncated) and self.env.observe()['turn'] != self.seat:
            transitions.append(self._advance_opponent())
        new_events = [result[4]['reveal'] for result in transitions]
        encoded, public, physical = self._snapshot(new_events)
        reward = sum(result[1][self.seat] for result in transitions)
        info = {'public_observation': public, 'transitions': transitions,
                'learner_transition': learner_result[4],
                'opponent_transitions': [result[4] for result in transitions[1:]],
                'elapsed_core_steps': len(transitions),
                'new_events': new_events,
                'bootstrap_ready': not self.env.terminated and
                                   (not self.env.truncated or public['turn'] == self.seat),
                'bootstrap_action_mask': physical,
                'turn': public['turn']}
        return encoded, reward, self.env.terminated, self.env.truncated, info
