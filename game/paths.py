"""定位源码及打包运行时使用的资源目录。"""
import os
import sys
from pathlib import Path


# 作用：定位源码或 PyInstaller 运行时的项目根目录。
# 输入：无。
# 输出：项目根目录绝对路径。
def _base_dir():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return str(Path(__file__).resolve().parents[1])


BASE_DIR = _base_dir()
ASSETS_DIR = os.path.join(BASE_DIR, "game", "assets")


# 作用：拼接素材根目录下的资源路径。
# 输入：parts，相对素材目录的路径片段。
# 输出：资源绝对路径。
def asset_path(*parts):
    return os.path.join(ASSETS_DIR, *parts)
