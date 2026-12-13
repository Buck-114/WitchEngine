"""Debug-only navigation for UI tools and human-versus-agent games."""
import pygame

from game import metrics, style


OPTIONS = (
    ("layout", "界面调试"),
    ("debug_window", "调试窗口"),
    ("battle", "人机对战"),
)
BATTLE_MODES = (
    ("tarot_duel", "塔罗配对"),
    ("tarot_race", "塔罗竞速"),
    ("fate_battle", "命运对决"),
)


# 作用：提供界面调试工具和人机对战入口。
# 输入：无。
# 输出：DebugOptionsScene 对象。
class DebugOptionsScene:
    # 作用：初始化调试菜单页及返回目标。
    # 输入：page 初始页面；return_to_intro 是否直接返回主菜单。
    # 输出：无。
    def __init__(self, page="options", return_to_intro=False):
        self.page = page
        self.return_to_intro = bool(return_to_intro)
        self.selected = 0
        self._rects = {}

    # 作用：取得当前页显示的菜单项。
    # 输入：无。
    # 输出：菜单项元组列表。
    def _items(self):
        return OPTIONS if self.page == "options" else BATTLE_MODES + (("back", "返回"),)

    # 作用：处理键盘和鼠标菜单操作。
    # 输入：event，pygame 事件。
    # 输出：选中操作对应的动作；无动作时为 None。
    def handle_event(self, event):
        items = self._items()
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if self.page == "battle" and not self.return_to_intro:
                    self.page = "options"
                    self.selected = 2
                    return None
                return "back"
            if event.key in (pygame.K_UP, pygame.K_DOWN):
                delta = -1 if event.key == pygame.K_UP else 1
                self.selected = (self.selected + delta) % len(items)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return self._activate(items[self.selected][0])
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for index, (key, rect) in enumerate(self._rects.items()):
                if rect.collidepoint(event.pos):
                    self.selected = index
                    return self._activate(key)
        return None

    # 作用：执行指定菜单项并切换菜单页。
    # 输入：key，菜单项标识。
    # 输出：场景跳转动作；仅切换菜单时为 None。
    def _activate(self, key):
        if key == "battle":
            self.page = "battle"
            self.selected = 0
            return None
        if key == "back":
            if self.return_to_intro:
                return "back"
            self.page = "options"
            self.selected = 2
            return None
        if key in ("layout", "debug_window"):
            return key
        if key in {mode for mode, _ in BATTLE_MODES}:
            return ("battle_mode", key)
        return None

    # 作用：绘制当前调试菜单及其选中状态。
    # 输入：screen，目标画面。
    # 输出：无。
    def draw(self, screen):
        ui = metrics.for_screen(screen)
        style.draw_intro_bg(screen, ui.W, ui.H)
        title_text = "调试选项" if self.page == "options" else "人机对战"
        title = ui.font(38, bold=True).render(title_text, True, style.C_ACCENT)
        screen.blit(title, title.get_rect(center=(ui.W // 2, ui.px(150))))
        items = self._items()
        height, gap, width = ui.px(58), ui.px(14), ui.px(420)
        top = ui.px(270) - (len(items) * height + (len(items) - 1) * gap) // 2
        self._rects = {}
        for index, (key, label) in enumerate(items):
            rect = pygame.Rect(0, 0, width, height)
            rect.center = (ui.W // 2, top + index * (height + gap) + height // 2)
            self._rects[key] = rect
            style.draw_button(screen, rect, label, primary=index == self.selected,
                              text_size=ui.px(24))
