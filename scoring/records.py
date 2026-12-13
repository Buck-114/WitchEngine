"""四个模式的最高分记录：本地 JSON（``%APPDATA%/WitchEngine/records.json``）。

测试可以把 ``records.PATH`` 指到临时文件。
"""
import json
import os
from pathlib import Path

from .formula import MODES

PATH = None      # 测试覆盖；None 表示用默认位置


# 作用：确定本地最高分文件路径。
# 输入：无。
# 输出：记录文件的 Path。
def _path():
    if PATH is not None:
        return Path(PATH)
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return Path(base) / "WitchEngine" / "records.json"


# 作用：读取并筛选所有模式的最高分记录。
# 输入：无。
# 输出：模式到记录字典的映射；文件无效时为空字典。
def _load():
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {mode: entry for mode, entry in data.items()
            if mode in MODES and isinstance(entry, dict)}


# 作用：将所有最高分记录写入本地 JSON 文件。
# 输入：data 模式到记录字典的映射。
# 输出：写入成功返回 True，发生文件错误返回 False。
def _save(data):
    path = _path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    except OSError:
        return False
    return True


# 作用：某个模式的最高分记录。
# 输入：mode single / full / witch_single / witch_full。
# 输出：记录字典；没有记录返回 None。
def best(mode):
    return _load().get(mode)


# 作用：记一局，分数更高才写。
# 输入：mode 模式；entry 记录（至少带 score）。
# 输出：是否刷新了纪录。
def record(mode, entry):
    if mode not in MODES:
        return False
    data = _load()
    old = data.get(mode)
    score = float(entry.get("score", 0.0))
    if old is not None and score <= float(old.get("score", 0.0)):
        return False
    data[mode] = dict(entry)
    return _save(data)
