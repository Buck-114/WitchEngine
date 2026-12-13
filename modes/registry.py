"""Lazy headless factories; importing the registry never initializes a UI."""
from importlib import import_module

from .session import ModeSession

FACTORIES = {
    'classic': ('modes.classic.judge.game', 'MainGame'),
    'witch': ('modes.classic.judge.game', 'WitchGame'),
    'three_spread': ('modes.three_spread.judge.game', 'ThreeSpreadGame'),
    'tarot_race': ('modes.tarot_race.judge.game', 'TarotRaceGame'),
    'fate_battle': ('modes.fate_battle.judge.game', 'FateBattleGame'),
    'fool_journey': ('modes.fool_journey.judge.game', 'FoolJourneyGame'),
}


# 功能：延迟加载指定模式并创建游戏。
# 输入：模式名 kind 和构造参数 options。
# 输出：游戏实例；未知模式抛出 ValueError。
def create_game(kind, **options):
    try:
        module, name = FACTORIES[kind]
    except KeyError:
        raise ValueError(f'unknown mode: {kind}') from None
    if kind in ('classic', 'witch'):
        options.setdefault('n', 8)
    return getattr(import_module(module), name)(**options)


# 功能：创建指定模式的统一命令会话。
# 输入：模式名 kind 和游戏构造参数 options。
# 输出：包装新游戏实例的 ModeSession。
def create_session(kind, **options):
    return ModeSession(create_game(kind, **options))
