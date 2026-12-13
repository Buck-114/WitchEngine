"""固定 1440×900 UI 画布 + 拉伸背景的合成层。

问题：全屏 / 改窗口大小时，如果直接按窗口尺寸排版，UI 会因
``metrics`` 的缩放基准和真实窗口尺寸不一致而偏移。

做法：
- 所有场景仍然画在一张 **1440×900** 的 ``canvas`` 上（布局、点击坐标都不变）；
- 场景的背景（``style.draw_intro_bg`` / ``draw_table``）改为画在真实窗口上，
  并拉伸到整个窗口，于是全屏时黑边区域也被背景覆盖；
- 最后把 canvas 按 ``min(W/1440, H/900)`` 等比缩放、居中叠到窗口上；
- 鼠标坐标从窗口坐标反算回 canvas 坐标。

这样 UI 组件只等比缩放、不会错位，背景则铺满窗口。
"""
import pygame

UI_W, UI_H = 1440, 900
_active = None


# 作用：管理固定尺寸 UI 画布与真实窗口间的缩放和坐标转换。
# 输入：无。
# 输出：Presentation 合成层对象。
class Presentation:
    """一张 1440×900 的 UI 画布 + 一个真实窗口。"""

    # 作用：为窗口创建固定尺寸画布并初始化显示几何。
    # 输入：window，pygame 窗口 Surface。
    # 输出：无。
    def __init__(self, window):
        self.window = window
        self.canvas = pygame.Surface((UI_W, UI_H), pygame.SRCALPHA)
        self.scale = 1.0
        self.offset = (0, 0)
        self.content = (UI_W, UI_H)
        self.update()

    # 作用：根据窗口尺寸重算画布缩放比例和居中偏移。
    # 输入：无。
    # 输出：无。
    def update(self):
        width, height = self.window.get_size()
        self.scale = max(0.01, min(width / UI_W, height / UI_H))
        content_w = max(1, int(round(UI_W * self.scale)))
        content_h = max(1, int(round(UI_H * self.scale)))
        self.content = (content_w, content_h)
        self.offset = ((width - content_w) // 2,
                       (height - content_h) // 2)

    # 作用：将窗口坐标反算为 UI 画布坐标。
    # 输入：x、y，窗口坐标。
    # 输出：对应的画布坐标二元组。
    def to_canvas(self, x, y):
        return (int((x - self.offset[0]) / self.scale),
                int((y - self.offset[1]) / self.scale))

    # 作用：获取映射到 UI 画布的当前鼠标位置。
    # 输入：无。
    # 输出：画布坐标二元组。
    def mouse_pos(self):
        return self.to_canvas(*pygame.mouse.get_pos())

    # 作用：将鼠标事件的位置和相对位移换算为画布坐标。
    # 输入：event，pygame 鼠标事件。
    # 输出：已换算的原事件对象。
    def transform_event(self, event):
        if (event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN,
                           pygame.MOUSEBUTTONUP)
                and hasattr(event, "pos")):
            event.pos = self.to_canvas(*event.pos)
            if event.type == pygame.MOUSEMOTION and hasattr(event, "rel"):
                event.rel = (int(event.rel[0] / self.scale),
                             int(event.rel[1] / self.scale))
        return event

    # 作用：按当前缩放和偏移将 UI 画布合成到窗口。
    # 输入：无。
    # 输出：无。
    def present(self):
        self.update()
        if self.content == (UI_W, UI_H):
            self.window.blit(self.canvas, self.offset)
            return
        scaled = pygame.transform.smoothscale(self.canvas, self.content)
        self.window.blit(scaled, self.offset)


# 作用：设置当前活动的画布合成层。
# 输入：presentation，合成层实例或 None。
# 输出：无。
def activate(presentation):
    global _active
    _active = presentation


# 作用：关闭当前画布合成层。
# 输入：无。
# 输出：无。
def deactivate():
    global _active
    _active = None


# 作用：返回当前活动的画布合成层。
# 输入：无。
# 输出：Presentation 实例；未激活时为 None。
def active():
    return _active


# 作用：获取场景当前应绘制到的 Surface。
# 输入：无。
# 输出：活动画布或 pygame 当前显示 Surface。
def display_surface():
    if _active is not None:
        return _active.canvas
    return pygame.display.get_surface()


# 作用：获取当前鼠标位置，并在合成层激活时换算为画布坐标。
# 输入：无。
# 输出：鼠标坐标二元组。
def display_mouse_pos():
    if _active is not None:
        return _active.mouse_pos()
    return pygame.mouse.get_pos()
