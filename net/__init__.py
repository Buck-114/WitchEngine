"""联机：公共 MQTT 中继 + 房间码 + 两侧的远程端口 + 两回合比赛规则。"""
from .match import (PROFILE_KEYS, RPS_CHOICES, RPS_NAMES, clean_profile,
                    compare_results, default_profile, merge_profiles,
                    rps_result)
from .ports import MirrorAgent, RemotePlayerPort, RemoteWitchPort
from .relay import LoopbackHub, Relay, new_room_code, normalize_code
from .session import NetSession

__all__ = [
    "LoopbackHub",
    "MirrorAgent",
    "NetSession",
    "PROFILE_KEYS",
    "RPS_CHOICES",
    "RPS_NAMES",
    "Relay",
    "RemotePlayerPort",
    "RemoteWitchPort",
    "clean_profile",
    "compare_results",
    "default_profile",
    "merge_profiles",
    "new_room_code",
    "normalize_code",
    "rps_result",
]
