"""命运对战按住 Tab 的完整状态面板：局内和回放共用同一套画法。"""
import pygame

from game import metrics, style


# 作用：绘制含玩家生命、星辰、牌位和行动顺序的完整状态面板。
# 输入：surface 绘制目标、ui 布局缩放工具、width 宽度、height 高度、rows、queue_rows、current。
# 输出：无（返回 None）。
def draw_status_tab(surface, ui, width, height, rows, queue_rows,
                    current):
    veil = pygame.Surface((width, height), pygame.SRCALPHA)
    veil.fill((0, 0, 0, 150))
    surface.blit(veil, (0, 0))
    panel = pygame.Rect(0, 0, max(1, min(width - ui.px(metrics.LAYOUT['fate_tab.margin_x']), ui.px(metrics.LAYOUT['fate_tab.panel_w']))),
                        ui.px(metrics.LAYOUT['fate_tab.panel_pad'] + len(rows) * metrics.LAYOUT['fate_tab.row_step']))
    panel.center = (width // 2, height // 2)
    metrics.region(surface, panel, 'modes.fate_battle.pygame.tab..draw_status_tab.18', ('fate_tab.margin_x', 'fate_tab.panel_pad', 'fate_tab.panel_w', 'fate_tab.row_step'))
    style.draw_panel(surface, panel, radius=ui.px(16))
    title = ui.font(metrics.LAYOUT['fate_tab.draw_status_tab.font_26'], bold=True).render(
        "命运对战 · 状态", True, style.C_ACCENT)
    _layout_rect = surface.blit(title, title.get_rect(
        center=(panel.centerx, panel.y + ui.px(26))))
    metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.tab..draw_status_tab.21', ('fate_tab.draw_status_tab.font_26', 'fate_tab.margin_x', 'fate_tab.panel_pad', 'fate_tab.panel_w', 'fate_tab.row_step'))
    order = " › ".join(row["name"] + ("（淘汰）" if not row["alive"]
                                     else "")
                       for row in queue_rows)
    queue = ui.font(metrics.LAYOUT['fate_tab.draw_status_tab.font_15']).render(f"行动条：{order}", True,
                               style.C_TEXT_DIM)
    _layout_rect = surface.blit(queue, queue.get_rect(
        center=(panel.centerx, panel.y + ui.px(54))))
    metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.tab..draw_status_tab.28', ('fate_tab.draw_status_tab.font_15', 'fate_tab.margin_x', 'fate_tab.panel_pad', 'fate_tab.panel_w', 'fate_tab.row_step'))
    y = panel.y + ui.px(metrics.LAYOUT['fate_tab.rows_y'])
    for row in rows:
        active = row["index"] == current
        head = ui.font(metrics.LAYOUT['fate_tab.draw_status_tab.font_18'], bold=active).render(
            ("→ " if active else "   ") + row["name"],
            True, (110, 92, 96) if not row["alive"] else
            (style.C_ACCENT if row["human"] else style.C_TEXT))
        _layout_rect = surface.blit(head, (panel.x + ui.px(26), y))
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.tab..draw_status_tab.37', ('fate_tab.draw_status_tab.font_18', 'fate_tab.margin_x', 'fate_tab.panel_pad', 'fate_tab.panel_w', 'fate_tab.row_step', 'fate_tab.rows_y'))
        info = ui.font(metrics.LAYOUT['fate_tab.draw_status_tab.font_16']).render(
            f"HP {row['hp']}/{row['max_hp']} · 星辰 {row['dust']}"
            + (f" · 下次伤害 +{row['damage_bonus']}"
               if row["damage_bonus"] else "")
            + (f" · 免费窥视 {row['free_peeks']}"
               if row.get("free_peeks") else ""),
            True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(info, (panel.x + ui.px(metrics.LAYOUT['fate_tab.info_x']), y))
        metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.tab..draw_status_tab.45', ('fate_tab.draw_status_tab.font_16', 'fate_tab.info_x', 'fate_tab.margin_x', 'fate_tab.panel_pad', 'fate_tab.panel_w', 'fate_tab.row_step', 'fate_tab.rows_y'))
        for index, (value, upright) in enumerate(
                zip(row["slots"], row["upright"])):
            cell = pygame.Rect(panel.x + ui.px(metrics.LAYOUT['fate_tab.slots_x']) + index * ui.px(metrics.LAYOUT['fate_tab.slot_step']),
                               y - ui.px(2), ui.px(metrics.LAYOUT['fate_tab.slot_w']), ui.px(metrics.LAYOUT['fate_tab.slot_h']))
            metrics.region(surface, cell, 'modes.fate_battle.pygame.tab..draw_status_tab.50' + ':' + str(index), ('fate_tab.margin_x', 'fate_tab.panel_pad', 'fate_tab.panel_w', 'fate_tab.row_step', 'fate_tab.rows_y', 'fate_tab.slot_h', 'fate_tab.slot_step', 'fate_tab.slot_w', 'fate_tab.slots_x'))
            pygame.draw.rect(surface, (22, 14, 28), cell,
                             border_radius=ui.px(4))
            metrics.region(surface, cell, 'modes.fate_battle.pygame.tab..draw_status_tab.52' + ':' + str(index), ('fate_tab.margin_x', 'fate_tab.panel_pad', 'fate_tab.panel_w', 'fate_tab.row_step', 'fate_tab.rows_y', 'fate_tab.slot_h', 'fate_tab.slot_step', 'fate_tab.slot_w', 'fate_tab.slots_x'))
            pygame.draw.rect(surface, (84, 58, 36), cell, 1,
                             border_radius=ui.px(4))
            label = "—" if value is None \
                else f"{value:02d}{'正' if upright else '逆'}"
            colour = (style.C_TEXT_DIM if value is None else
                      (style.C_ACCENT if upright else style.C_DANGER))
            text = ui.font(metrics.LAYOUT['fate_tab.draw_status_tab.font_14'], bold=value is not None).render(
                label, True, colour)
            _layout_rect = surface.blit(text, text.get_rect(center=cell.center))
            metrics.region(surface, _layout_rect, 'modes.fate_battle.pygame.tab..draw_status_tab.60' + ':' + str(index), ('fate_tab.draw_status_tab.font_14', 'fate_tab.margin_x', 'fate_tab.panel_pad', 'fate_tab.panel_w', 'fate_tab.row_step', 'fate_tab.rows_y', 'fate_tab.slot_h', 'fate_tab.slot_step', 'fate_tab.slot_w', 'fate_tab.slots_x'))
        y += ui.px(metrics.LAYOUT['fate_tab.row_step'])
