"""Bounded, renderer-free evaluation using the same commands as the UI."""
from dataclasses import dataclass
from typing import Callable

from .protocol import Command
from .registry import create_session


# 功能：保存有界策略评测结果。
# 输入：命令数、结束标志和最终快照。
# 输出：不可变的 Evaluation 结果对象。
@dataclass(frozen=True)
class Evaluation:
    commands: int
    finished: bool
    snapshot: dict


# 功能：在命令上限内用公开快照驱动策略评测。
# 输入：模式 kind、策略 policy、命令上限和游戏构造参数。
# 输出：包含执行命令数、结束标志和最终快照的 Evaluation。
def evaluate(kind: str, policy: Callable[[dict], Command], *,
             max_commands=10000, **options):
    """Run a policy over detached public observations, never the hidden board.

    A policy must handle its mode's phases (including settle/placement and
    explicit tick commands for continuous simulations). The cap prevents a
    stalled agent from hanging a batch; unfinished is distinct from losing.
    """
    if not isinstance(max_commands, int) or max_commands < 0:
        raise ValueError('max_commands must be a nonnegative integer')
    session = create_session(kind, **options)
    state = session.snapshot()
    count = 0
    while count < max_commands and not state.get('over', False):
        command = policy(session.snapshot())
        state = session.dispatch(command).snapshot
        count += 1
    return Evaluation(count, bool(state.get('over', False)), state)
