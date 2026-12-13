"""UI 尺寸表 + 界面调试数据：所有画面里的位置 / 尺寸都集中在这里。

用法：

    u = metrics.Ui(W, H)          # 或 metrics.for_screen(screen)
    u.px(LAYOUT["game.grid_top"]) # 基准像素 -> 当前窗口像素
    u.font(28)                    # 基准字号 -> 缩放后的字体

界面调试（``game/debug_editor.py``）直接枚举 ``LAYOUT`` 的键：加一个新键就
自动出现在调试面板里，不用再改编辑器。
"""
import math
import re
from pathlib import Path

import pygame

from game.fonts import get_font

REF_W, REF_H = 1440, 900
MIN_SCALE, MAX_SCALE = 0.72, 1.6


# 作用：计算窗口相对于基准画布的缩放系数，并限制缩放范围。
# 参数：W、H 窗口宽高。
# 返回：缩放系数。
def scale_for(W, H):
    return max(MIN_SCALE, min(MAX_SCALE, min(W / REF_W, H / REF_H)))


# 作用：封装当前窗口的像素与字体缩放换算。
# 参数：无。
# 返回：Ui 缩放工具对象。
class Ui:
    """把基准像素 / 字号换算成当前窗口的像素 / 字体。"""

    # 作用：按窗口尺寸初始化 UI 缩放工具。
    # 参数：W、H 窗口宽高。
    # 返回：无。
    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.s = scale_for(W, H)

    # 功能：基准像素 -> 当前像素。
    # 参数：base 基准像素值。
    # 返回：缩放后的整数像素值。
    def px(self, base):
        return int(round(base * self.s))

    # 功能：基准字号 -> 字体。
    # 参数：base 基准字号；bold 是否加粗。
    # 返回：缩放后的 pygame 字体。
    def font(self, base, bold=False):
        return get_font(max(8, self.px(base)), bold)


# 功能：按当前画面取 Ui。
# 参数：screen pygame 画面。
# 返回：对应画面尺寸的 Ui 对象。
def for_screen(screen):
    W, H = screen.get_size()
    return Ui(W, H)


# === LAYOUT BEGIN（界面调试可调，Enter 写回本文件）===
LAYOUT = {
    "intro.title_y": 84,
    "intro.btn_w": 360,
    "intro.btn_h": 68,
    "intro.btn_gap": 92,
    "intro.btn_y": 480,
    "intro.wheel_x": 380,
    "intro.sub_x": 760,
    "intro.sub_w": 430,
    "intro.sub_h": 54,
    "intro.sub_gap": 14,
    "hint.x": 18,
    "hint.y": 15,
    "settings.title_y": 110,
    "settings.panel_w": 900,
    "settings.panel_h": 560,
    "settings.panel_y": 440,
    "settings.row_start": 224,
    "settings.row_step": 66,
    "settings.label_dx": -340,
    "settings.value_dx": 180,
    "settings.mult_dx": 390,
    "settings.total_dy": 240,
    "settings.minus_dx": 60,
    "settings.plus_dx": 300,
    "settings.tri_hit": 50,
    "settings.arrow_size": 44,
    "settings.start_w": 220,
    "settings.start_h": 58,
    "settings.start_dx": -140,
    "settings.back_w": 180,
    "settings.back_h": 52,
    "settings.back_dx": 140,
    "settings.btn_y": 778,
    "game.grid_top": 150,
    "game.card_gap": 10,
    "game.card_bottom": 30,
    "game.card_margin": 0.1,
    "game.card_scale": 1.0,
    "game.msg_y": 40,
    "game.info_pad": 14,
    "game.info_y": 8,
    "game.info_dy": 28,
    "game.panel_w": 600,
    "game.panel_h": 360,
    "game.title_dy": -110,
    "game.score_dy": -24,
    "game.sub_dy": 36,
    "game.btn_w": 180,
    "game.btn_h": 54,
    "game.btn_dx": 10,
    "game.btn_dy": 110,
    "witch.w": 90,
    "witch.dx": 0,
    "witch.dy": 100,
    "witch_art.w": 75,
    "witch_art.overhang": 22,
    "witch.grid_gap": 10,
    "witch.grid_keep": 70,
    "witch.bar_w": 360,
    "witch.bar_h": 10,
    "witch.bar_dy": 26,
    "pwd.panel_w": 480,
    "pwd.panel_h": 270,
    "pwd.box_w": 360,
    "pwd.box_h": 64,
    "pwd.box_dy": -22,
    "pwd.err_dy": 22,
    "pwd.btn_w": 136,
    "pwd.btn_h": 44,
    "pwd.btn_dx": 70,
    "pwd.btn_dy": 78,
    "pwd.title_dy": -84,
    "pwd.hint_dy": 116,
    "chat.x": 16,
    "chat.width": 350,
    "chat.input_h": 40,
    "chat.input_y": 859,
    "chat.row_y": 770,
    "chat.log_y": 760,
    "chat.log_step": 26,
    "chat.log_lines": 10,
    "chat.fade_after": 6,
    "chat.fade_time": 3,
    "chat.panel_y": 230,
    "chat.panel_h": 610,
    "chat.panel_pad": 14,
    "chat.emoji_w": 84,
    "chat.emoji_h": 32,
    "chat.emoji_cell_w": 76,
    "chat.emoji_cell_h": 34,
    "net.title_y": 112,
    "net.btn_w": 260,
    "net.btn_h": 58,
    "net.btn_gap": 22,
    "net.btn_y": 360,
    "net.nick_y": 240,
    "net.nick_w": 260,
    "net.nick_h": 50,
    "net.nick_dx": 0,
    "net.hint_y": 80,
    "net.status_y": 210,
    "net.dialog_w": 460,
    "net.dialog_h": 240,
    "net.field_w": 330,
    "net.field_h": 76,
    "net.field_dy": -8,
    "net.dialog_btn_w": 120,
    "net.dialog_btn_h": 42,
    "net.dialog_btn_dx": 74,
    "net.dialog_btn_dy": 34,
    "net.cancel_w": 160,
    "net.cancel_h": 46,
    "net.cancel_y": 120,
    "net.room_panel_y": 430,
    "net.params_h": 420,
    "net.rps_btn_w": 180,
    "net.rps_btn_h": 72,
    "net.rps_btn_gap": 28,
    "net.rps_btn_y": 380,
    "net.rps_info_y": 540,
    "net.result_row_step": 56,
    "net.code_length": 6,
    "room.btn_w": 256,
    "room.btn_h": 60,
    "room.btn_gap": 20,
    "room.btn_x": 0,
    "room.btn_y": 310,
    "room.invite_w": 560,
    "room.invite_h": 380,
    "games.panel_w": 1000,
    "games.panel_h": 520,
    "games.panel_y": 460,
    "games.row_start": 38,
    "games.row_step": 62,
    "games.row_w": 880,
    "spec.title_y": 46,
    "spec.info_y": 86,
    "spec.switch_y": 46,
    "spec.switch_w": 210,
    "spec.switch_h": 42,
    "stats.row_start": 300,
    "stats.row_step": 85,
    "stats.note_y": 670,
    "intro.debug_right": 180,
    "intro.debug_bottom": 40,
    "intro.debug_w": 160,
    "intro.debug_h": 28,
    "intro.title_font": 68,
    "intro.subtitle_font": 24,
    "intro.category_font": 28,
    "intro.item_font": 22,
    "intro.subheading_gap": 44,
    "intro.wheel_line_w": 220,
    "intro.wheel_line_dy": 52,
    "chat._input_lines.font_21": 21,
    "chat._input_metrics.font_21": 16,
    "chat.emoji_button.font_15": 15,
    "chat.emoji_picker.button_font": 17,
    "chat.input.font_18": 18,
    "chat.lines.font_20": 20,
    "chat.pinned.font_16": 18,
    "chat.pinned.font_18": 18,
    "classic.draw.font_24": 24,
    "classic.net_overlay.button_font": 22,
    "classic.net_overlay.font_15": 15,
    "classic.net_overlay.font_22": 22,
    "classic.net_overlay.font_38": 38,
    "classic.net_overlay.font_56": 56,
    "classic.online_overlay.button_font": 22,
    "classic.online_overlay.font_20": 20,
    "classic.online_overlay.font_38": 38,
    "classic.online_overlay.font_56": 56,
    "classic.overlay.button_font": 22,
    "classic.overlay.font_22": 22,
    "classic.overlay.font_40": 40,
    "classic.overlay.font_58": 58,
    "classic.topbar.font_16": 16,
    "classic.topbar.font_18": 18,
    "classic.topbar.font_20": 20,
    "classic.topbar.font_22": 22,
    "classic.topbar.font_28": 28,
    "classic_setup.draw.button_font": 28,
    "classic_setup.draw.font_16": 16,
    "classic_setup.draw.font_22": 22,
    "classic_setup.draw.font_26": 26,
    "classic_setup.draw.font_52": 52,
    "classic_setup.tip.font_15": 15,
    "classic_setup.tip.font_18": 18,
    "confirm.body_y": 102,
    "confirm.button_bottom": 48,
    "confirm.button_gap": 16,
    "confirm.button_h": 50,
    "confirm.button_w": 190,
    "confirm.draw.button_font": 21,
    "confirm.draw.font_18": 18,
    "confirm.draw.font_30": 30,
    "confirm.line_step": 26,
    "confirm.panel_h": 270,
    "confirm.panel_w": 560,
    "confirm.title_y": 52,
    "fate.action_bar.font_12": 12,
    "fate.action_bar.font_15": 15,
    "fate.message.font_18": 18,
    "fate.peek.font_40": 40,
    "fate.placement.font_15": 15,
    "fate.placement.font_16": 16,
    "fate.placement.font_19": 19,
    "fate.placement.font_26": 26,
    "fate.placement_height_pad": 200,
    "fate.placement_pad": 28,
    "fate.placement_top": 152,
    "fate.placement_width_pad": 56,
    "fate.queue_pad": 0,
    "fate.queue_row_h": 20,
    "fate.queue_w": 136,
    "fate.result.button_font": 20,
    "fate.result.font_14": 14,
    "fate.result.font_15": 15,
    "fate.result.font_17": 17,
    "fate.result.font_24": 24,
    "fate.result.font_36": 36,
    "fate.result_button_bottom": 54,
    "fate.result_button_gap": 24,
    "fate.result_button_h": 52,
    "fate.result_button_w": 180,
    "fate.result_h": 480,
    "fate.result_margin_x": 120,
    "fate.result_margin_y": 100,
    "fate.result_w": 760,
    "fate.skill_bottom": 62,
    "fate.skill_gap": 14,
    "fate.skill_h": 46,
    "fate.skill_w": 150,
    "fate.skills.font_17": 17,
    "fate.slot_dy": 16,
    "fate.slot_gap": 26,
    "fate.slot_h": 218,
    "fate.slot_w": 128,
    "fate.target.button_font": 18,
    "fate.target.font_26": 26,
    "fate.target_dy": 24,
    "fate.target_gap": 12,
    "fate.target_h": 52,
    "fate.target_panel_pad": 190,
    "fate.target_panel_w": 660,
    "fate.target_w": 560,
    "fate.toast.font_13": 13,
    "fate.toast.font_20": 20,
    "fate.topbar.font_15": 15,
    "fate_tab.draw_status_tab.font_14": 14,
    "fate_tab.draw_status_tab.font_15": 15,
    "fate_tab.draw_status_tab.font_16": 16,
    "fate_tab.draw_status_tab.font_18": 18,
    "fate_tab.draw_status_tab.font_26": 26,
    "fate_tab.info_x": 250,
    "fate_tab.margin_x": 120,
    "fate_tab.panel_pad": 150,
    "fate_tab.panel_w": 1000,
    "fate_tab.row_step": 66,
    "fate_tab.rows_y": 80,
    "fate_tab.slot_h": 24,
    "fate_tab.slot_step": 110,
    "fate_tab.slot_w": 96,
    "fate_tab.slots_x": 620,
    "journey.arena.font_15": 15,
    "journey.banner_h": 54,
    "journey.banner_w": 434,
    "journey.banner_y": 54,
    "journey.bar_label_w": 26,
    "journey.boss_bar.font_12": 12,
    "journey.boss_bar.font_16": 16,
    "journey.boss_h": 26,
    "journey.boss_margin": 56,
    "journey.boss_top": 26,
    "journey.cooldown_h": 6,
    "journey.cooldown_w": 60,
    "journey.cooldown_y": 94,
    "journey.countdown_h": 78,
    "journey.dust.font_10": 10,
    "journey.dust.font_13": 13,
    "journey.dust.font_30": 30,
    "journey.hp_h": 18,
    "journey.hp_mp.font_10": 10,
    "journey.hp_mp.font_11": 11,
    "journey.hp_mp.font_13": 13,
    "journey.hp_mp.font_22": 22,
    "journey.hp_y": 38,
    "journey.hud_pad": 16,
    "journey.hud_top": 16,
    "journey.key_h": 24,
    "journey.key_w": 40,
    "journey.keycap.font_15": 17,
    "journey.keys.font_12": 14,
    "journey.keys.font_14": 14,
    "journey.keys_row_step": 30,
    "journey.keys_rows_y": 32,
    "journey.keys_top": 610,
    "journey.level_banner.font_30": 30,
    "journey.mp_h": 14,
    "journey.mp_y": 66,
    "journey.overlay.font_15": 15,
    "journey.overlay.font_40": 40,
    "journey.panel_dy": 0,
    "journey.panel_h": 800,
    "journey.panel_inset": 4,
    "journey.parry_x": 34,
    "journey.spread_bottom": 100,
    "journey.spread_edge": 16,
    "journey.spread_gap": 10,
    "journey.spread_min_h": 120,
    "journey.spread_min_w": 88,
    "journey.spread_reserved": 104,
    "journey.spread_row.font_10": 10,
    "journey.spread_row.font_15": 15,
    "journey.spread_row.font_9": 9,
    "journey.spread_row_gap": 42,
    "journey.spread_top": 160,
    "journey.stats.font_12": 12,
    "journey.stats.font_13": 13,
    "journey.stats.font_15": 15,
    "journey.stats_row_step": 40,
    "journey.stats_rows_y": 34,
    "journey.stats_top": 254,
    "journey.status_overlay.font_14": 14,
    "journey.status_overlay.font_15": 15,
    "journey.status_overlay.font_18": 18,
    "journey.status_overlay.font_28": 28,
    "journey.status_y": 220,
    "journey.ult_x": 174,
    "journey.wasd.font_10": 12,
    "journey.wasd.font_11": 11,
    "journey.wasd.font_14": 16,
    "journey.wasd_bottom": 10,
    "journey.wasd_gap": 6,
    "journey.wasd_size": 40,
    "mode_setup.draw.button_font": 28,
    "mode_setup.draw.font_16": 16,
    "mode_setup.draw.font_17": 17,
    "mode_setup.draw.font_26": 26,
    "mode_setup.draw.font_52": 52,
    "mode_setup.min_row_step": 48,
    "mode_setup.note_gap": 64,
    "mode_setup.note_step": 26,
    "mode_setup.subtitle_y": 26,
    "network.choose.font_16": 16,
    "network.choose.font_20": 20,
    "network.choose.font_22": 22,
    "network.choose.font_52": 52,
    "network.code.font_14": 14,
    "network.code.font_16": 16,
    "network.code.font_36": 36,
    "network.dialog.button_font": 22,
    "network.dialog.font_18": 18,
    "network.dialog.font_26": 26,
    "network.dialog.font_34": 34,
    "network.draw.button_font": 24,
    "network.draw.font_16": 16,
    "network.draw.font_17": 17,
    "network.draw.font_18": 18,
    "network.draw.font_22": 22,
    "network.draw.font_24": 24,
    "network.draw.font_34": 34,
    "network.draw.font_52": 52,
    "network.draw.font_56": 56,
    "network.draw.font_64": 64,
    "network.draw_net_button.button_font": 22,
    "network.invite.button_font": 19,
    "network.invite.font_22": 22,
    "network.nick.font_14": 14,
    "network.nick.font_20": 20,
    "network.nick.font_22": 22,
    "network.params.font_18": 18,
    "network.params.font_21": 21,
    "network.params.font_23": 23,
    "network.params.font_48": 48,
    "network.party.button_font": 14,
    "network.party.font_13": 13,
    "network.party.font_14": 14,
    "network.party.font_15": 15,
    "network.party.font_17": 17,
    "network.party.font_28": 28,
    "network.party_invite.button_font": 19,
    "network.party_invite.font_22": 22,
    "network.picker.button_font": 20,
    "network.picker.font_14": 14,
    "network.picker.font_26": 26,
    "network.players.font_13": 13,
    "network.players.font_15": 15,
    "network.result.font_18": 18,
    "network.result.font_22": 22,
    "network.result.font_34": 34,
    "network.result.font_56": 56,
    "password.draw.button_font": 22,
    "password.draw.font_15": 15,
    "password.draw.font_20": 20,
    "password.draw.font_24": 24,
    "password.draw.font_28": 28,
    "race.board_top": 130,
    "race.draw.font_18": 18,
    "race.edge_card_step": 58,
    "race.edge_card_w": 96,
    "race.edge_top": 56,
    "race.edge_visible": 54,
    "race.fate.font_16": 16,
    "race.fate.font_18": 18,
    "race.fate.font_34": 34,
    "race.fate_card_dy": 8,
    "race.fate_card_w": 250,
    "race.fate_note_gap": 28,
    "race.fate_timer_gap": 54,
    "race.fate_title_gap": 38,
    "race.header.font_14": 14,
    "race.header.font_22": 22,
    "race.header.font_30": 30,
    "race.result.button_font": 20,
    "race.result.font_15": 15,
    "race.result.font_16": 16,
    "race.result.font_17": 17,
    "race.result.font_24": 24,
    "race.result.font_34": 34,
    "race.result.font_38": 38,
    "race.result_button_gap": 24,
    "race.result_button_h": 52,
    "race.result_button_w": 180,
    "race.result_h": 500,
    "race.result_margin_x": 120,
    "race.result_margin_y": 100,
    "race.result_w": 820,
    "race.tab.font_13": 13,
    "race.tab.font_17": 17,
    "race.tab.font_26": 26,
    "race.tab_h": 300,
    "race.tab_margin": 160,
    "race.tab_row_step": 54,
    "race.tab_slot_step": 120,
    "race.tab_w": 900,
    "race.turn.font_14": 14,
    "race.turn.font_20": 20,
    "replay.action_bar.font_12": 12,
    "replay.action_bar.font_15": 15,
    "replay.assist.font_14": 14,
    "replay.back_bottom": 74,
    "replay.banner.font_18": 18,
    "replay.banner_h": 36,
    "replay.banner_margin": 420,
    "replay.banner_min_w": 240,
    "replay.banner_y": 92,
    "replay.board_bottom": 90,
    "replay.board_top": 130,
    "replay.control_bottom": 56,
    "replay.control_gap": 10,
    "replay.control_h": 42,
    "replay.control_w": 130,
    "replay.draw.button_font": 22,
    "replay.draw.font_14": 14,
    "replay.draw.font_15": 15,
    "replay.draw.font_16": 16,
    "replay.draw.font_21": 21,
    "replay.draw.font_24": 24,
    "replay.draw.font_48": 48,
    "replay.header.font_15": 15,
    "replay.header.font_17": 17,
    "replay.header.font_28": 28,
    "replay.queue_row_h": 20,
    "replay.queue_w": 132,
    "replay.queue_y": 116,
    "replay.watch_h": 36,
    "replay.watch_right": 70,
    "replay.watch_w": 110,
    "spectate.draw.button_font": 22,
    "spectate.draw.font_15": 15,
    "spectate.draw.font_16": 16,
    "spectate.draw.font_22": 22,
    "spectate.draw.font_24": 24,
    "spectate.draw.font_26": 26,
    "spectate.draw.font_48": 48,
    "spectate.fate_board.font_12": 12,
    "spectate.fate_board.font_13": 13,
    "spectate.fate_board.font_15": 15,
    "spectate.fate_board.font_16": 16,
    "spectate.fate_board.font_19": 19,
    "spectate.fate_board.font_20": 20,
    "spectate.fate_board.font_22": 22,
    "spectate.fate_board.font_26": 26,
    "spectate.header.button_font": 17,
    "spectate.header.font_16": 16,
    "spectate.header.font_18": 18,
    "spectate.header.font_30": 30,
    "spectate.race_info.font_13": 13,
    "spectate.race_info.font_14": 14,
    "spectate.race_info.font_17": 17,
    "spectate.transition.font_18": 18,
    "spectate.transition.font_36": 36,
    "spread.board_top": 310,
    "spread.header.font_15": 15,
    "spread.header.font_16": 16,
    "spread.header.font_22": 22,
    "spread.header.font_40": 40,
    "spread.message.font_15": 15,
    "spread.message.font_24": 24,
    "spread.placement.font_17": 17,
    "spread.placement.font_20": 20,
    "spread.placement.font_30": 30,
    "spread.placement_dy": 20,
    "spread.placement_gap": 26,
    "spread.placement_h": 224,
    "spread.placement_w": 132,
    "spread.result.button_font": 20,
    "spread.result.font_15": 15,
    "spread.result.font_16": 16,
    "spread.result.font_18": 18,
    "spread.result.font_38": 38,
    "spread.result_button_bottom": 58,
    "spread.result_button_gap": 24,
    "spread.result_button_h": 52,
    "spread.result_button_w": 190,
    "spread.result_h": 620,
    "spread.result_margin_x": 100,
    "spread.result_margin_y": 80,
    "spread.result_w": 920,
    "spread.slot_gap": 24,
    "spread.slot_h": 170,
    "spread.slot_w": 100,
    "spread.slot_y": 92,
    "spread.slots.font_13": 13,
    "spread.slots.font_15": 15,
    "spread.slots.font_16": 16,
    "spread.slots.font_20": 20,
    "spread.tab.font_15": 15,
    "spread.tab.font_16": 16,
    "spread.tab.font_26": 26,
    "system_settings.draw.button_font": 24,
    "system_settings.draw.font_16": 16,
    "system_settings.draw.font_17": 17,
    "system_settings.draw.font_26": 26,
    "system_settings.draw.font_52": 52,
    "tutorial.draw.button_font": 28,
    "tutorial.draw.font_16": 16,
    "tutorial.draw.font_22": 22,
    "tutorial.draw.font_52": 52,
    "witch_scene._check_connection.font_20": 20,
    "witch_scene.draw.font_24": 24,
    "witch_scene.net_overlay.font_20": 20,
    "witch_scene.net_overlay.font_22": 22,
    "witch_scene.net_overlay.font_38": 38,
    "witch_scene.net_overlay.font_56": 56,
    "witch_scene.online_overlay.button_font": 22,
    "witch_scene.online_overlay.font_20": 20,
    "witch_scene.online_overlay.font_38": 38,
    "witch_scene.online_overlay.font_56": 56,
    "witch_scene.overlay.font_22": 22,
    "witch_scene.overlay.font_40": 40,
    "witch_scene.overlay.font_58": 58,
    "witch_scene.topbar.font_18": 18,
    "witch_scene.topbar.font_26": 26,
    "room.players.right": 24,
    "room.players.y": 230,
    "room.players.width": 300,
    "room.players.height": 610,
    "room.players.title_x": 14,
    "room.players.title_y": 10,
    "room.players.title_font": 21,
    "room.players.header_x": 0,
    "room.players.header_y": 50,
    "room.players.header_font": 17,
    "room.players.info_x": 0,
    "room.players.info_y": 84,
    "room.players.info_font": 17,
    "room.players.row_step": 26,
    "room.players.role_x": 22,
    "room.players.nick_x": 84,
    "room.players.status_x": 214,
    "room.players.column_gap": 6,
}
# === LAYOUT END ===

# Saved values in LAYOUT take precedence over newly introduced defaults.
from game.layout_defaults import (DEFAULT_LAYOUT, LABELS, BOUNDS,
                                 setup_layout_defaults)

for _key, _value in DEFAULT_LAYOUT.items():
    LAYOUT.setdefault(_key, _value)

DEFAULTS = dict(LAYOUT)

_region_surface = None
_regions = {}
_active_setup_mode = None


# 功能：指定后续调试区域采用的设置页布局前缀。
# 参数：mode 玩法标识；None 表示不转换布局键。
# 返回：无。
def setup_region_mode(mode=None):
    global _active_setup_mode
    _active_setup_mode = mode


# 功能：开始一帧的调试区域收集并清空旧记录。
# 参数：surface 目标画面；enabled 是否启用收集。
# 返回：无。
def begin_regions(surface, enabled=True):
    global _region_surface, _active_setup_mode
    _region_surface = surface if enabled else None
    _active_setup_mode = None
    _regions.clear()


# 功能：结束调试区域收集，保留本帧记录。
# 参数：无。
# 返回：无。
def end_regions():
    global _region_surface, _active_setup_mode
    _region_surface = None
    _active_setup_mode = None


# 功能：登记裁剪后可见的调试区域，并为重复标识编号。
# 参数：surface 画面；rect 区域；identity 标识；keys 布局键；label 可选名称。
# 返回：无。
def region(surface, rect, identity, keys, label=None):
    if surface is not _region_surface or surface is None:
        return
    if _active_setup_mode is not None:
        prefix = f"setup.{_active_setup_mode}."
        keys = tuple(prefix + key if prefix + key in LAYOUT else key
                     for key in keys)
    keys = tuple(dict.fromkeys(key for key in keys if key in LAYOUT))
    rect = pygame.Rect(rect).clip(surface.get_clip())
    if not keys or rect.w <= 0 or rect.h <= 0:
        return
    # Repeated rows/cards share a call site; retain every visible instance.
    base_identity = identity
    occurrence = 1
    while identity in _regions:
        occurrence += 1
        identity = f"{base_identity}#{occurrence}"
    _regions[identity] = {"id": identity, "rect": rect.copy(),
                          "keys": keys,
                          "label": label or PARAM_LABELS.get(keys[0], keys[0])}


# 功能：读取当前收集到的布局调试区域。
# 参数：无。
# 返回：包含标识、矩形、布局键和名称的区域字典列表。
def layout_regions():
    return list(_regions.values())


# 功能：补充布局默认值并更新参数元数据，保留已有布局值。
# 参数：defaults 默认值映射；labels 名称、bounds 范围、steps 步长映射，可省略。
# 返回：无。
def register_layout(defaults, labels=None, bounds=None, steps=None):
    for key, value in defaults.items():
        LAYOUT.setdefault(key, value)
        DEFAULTS.setdefault(key, value)
    PARAM_LABELS.update(labels or {})
    PARAM_BOUNDS.update(bounds or {})
    PARAM_STEPS.update(steps or {})


# 功能：提取指定玩法设置页的布局参数。
# 参数：mode 玩法标识。
# 返回：去掉 setup.<mode>. 前缀的布局字典。
def setup_layout(mode):
    prefix = f"setup.{mode}."
    return {key[len(prefix):]: value for key, value in LAYOUT.items()
            if key.startswith(prefix)}

# 每项的中文名（没写的直接用键名）。
PARAM_LABELS = {
    "intro.title_y": "标题纵向位置",
    "intro.btn_w": "分类条目宽",
    "intro.btn_h": "分类条目高",
    "intro.btn_gap": "分类滚轮间距",
    "intro.btn_y": "分类滚轮中心 Y",
    "intro.wheel_x": "分类滚轮中心 X",
    "intro.sub_x": "子项左边界 X",
    "intro.sub_w": "子项宽",
    "intro.sub_h": "子项高",
    "intro.sub_gap": "子项行距",
    "hint.x": "角落提示 X",
    "hint.y": "角落提示 Y",
    "settings.title_y": "标题纵向位置",
    "settings.panel_w": "面板宽",
    "settings.panel_h": "面板高",
    "settings.panel_y": "面板中心 Y",
    "settings.row_start": "首行位置",
    "settings.row_step": "行距",
    "settings.label_dx": "标签 X",
    "settings.value_dx": "数值 X",
    "settings.mult_dx": "倍率 X",
    "settings.total_dy": "总倍率偏移",
    "settings.minus_dx": "左箭头 X",
    "settings.plus_dx": "右箭头 X",
    "settings.tri_hit": "箭头命中大小",
    "settings.arrow_size": "箭头显示大小",
    "intro.debug_right": "调试开关右距",
    "intro.debug_bottom": "调试开关底距",
    "intro.debug_w": "调试开关宽",
    "intro.debug_h": "调试开关高",
    "intro.title_font": "标题字号",
    "intro.subtitle_font": "分类标题字号",
    "intro.category_font": "分类条目字号",
    "intro.item_font": "菜单子项字号",
    "intro.subheading_gap": "分类标题间距",
    "intro.wheel_line_w": "中心刻度宽",
    "intro.wheel_line_dy": "中心刻度偏移",
    "settings.start_w": "开始键宽",
    "settings.start_h": "开始键高",
    "settings.start_dx": "开始键 X",
    "settings.back_w": "返回键宽",
    "settings.back_h": "返回键高",
    "settings.back_dx": "返回键 X",
    "settings.btn_y": "按钮中心 Y",
    "game.grid_top": "牌阵顶部",
    "game.card_gap": "牌间距",
    "game.card_bottom": "牌阵底部留白",
    "game.card_margin": "牌阵边缘比例",
    "game.card_scale": "牌阵整体缩放",
    "game.msg_y": "顶部提示位置",
    "game.info_pad": "右侧文字边距",
    "game.info_y": "右侧首行 Y",
    "game.info_dy": "右侧行距",
    "game.panel_w": "结算面板宽",
    "game.panel_h": "结算面板高",
    "game.title_dy": "结算标题偏移",
    "game.score_dy": "得分偏移",
    "game.sub_dy": "说明偏移",
    "game.btn_w": "结算按钮宽",
    "game.btn_h": "结算按钮高",
    "game.btn_dx": "结算按钮间距",
    "game.btn_dy": "结算按钮偏移",
    "witch.w": "魔女宽度%",
    "witch.dx": "魔女左右",
    "witch.dy": "魔女上下",
    "witch_art.w": "魔女立绘宽%",
    "witch_art.overhang": "底部裁切%",
    "witch.grid_gap": "牌阵与魔女间距",
    "witch.grid_keep": "牌阵顶部保留",
    "witch.bar_w": "反应条宽",
    "witch.bar_h": "反应条高",
    "witch.bar_dy": "反应条 Y",
    "pwd.panel_w": "密码框宽",
    "pwd.panel_h": "密码框高",
    "pwd.box_w": "输入框宽",
    "pwd.box_h": "输入框高",
    "pwd.box_dy": "输入框偏移",
    "pwd.err_dy": "错误提示偏移",
    "pwd.btn_w": "按钮宽",
    "pwd.btn_h": "按钮高",
    "pwd.btn_dx": "按钮间距",
    "pwd.btn_dy": "按钮纵向偏移",
    "pwd.title_dy": "标题偏移",
    "pwd.hint_dy": "提示偏移",
    "chat.x": "聊天左边界",
    "chat.width": "聊天宽度",
    "chat.input_h": "输入框高",
    "chat.input_y": "输入框位置",
    "chat.row_y": "快捷按钮位置",
    "chat.log_y": "消息底部位置",
    "chat.log_step": "消息行距",
    "chat.log_lines": "消息条数",
    "chat.fade_after": "消息停留秒数",
    "chat.fade_time": "淡出秒数",
    "chat.panel_y": "大厅聊天面板位置",
    "chat.panel_h": "大厅聊天面板高",
    "chat.panel_pad": "大厅聊天内边距",
    "chat.emoji_w": "表情按钮宽",
    "chat.emoji_h": "表情按钮高",
    "chat.emoji_cell_w": "表情格宽",
    "chat.emoji_cell_h": "表情格高",
    "net.title_y": "标题位置",
    "net.btn_w": "菜单按钮宽",
    "net.btn_h": "菜单按钮高",
    "net.btn_gap": "按钮间距",
    "net.btn_y": "首个按钮位置",
    "net.nick_y": "昵称框位置",
    "net.nick_w": "昵称框宽",
    "net.nick_h": "昵称框高",
    "net.nick_dx": "昵称框偏移",
    "net.hint_y": "底部提示位置",
    "net.status_y": "状态文字位置",
    "net.dialog_w": "对话框宽",
    "net.dialog_h": "对话框高",
    "net.field_w": "输入框宽",
    "net.field_h": "输入框高",
    "net.field_dy": "输入框偏移",
    "net.dialog_btn_w": "对话框按钮宽",
    "net.dialog_btn_h": "对话框按钮高",
    "net.dialog_btn_dx": "对话框按钮间距",
    "net.dialog_btn_dy": "对话框按钮位置",
    "net.cancel_w": "取消按钮宽",
    "net.cancel_h": "取消按钮高",
    "net.cancel_y": "取消按钮位置",
    "net.room_panel_y": "房间面板位置",
    "net.params_h": "参数面板高",
    "net.rps_btn_w": "出拳按钮宽",
    "net.rps_btn_h": "出拳按钮高",
    "net.rps_btn_gap": "出拳按钮间距",
    "net.rps_btn_y": "出拳按钮位置",
    "net.rps_info_y": "出拳信息位置",
    "net.result_row_step": "结果行距",
    "net.code_length": "房间码位数",
    "room.btn_w": "房间按钮宽",
    "room.btn_h": "房间按钮高",
    "room.btn_gap": "房间按钮间距",
    "room.btn_x": "房间按钮左右",
    "room.btn_y": "房间按钮起始位置",
    "room.invite_w": "邀请面板宽",
    "room.invite_h": "邀请面板高",
    "games.panel_w": "对局面板宽",
    "games.panel_h": "对局面板高",
    "games.panel_y": "对局面板位置",
    "games.row_start": "对局首行偏移",
    "games.row_step": "对局行距",
    "games.row_w": "对局行宽",
    "spec.title_y": "观战标题位置",
    "spec.info_y": "观战信息位置",
    "spec.switch_y": "视角按钮位置",
    "spec.switch_w": "视角按钮宽",
    "spec.switch_h": "视角按钮高",
    "stats.row_start": "首行位置",
    "stats.row_step": "行距",
    "stats.note_y": "说明位置",
}

# 每项的步长（没写用 2）。
PARAM_STEPS = {
    "intro.btn_w": 4, "intro.btn_h": 2, "intro.btn_gap": 2,
    "intro.wheel_x": 4, "intro.sub_x": 4, "intro.sub_w": 4,
    "intro.sub_h": 2, "intro.sub_gap": 1,
    "settings.panel_w": 10, "settings.panel_h": 10,
    "settings.row_start": 4, "settings.row_step": 2,
    "settings.label_dx": 4, "settings.value_dx": 4,
    "settings.mult_dx": 4, "settings.total_dy": 4,
    "settings.minus_dx": 4, "settings.plus_dx": 4,
    "settings.start_w": 4, "settings.start_h": 2, "settings.start_dx": 4,
    "settings.back_w": 4, "settings.back_h": 2, "settings.back_dx": 4,
    "settings.btn_y": 4, "game.grid_top": 4, "game.msg_y": 2,
    "game.panel_w": 10, "game.panel_h": 10, "game.btn_w": 4,
    "game.btn_h": 2, "game.btn_dx": 1, "game.btn_dy": 2,
    "witch.w": 2, "witch.dx": 4, "witch.dy": 4, "witch_art.w": 2,
    "witch_art.overhang": 2, "witch.bar_w": 10, "witch.bar_h": 1,
    "witch.bar_dy": 2, "stats.row_start": 4, "stats.row_step": 2,
    "stats.note_y": 4,
    "chat.x": 4, "chat.width": 10, "chat.input_h": 2,
    "chat.input_y": 4, "chat.row_y": 4, "chat.btn_w": 4,
    "chat.log_step": 2, "chat.log_lines": 1,
    "chat.fade_after": 1, "chat.fade_time": 1,
    "net.title_y": 4, "net.btn_w": 4, "net.btn_h": 2,
    "net.btn_gap": 2, "net.btn_y": 4, "net.hint_y": 2, "net.status_y": 2,
    "net.nick_y": 4, "net.nick_w": 10, "net.nick_h": 2, "net.nick_dx": 4,
    "net.dialog_w": 10, "net.dialog_h": 10, "net.field_w": 10,
    "net.field_h": 2, "net.field_dy": 2,
    "net.dialog_btn_w": 4, "net.dialog_btn_h": 2,
    "net.dialog_btn_dx": 2, "net.dialog_btn_dy": 2,
    "net.cancel_w": 4, "net.cancel_h": 2, "net.cancel_y": 2,
    "net.room_panel_y": 4, "net.params_h": 10,
    "net.rps_btn_w": 4, "net.rps_btn_h": 2,
    "net.rps_btn_gap": 4, "net.rps_btn_y": 4, "net.rps_info_y": 4,
    "net.result_row_step": 4, "net.next_y": 4, "net.code_length": 1,
    "room.btn_w": 4, "room.btn_h": 2, "room.btn_gap": 2,
    "room.btn_x": 4, "room.btn_y": 4,
    "room.invite_w": 10, "room.invite_h": 10,
    "games.panel_w": 10, "games.panel_h": 10, "games.panel_y": 4,
    "games.row_start": 4, "games.row_step": 2, "games.row_w": 10,
    "spec.title_y": 2, "spec.info_y": 2, "spec.switch_y": 2,
    "spec.switch_w": 4, "spec.switch_h": 2,
}

# 每项的上下限（没写用 (-400, 2000)）。
PARAM_BOUNDS = {
    "intro.btn_w": (180, 600), "intro.btn_h": (36, 120),
    "intro.btn_gap": (20, 160), "intro.title_y": (20, 400),
    "intro.btn_y": (200, 700), "intro.wheel_x": (120, 900),
    "intro.sub_x": (500, 1200), "intro.sub_w": (240, 700),
    "intro.sub_h": (30, 100), "intro.sub_gap": (2, 40),
    "settings.panel_w": (500, 1200), "settings.panel_h": (240, 760),
    "settings.panel_y": (150, 760), "settings.row_start": (120, 520),
    "settings.row_step": (40, 120),
    "settings.tri_hit": (30, 90),
    "settings.arrow_size": (16, 120),
    "intro.title_font": (8, 120),
    "intro.subtitle_font": (8, 72),
    "intro.category_font": (8, 72),
    "intro.item_font": (8, 72),
    "settings.start_w": (120, 320), "settings.start_h": (36, 96),
    "settings.back_w": (100, 300), "settings.back_h": (32, 90),
    "settings.btn_y": (500, 880),
    "game.grid_top": (80, 300), "game.msg_y": (10, 160),
    "game.card_gap": (0, 40), "game.card_bottom": (0, 300),
    "game.card_margin": (0.0, 0.25), "game.card_scale": (0.25, 1.0),
    "game.info_pad": (4, 80), "game.info_y": (4, 80),
    "game.info_dy": (14, 60),
    "game.panel_w": (400, 1000), "game.panel_h": (240, 700),
    "game.btn_w": (110, 320), "game.btn_h": (32, 96),
    "game.btn_dx": (0, 80), "game.btn_dy": (10, 240),
    "witch.w": (30, 140), "witch.dx": (-400, 400), "witch.dy": (-200, 300),
    "witch_art.w": (30, 140), "witch_art.overhang": (0, 60),
    "witch.grid_gap": (0, 80), "witch.grid_keep": (0, 300),
    "witch.bar_w": (100, 800), "witch.bar_h": (4, 30),
    "witch.bar_dy": (0, 80),
    "stats.row_start": (150, 600), "stats.row_step": (40, 140),
    "stats.note_y": (400, 860),
    "chat.width": (200, 900), "chat.log_y": (300, 880),
    "chat.row_y": (400, 880), "chat.input_y": (500, 890),
    "room.btn_x": (-700, 700), "room.btn_y": (100, 800),
    "room.invite_w": (360, 900), "room.invite_h": (180, 600),
    "games.panel_w": (500, 1300), "games.panel_h": (240, 760),
    "games.panel_y": (150, 800), "games.row_w": (400, 1200),
}

PARAM_LABELS.update(LABELS)
PARAM_BOUNDS.update(BOUNDS)

_SETUP_MODES = ("classic", "witch", "net", "tarot_duel", "tarot_race", "fate_battle")
_SETUP_PREFIXES = ("settings.", "classic_setup.draw.", "mode_setup.draw.")
_SETUP_KEYS = tuple(key for key in LAYOUT
                    if key.startswith(_SETUP_PREFIXES))
_SETUP_NAMES = {"classic": "经典", "witch": "魔女", "net": "联机",
                "tarot_duel": "塔罗双人", "tarot_race": "塔罗竞速",
                "fate_battle": "命运对战"}
register_layout(
    setup_layout_defaults(LAYOUT, _SETUP_MODES),
    {f"setup.{mode}.{key}": f"{_SETUP_NAMES[mode]}设置 · {PARAM_LABELS.get(key, key)}"
     for mode in _SETUP_MODES for key in _SETUP_KEYS},
    {f"setup.{mode}.{key}": PARAM_BOUNDS[key] for mode in _SETUP_MODES
     for key in _SETUP_KEYS if key in PARAM_BOUNDS},
    {f"setup.{mode}.{key}": PARAM_STEPS[key] for mode in _SETUP_MODES
     for key in _SETUP_KEYS if key in PARAM_STEPS},
)

# 调试面板：按场景分页，页名用具体场景名。
_RPS_KEYS = tuple(key for key in LAYOUT if key.startswith("net.rps_"))
_RESULT_KEYS = (
    "net.room_panel_y", "net.params_h", "net.result_row_step",
    "net.cancel_w", "net.cancel_h", "net.cancel_y",
)
_LOBBY_CHAT_KEYS = (
    "chat.x", "chat.width", "chat.input_h", "chat.panel_y",
    "chat.panel_h", "chat.panel_pad", "chat.emoji_w", "chat.emoji_h",
    "chat.emoji_cell_w", "chat.emoji_cell_h",
)
_GAME_CHAT_KEYS = (
    "chat.input_y", "chat.row_y", "chat.log_y", "chat.log_step",
    "chat.log_lines", "chat.fade_after", "chat.fade_time",
)
_PAGE_DEFS = (
    ("开始页", ("intro.", "hint."), ()),
    ("联机大厅", ("net.", "network."), ()),
    ("划拳页", (), _RPS_KEYS),
    ("比赛结果页", (), _RESULT_KEYS),
    ("多人房间", ("room.",), ()),
    ("大厅聊天", (), _LOBBY_CHAT_KEYS),
    ("窗口设置", ("settings.", "system_settings."), ()),
    ("经典设置", ("setup.classic.",), ()),
    ("魔女设置", ("setup.witch.",), ()),
    ("联机设置", ("setup.net.",), ()),
    ("塔罗双人设置", ("setup.tarot_duel.",), ()),
    ("塔罗竞速设置", ("setup.tarot_race.",), ()),
    ("命运对战设置", ("setup.fate_battle.",), ()), 
    ("经典对局", ("game.", "classic."), ()),
    ("魔女对局", ("witch.", "witch_art.", "witch_scene."), ()),
    ("对局列表", ("games.",), ()),
    ("观战页", ("spec.", "spectate."), ()),
    ("对局内聊天", (), _GAME_CHAT_KEYS),
    ("统计页", ("stats.",), ()),
    ("密码框", ("pwd.", "password."), ()),
    ("退出确认", ("confirm.",), ()),
    ("玩法设置", ("mode_setup.",), ()),
    ("愚者之旅", ("journey.",), ()),
    ("塔罗竞速", ("race.",), ()),
    ("命运对决", ("fate.", "fate_tab."), ()),
    ("三牌阵", ("spread.",), ()),
    ("回放", ("replay.",), ()),
    ("教程", ("tutorial.",), ()),
)


# 功能：按场景把 LAYOUT 的键分组。
# 参数：无。
# 返回：[(页名, [键, ...]), ...]。
def editor_pages():
    explicit = set()
    for _title, _prefixes, keys in _PAGE_DEFS:
        explicit.update(keys)
    assigned = set()
    pages = []
    for title, prefixes, keys in _PAGE_DEFS:
        page_keys = [key for key in keys if key in LAYOUT]
        for key in LAYOUT:
            if key in assigned or key in explicit:
                continue
            if any(key.startswith(prefix) for prefix in prefixes):
                page_keys.append(key)
        assigned.update(page_keys)
        pages.append((title, page_keys))
    leftovers = [key for key in LAYOUT if key not in assigned]
    if leftovers:
        pages.append(("其它", leftovers))
    return pages


# 功能：读取布局参数的调整步长，未配置时按默认值类型推定。
# 参数：key 布局参数键。
# 返回：数值步长。
def param_step(key):
    default = 0.01 if isinstance(DEFAULTS[key], float) else 2
    return PARAM_STEPS.get(key, default)


# 功能：读取布局参数的取值边界，未配置时按名称推定。
# 参数：key 布局参数键。
# 返回：(下限, 上限) 元组。
def param_bounds(key):
    if key in PARAM_BOUNDS:
        return PARAM_BOUNDS[key]
    name = key.rsplit(".", 1)[-1]
    if name.endswith(("_w", "_h", "_width", "_height", "_font", "_size")):
        return (1, 2000)
    return (-400, 2000)


# 功能：检查数值有限性并按边界、默认类型写入布局参数。
# 参数：key 布局参数键；value 可转换为浮点数的新值。
# 返回：无。
def set_value(key, value):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("Value must be finite")
    low, high = param_bounds(key)
    value = max(low, min(high, value))
    LAYOUT[key] = (round(value, 4) if isinstance(DEFAULTS[key], float)
                   else int(round(value)))


# 功能：在当前布局值上增加偏移并限制到合法范围。
# 参数：key 布局参数键；delta 数值增量。
# 返回：无。
def adjust(key, delta):
    set_value(key, LAYOUT[key] + delta)


# 功能：恢复指定调试页内所有布局参数的默认值。
# 参数：title 调试页名称；未匹配时不修改。
# 返回：无。
def reset_page(title):
    for page_title, keys in editor_pages():
        if page_title == title:
            for key in keys:
                LAYOUT[key] = DEFAULTS[key]


# 功能：恢复全部布局参数的默认值。
# 参数：无。
# 返回：无。
def reset_all():
    LAYOUT.update(DEFAULTS)


# 功能：把当前 LAYOUT 写回本文件的 LAYOUT 块。
# 参数：无。
# 返回：(是否成功, 提示)。
def save_layout():
    path = Path(__file__)
    lines = ["# === LAYOUT BEGIN（界面调试可调，Enter 写回本文件）===",
             "LAYOUT = {"]
    for key, value in LAYOUT.items():
        lines.append(f'    "{key}": {value},')
    lines += ["}", "# === LAYOUT END ==="]
    try:
        source = path.read_text(encoding="utf-8")
        new_source, count = re.subn(
            r"# === LAYOUT BEGIN.*?# === LAYOUT END ===",
            "\n".join(lines), source, count=1, flags=re.S)
        if count != 1:
            return False, "找不到 LAYOUT 标记"
        path.write_text(new_source, encoding="utf-8")
    except OSError as error:
        return False, f"写入失败：{error.strerror or error}"
    return True, "已写回 game/metrics.py"
