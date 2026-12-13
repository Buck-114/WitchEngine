# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置。

    python -m pip install pyinstaller paho-mqtt
    python -m PyInstaller --noconfirm witch.spec

产出 ``dist/WitchEngine.exe``（单文件、无控制台窗口）。素材从
``game/assets`` 原样打进去；``paho-mqtt`` 是纯 Python 的联机依赖，
``net/relay.py`` 里是延迟导入，静态分析看不到，所以用 ``hiddenimports``
显式带上。

体积参考：不带 paho / tkinter 大约 40~60 MB（pygame 的 SDL 和素材占大头）。
"""
from pathlib import Path

ROOT = Path(SPECPATH)

a = Analysis(
    ['main.py'],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[(str(ROOT / 'game' / 'assets'), 'game/assets')],
    hiddenimports=['paho.mqtt.client'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter', 'debug', 'tests', 'tools', 'bench', 'endgame_bench',
        'fit_minimax', 'fit_single', 'fit_score', 'numpy',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='WitchEngine',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)
