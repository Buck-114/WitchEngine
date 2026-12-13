"""牌面素材：各牌组牌面 / 空白牌面，以及独立的牌背。

目录约定：
- ``cards/faces/<牌面类型>/``：牌面 ``00.png..21.png`` 与 ``blank.png``；
- ``cards/backs/``：玩家牌背；目前只有 ``simple.png``。
"""
import pygame

from game.paths import asset_path

_cache = {}

CARDS_DIR = "cards"
DECK_SIMPLE, DECK_TAROT = 0, 1
DECK_LABELS = ("简化牌组", "塔罗牌组")
_DECK_FOLDERS = {
    DECK_SIMPLE: "faces/simple",
    DECK_TAROT: "faces/tarot",
}

BACK_SIMPLE = 0
BACK_LABELS = ("简化牌背",)
_BACK_FILES = {BACK_SIMPLE: "simple.png"}


# 作用：判断牌组是否使用塔罗牌面编号。
# 输入：deck，牌组下标。
# 输出：是则为 True，否则为 False。
def uses_arcana_numbers(deck):
    return deck in (DECK_TAROT,)

MAGIC_DIR = "vfx"
MAGIC_FRAMES = {"appear": 12, "loop": 16, "vanish": 9}

# 各牌组“数字区域”占比 (x0, y0, x1, y1)；用于把数字抹成底色。
_NUM_BOX = {
    "faces/tarot": (0.38, 0.055, 0.62, 0.135),
}


# 作用：加载图片、缩放至目标尺寸并缓存结果。
# 输入：path，图片路径；size，目标宽高。
# 输出：缩放后的 Surface；加载失败时为 None。
def _load_scaled(path, size):
    key = (path, size)
    if key in _cache:
        return _cache[key]
    try:
        img = pygame.image.load(path).convert_alpha()
        _cache[key] = pygame.transform.scale(img, size)
    except Exception:
        _cache[key] = None
    return _cache[key]


# 作用：读取指定牌组中的牌面素材。
# 输入：deck，牌组下标；name，素材文件名；size，目标宽高。
# 输出：牌面 Surface；加载失败时为 None。
def _deck_surface(deck, name, size):
    folder = _DECK_FOLDERS.get(deck, "faces/simple")
    return _load_scaled(asset_path(CARDS_DIR, folder, name), size)


# 作用：取得指定牌值的正面素材，缺失时回退到塔罗牌组。
# 输入：deck，牌组下标；val，牌值；size，目标宽高。
# 输出：牌面 Surface；所有候选素材均缺失时为 None。
def get_front_surface(deck, val, size):
    name = f"{(val - 1) % 22:02d}.png"
    img = _deck_surface(deck, name, size)
    if img is None and deck != DECK_SIMPLE:
        img = _deck_surface(DECK_TAROT, name, size)
    return img


# 作用：取得指定牌背素材，牌背选择独立于牌面类型。
# 输入：back，牌背下标；size，目标宽高。
# 输出：牌背 Surface；加载失败时为 None。
def get_back_surface(back, size):
    name = _BACK_FILES.get(back, "simple.png")
    return _load_scaled(asset_path(CARDS_DIR, "backs", name), size)


# 作用：读取指定魔法阵动画的全部帧并缓存。
# 输入：kind，动画类型（appear、loop 或 vanish）。
# 输出：Surface 帧列表；素材缺失或类型无效时为空列表。
def get_magic_frames(kind):
    key = ("magic", kind)
    if key in _cache:
        return _cache[key]
    frames = []
    try:
        sheet = pygame.image.load(
            asset_path(MAGIC_DIR, f"arcane_{kind}.png")).convert_alpha()
        for index in range(MAGIC_FRAMES[kind]):
            frames.append(sheet.subsurface(
                pygame.Rect(index * 96, 0, 96, 96)).copy())
    except Exception:
        frames = []
    _cache[key] = frames
    return frames


# 作用：以相邻底色覆盖牌面数字区域。
# 输入：img，原牌面 Surface；deck，牌组下标。
# 输出：移除数字后的副本；无区域配置时返回原 Surface。
def _erase_number(img, deck):
    folder = _DECK_FOLDERS.get(deck, "faces/simple")
    box = _NUM_BOX.get(folder)
    if not box:
        return img
    out = img.copy()
    w, h = out.get_size()
    x0, y0 = int(w * box[0]), int(h * box[1])
    x1, y1 = int(w * box[2]), int(h * box[3])
    for y in range(y0, min(h, y1)):
        colour = out.get_at((max(0, x0 - 3), y))
        pygame.draw.line(out, colour, (x0, y), (x1 - 1, y))
    return out


# 作用：取得指定牌的无数字牌面，用于数字淡出效果。
# 输入：deck，牌组下标；val，牌值；size，目标宽高。
# 输出：无数字牌面 Surface；素材缺失时为 None。
def get_blank_surface(deck, val, size):
    key = ("blank", deck, val, size)
    if key in _cache:
        return _cache[key]
    img = _deck_surface(deck, "blank.png", size)
    if img is None:
        front = get_front_surface(deck, val, size)
        if front is None:
            _cache[key] = None
            return None
        img = _erase_number(front, deck)
    _cache[key] = img
    return img
