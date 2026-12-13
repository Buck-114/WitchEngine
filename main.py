"""入口：魔女的游戏（pygame 前端，主游戏 = 单次配对）。

    python main.py              # 打开窗口
    python main.py --smoke-test # 无窗口跑一帧，检查素材与场景
"""
import ctypes
import os
import sys

# SDL 默认不显示输入法的候选框；联机昵称需要中文输入，初始化前打开。
# 注意环境变量名就是 hint 的名字（SDL_IME_SHOW_UI），不是宏名。
os.environ.setdefault("SDL_IME_SHOW_UI", "1")
os.environ.setdefault("SDL_IME_INTERNAL_EDITING", "0")

import pygame  # noqa: E402


# 作用：在 Windows 下声明进程 DPI 感知，避免系统位图缩放导致窗口和输入坐标偏移。
# 输入：无。
# 输出：无；须在 pygame 初始化或创建窗口前调用。
def _enable_dpi_awareness():
    if sys.platform != "win32":
        return
    try:
        # PROCESS_PER_MONITOR_DPI_AWARE = 2
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


# 作用：检查关键素材并初始化、绘制一帧以验证运行环境。
# 输入：无。
# 输出：无；素材缺失时以 SystemExit 终止。
def _smoke_test():
    required = [
        "images/icon.png",
        "cards/faces/simple/00.png",
        "cards/faces/tarot/blank.png",
        "cards/backs/simple.png",
        "vfx/arcane_loop.png",
    ]
    from game.paths import asset_path
    missing = [name for name in required
               if not os.path.exists(asset_path(*name.split("/")))]
    if missing:
        raise SystemExit("missing assets: " + ", ".join(missing))

    from game.app import App
    app = App()
    app._update(1 / 60)
    app._draw()
    pygame.display.flip()


# 作用：初始化 pygame 并启动游戏或执行冒烟测试。
# 输入：命令行参数取自 sys.argv。
# 输出：无；正常关闭后返回。
def main():
    _enable_dpi_awareness()
    pygame.init()
    if "--smoke-test" in sys.argv:
        _smoke_test()
        pygame.quit()
        return
    from game.app import App
    App(fullscreen="--fullscreen" in sys.argv).run()
    pygame.quit()


if __name__ == "__main__":
    main()
