"""Explicit command boundary for card modes, independent of rendering and IO."""
from copy import deepcopy

from .protocol import Command, Event, Transition

# Public mutations only. No arbitrary method invocation from external input.
COMMANDS = frozenset({
    'pick', 'auto_pick', 'settle', 'resume', 'resume_head',
    'ai_pick', 'choose_swap', 'reveal', 'begin_turn',
    'choose_slot', 'auto_slot', 'choose_target', 'auto_target',
    'skill_push', 'skill_peek', 'skill_heal', 'skill_shuffle',
    'send_swap', 'complete_action', 'abandon_action', 'place',
    'take_over', 'forfeit', 'timeout_position',
})


# 功能：将游戏命令封装为状态和事件转换。
# 输入：游戏实例 game。
# 输出：提供快照和命令分发的会话对象。
class ModeSession:
    """Translate explicit commands into detached, JSON-compatible results.

    The default view contains public information only. Debug board inspection
    must be requested explicitly by trusted local callers, never by a command.
    """

    # 功能：绑定会话操作的游戏实例。
    # 输入：游戏实例 game。
    # 输出：无返回值；保存游戏引用。
    def __init__(self, game):
        self.game = game

    # 功能：生成脱离游戏内部对象的状态快照。
    # 输入：debug 控制默认快照是否包含隐藏牌面。
    # 输出：状态字典；游戏自定义快照优先。
    def snapshot(self, *, debug=False):
        game = self.game
        custom = getattr(game, 'snapshot', None)
        if custom is not None:
            return deepcopy(custom())
        state = {}
        for key in ('n', 'size', 'mode', 'phase', 'over', 'won', 'winner', 'step_count', 'turn',
                    'first', 'second', 'first_value', 'second_value',
                    'scores', 'claimed', 'fate_value', 'slots', 'placements',
                    'turn_count', 'placement_value', 'pending_value', 'complete', 'action_pending'):
            if hasattr(game, key):
                state[key] = deepcopy(getattr(game, key))
        removed = getattr(game, 'removed_positions', None)
        if removed is not None:
            state['removed'] = sorted(removed())
        elif hasattr(game, 'par'):
            state['removed'] = [i for i, value in enumerate(game.par)
                                if i and value == -1]
        rows = getattr(game, 'status_rows', None)
        if rows is not None:
            state['players'] = deepcopy(rows())
        queue = getattr(game, 'queue_rows', None)
        if queue is not None:
            state['queue'] = deepcopy(queue())
        if debug and hasattr(game, 'card_values'):
            state['board'] = list(game.card_values())
        return state

    # 功能：执行受支持的命令并收集状态变化事件。
    # 输入：Command 实例或可转换的命令字典。
    # 输出：Transition；自定义处理器存在时返回其结果。
    def dispatch(self, command):
        if isinstance(command, dict):
            command = Command.from_dict(command)
        if not isinstance(command, Command):
            raise TypeError('expected Command or command object')
        # Continuous simulations supply their own semantic command handler.
        handler = getattr(self.game, 'handle', None)
        if handler is not None:
            return handler(command)
        if command.kind not in COMMANDS:
            raise ValueError(f'unsupported command: {command.kind}')
        method = getattr(self.game, command.kind, None)
        if method is None or not callable(method):
            raise ValueError(f'command not supported by this mode: {command.kind}')
        before = self.snapshot()
        event_seq = getattr(self.game, 'event_seq', None)
        result = method(**command.payload)
        after = self.snapshot()
        events = []
        if command.kind in ('pick', 'reveal', 'resume', 'auto_pick') and result is not None:
            if command.kind == 'auto_pick':
                position, value, second = result
            else:
                second = after.get('phase') == 'settle'
                if command.kind == 'reveal':
                    second = before.get('first') is not None
                position = command.payload.get('position')
                if position is None:
                    position = after.get('second' if second else 'first')
                value = result
            events.append(Event('card_revealed', {'position': position,
                                                  'value': value, 'second': second}))
        if command.kind == 'settle':
            events.append(Event('pair_resolved', {
                'matched': bool(result), 'positions': [before.get('first'), before.get('second')],
                'values': [before.get('first_value'), before.get('second_value')]}))
        removed = sorted(set(after.get('removed', ())) - set(before.get('removed', ())))
        # Judge may mark a match during the second reveal. Presentation removes
        # it only at explicit settlement, after the face has been shown.
        if command.kind == 'settle' and result:
            pair = [before.get('first'), before.get('second')]
            removed = sorted(p for p in pair if p in after.get('removed', ()))
        elif command.kind in ('pick', 'auto_pick', 'reveal', 'resume'):
            removed = []
        if removed:
            events.append(Event('cards_removed', {'positions': removed}))
        for key, kind in (('scores', 'score_changed'), ('turn', 'turn_changed'),
                          ('slots', 'slots_changed'), ('players', 'players_changed'),
                          ('queue', 'queue_changed'), ('phase', 'phase_changed')):
            if before.get(key) != after.get(key):
                events.append(Event(kind, {'before': before.get(key), 'after': after.get(key)}))
        if after.get('over') and not before.get('over'):
            events.append(Event('game_over', {'winner': after.get('winner'), 'won': after.get('won')}))
        if event_seq is not None:
            for event in getattr(self.game, 'events', ()):
                if event.get('seq', -1) >= event_seq:
                    events.append(Event('domain_event', deepcopy(event)))
        events.append(Event('command_completed', {'kind': command.kind}))
        return Transition(deepcopy(result), tuple(events), after)
