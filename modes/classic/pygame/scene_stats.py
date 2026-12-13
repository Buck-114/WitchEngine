"""数据统计：四个模式各自的最高分（经典 / 魔女 × 单次 / 完全）。"""
import pygame
from game.presentation import display_surface
from game import metrics, style
from scoring import records

L = metrics.LAYOUT

ROWS = (
    ("single", "经典模式 · 单次配对"),
    ("full", "经典模式 · 完全配对"),
    ("witch_single", "魔女模式 · 单次配对"),
    ("witch_full", "魔女模式 · 完全配对"),
)


# 作用：把一条记录压成一行说明。
# 输入：entry 最高分记录字典或空值。
# 输出：记录说明；无记录时为“暂无记录”。
def _detail(entry):
    if not entry:
        return "暂无记录"
    if "steps" in entry:
        return (f"{entry['n']} 对 · 观察 {entry['t']:g} 秒 · "
                f"难度 {entry['diff_name']} · {entry['steps']} 步")
    return (f"{entry['n']} 对 · 反应 {entry['t']:g} 秒 · "
            f"玩家 {entry['diff_name']} · 对手 {entry['turns']} 回合")


# 作用：统计页：四行最高分 + 说明。
# 输入：无。
# 输出：StatsScene 实例。
class StatsScene:
    """统计页：四行最高分 + 说明。"""

    # 作用：读入四条记录。
    # 输入：无。
    # 输出：无。
    def __init__(self):
        self.entries = {mode: records.best(mode) for mode, _ in ROWS}

    # 作用：返回按钮。
    # 输入：screen 画布
    # 输出：返回按钮矩形。
    def _back_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(L["settings.back_w"]),
                           ui.px(L["settings.back_h"]))
        rect.center = (ui.W // 2, ui.px(L["settings.btn_y"]))
        return rect

    # 作用：处理点击。
    # 输入：event pygame 事件
    # 输出：'back' / None。
    def handle_event(self, event):
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        screen = display_surface()
        if self._back_rect(screen).collidepoint(event.pos):
            return "back"
        return None

    # 作用：画整个页面。
    # 输入：screen 画布
    # 输出：无。
    def draw(self, screen):
        ui = metrics.for_screen(screen)
        style.draw_intro_bg(screen, ui.W, ui.H)
        cx = ui.W // 2

        panel = pygame.Rect(0, 0, ui.px(L["settings.panel_w"]),
                            ui.px(L["settings.panel_h"]))
        panel.center = (cx, ui.px(L["settings.panel_y"]))
        style.draw_panel(screen, panel, radius=ui.px(18))

        title = ui.font(52, bold=True).render(
            "数据统计", True, style.C_ACCENT)
        screen.blit(title, title.get_rect(
            center=(cx, ui.px(L["settings.title_y"]))))

        label_left = cx + ui.px(L["settings.label_dx"])
        value_x = cx + ui.px(L["settings.value_dx"])
        label_font = ui.font(24, bold=True)
        value_font = ui.font(32, bold=True)
        detail_font = ui.font(15)

        for index, (mode, label) in enumerate(ROWS):
            y = ui.px(L["stats.row_start"]) + ui.px(index
                                                   * L["stats.row_step"])
            text = label_font.render(label, True, style.C_TEXT)
            screen.blit(text, text.get_rect(midleft=(label_left, y)))
            entry = self.entries[mode]
            value = f"{entry['score']:,.0f}" if entry else "--"
            colour = style.C_ACCENT if entry else style.C_TEXT_DIM
            rendered = value_font.render(value, True, colour)
            screen.blit(rendered, rendered.get_rect(center=(value_x, y)))
            detail = detail_font.render(_detail(entry), True,
                                        style.C_TEXT_DIM)
            screen.blit(detail, detail.get_rect(
                midleft=(label_left, y + ui.px(22))))

        note = ui.font(15).render(
            "每个模式单独记录最高分", True, style.C_TEXT_DIM)
        screen.blit(note, note.get_rect(
            center=(cx, ui.px(L["stats.note_y"]))))

        style.draw_button(screen, self._back_rect(screen), "返回",
                          big=True, text_size=ui.px(28))
        esc = ui.font(16).render("ESC 返回", True, style.C_TEXT_DIM)
        screen.blit(esc, esc.get_rect(
            bottomleft=(ui.px(L["hint.x"]), ui.H - ui.px(L["hint.y"]))))
