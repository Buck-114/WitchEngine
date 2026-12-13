"""UI bridge: domain events select presentation cues, never game rules.

This module does not import pygame so adapters can be tested without a display.
Renderers decide durations and how to execute each cue.
"""
from dataclasses import dataclass

from .protocol import Command
from .session import ModeSession


# 功能：封装渲染器使用的动画提示。
# 输入：提示类型 kind 和数据 payload。
# 输出：不可变的 AnimationCue 对象。
@dataclass(frozen=True)
class AnimationCue:
    kind: str
    payload: dict


# 功能：将领域事件转换为动画提示。
# 输入：含事件序列的 transition。
# 输出：AnimationCue 元组，忽略无对应动画的事件。
def animation_cues(transition):
    cues = []
    for event in transition.events:
        kind = {
            'card_revealed': 'flip',
            'cards_removed': 'remove',
            'turn_changed': 'turn',
            'score_changed': 'score',
            'slots_changed': 'placement',
            'game_over': 'result',
        }.get(event.kind)
        if event.kind == 'pair_resolved' and not event.payload['matched']:
            kind = 'conceal'
        if kind:
            cues.append(AnimationCue(kind, dict(event.payload)))
    return tuple(cues)


# 功能：连接游戏命令会话与展示动画提示。
# 输入：游戏实例 game。
# 输出：持有最近转换及动画提示的展示适配器。
class ModePresenter:
    # 功能：建立游戏会话并清空展示状态。
    # 输入：游戏实例 game。
    # 输出：无返回值；初始化会话、最近转换和提示。
    def __init__(self, game):
        self.session = ModeSession(game)
        self.last_transition = None
        self.cues = ()

    # 功能：分发命令并更新最近转换及动画提示。
    # 输入：命令类型 kind 和参数 payload。
    # 输出：命令转换中的业务返回值。
    def call(self, kind, **payload):
        self.last_transition = self.session.dispatch(Command(kind, payload))
        self.cues = animation_cues(self.last_transition)
        return self.last_transition.value

    # 功能：查找当前提示中指定类型的首项。
    # 输入：动画提示类型 kind。
    # 输出：匹配的 AnimationCue；不存在时为 None。
    def cue(self, kind):
        return next((cue for cue in self.cues if cue.kind == kind), None)
