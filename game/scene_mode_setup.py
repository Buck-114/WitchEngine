"""塔罗玩法开局设置：本地双人配对、塔罗竞速和命运对战共用一页。

（三牌阵没有设置页：主界面点进去就是固定 22 对 / 观察 3 秒。）

两个模式可调的项不一样：

- 塔罗竞速：卡牌对数、观察时间、对手 Player 难度（单机）；Witch 固定 D1；
- 命运对战：卡牌对数、观察时间、玩家数量（多人时用人机补满）、人机难度。

和经典模式的设置页一样：左右箭头可按住连调，ESC / 返回回到主菜单。
"""
import pygame
from game.presentation import display_surface, display_mouse_pos
from game import assets, metrics, style
from game.config import DIFFICULTY_NAMES, N_CHOICES, OBS_TIMES, REACTION_TIMES
from modes.tarot_race.agent.tier_catalog import RACE_AGENT_TIERS

L = metrics.LAYOUT
HOLD_DELAY = 0.32
HOLD_MIN = 0.03

MODE_INFO = {
    "tarot_duel": {
        "title": "塔罗配对-双人",
        "min_n": 2,
        "players": False,
    },
    "tarot_race": {
        "title": "塔罗竞速",
        "min_n": 8,
        "players": False,
    },
    "fate_battle": {
        "title": "命运对战",
        "min_n": 8,
        "players": True,
    },
}

DEFAULT_SETTINGS = {
    "tarot_duel": {"n": 12, "obs_time": 2.0, "pairing": "single",
                    "reaction": 3.0, "player_bot": 2, "witch_bot": 2,
                    "assist": False, "deck": assets.DECK_SIMPLE},
    "tarot_race": {"n": 12, "obs_time": 2.0, "players": 2,
                   "player_bot": 2, "assist": False},
    "fate_battle": {"n": 22, "obs_time": 2.0, "players": 2,
                    "bot": 2, "bots": [2, 2, 2], "assist": False},
}

PLAYER_CHOICES = (2, 3, 4)
# 命运人机难度：简单 / 普通 / 困难 / 地狱（对应它能用的 case 集合）。
BOT_TIERS = ("简单", "普通", "困难", "地狱")


# 功能：按玩法的最少对数过滤卡牌数量选项。
# 参数：mode MODE_INFO 中的玩法标识。
# 返回：允许选择的卡牌对数元组。
def n_choices(mode):
    info = MODE_INFO[mode]
    return tuple(value for value in N_CHOICES if value >= info["min_n"])


# 功能：管理双人配对、塔罗竞速或命运对战的开局设置。
# 参数：mode 有效玩法标识；config 可选历史设置；debug 是否开启调试选项。
# 返回：玩法设置场景实例。
class ModeSetupScene:
    """塔罗玩法的设置页。"""

    # 功能：合并并校验设置；不支持的玩法（包括默认 three_spread）报错。
    # 参数：mode tarot_duel / tarot_race / fate_battle；config 历史设置；debug 调试开关。
    # 返回：无。
    def __init__(self, mode="three_spread", config=None, debug=False):
        if mode not in MODE_INFO:
            raise ValueError(f"未知玩法：{mode}")
        self.mode = mode
        self.info = MODE_INFO[mode]
        self.debug = bool(debug)
        self.config = dict(DEFAULT_SETTINGS[mode])
        if config:
            for key, value in config.items():
                if key in self.config:
                    self.config[key] = value
            if mode == "tarot_race" and "bot" in config:
                self.config["player_bot"] = config.get(
                    "player_bot", config["bot"])
        self.n_options = n_choices(mode)
        if self.config["n"] not in self.n_options:
            self.config["n"] = self.n_options[-1]
        if self.config["obs_time"] not in OBS_TIMES:
            self.config["obs_time"] = 2.0
        if "players" in self.config and self.config["players"] not in PLAYER_CHOICES:
            self.config["players"] = 2
        if "bots" in self.config:
            bots = list(self.config["bots"])[:3]
            while len(bots) < 3:
                bots.append(2)
            self.config["bots"] = [max(0, min(len(BOT_TIERS) - 1, int(value)))
                                   for value in bots]
        if "player_bot" in self.config:
            tier_count = (len(RACE_AGENT_TIERS) if mode == "tarot_race"
                          else len(DIFFICULTY_NAMES) if mode == "tarot_duel"
                          else len(BOT_TIERS))
            self.config["player_bot"] = max(
                0, min(tier_count - 1, int(self.config["player_bot"])))
        if "witch_bot" in self.config:
            tier_count = len(DIFFICULTY_NAMES)
            self.config["witch_bot"] = max(
                0, min(tier_count - 1, int(self.config["witch_bot"])))
        if "bot" in self.config:
            self.config["bot"] = max(0, min(len(BOT_TIERS) - 1,
                                            int(self.config["bot"])))
        if "assist" in self.config:
            self.config["assist"] = bool(self.config["assist"])
        if "pairing" in self.config and self.config["pairing"] not in ("single", "full"):
            self.config["pairing"] = "single"
        if mode == "tarot_duel":
            deck = int(self.config.get("deck", assets.DECK_SIMPLE))
            self.config["deck"] = deck if deck in range(len(assets.DECK_LABELS)) else assets.DECK_SIMPLE
        if "reaction" in self.config and self.config["reaction"] not in REACTION_TIMES:
            self.config["reaction"] = 3.0
        self._hold = None

    # 功能：读取当前玩法专属的设置页布局。
    # 参数：无。
    # 返回：去掉玩法前缀的布局参数字典。
    def _layout(self):
        return metrics.setup_layout(self.mode)

    # ---------- 几何 ----------
    @property
    # 功能：判断当前是否开放 Agent 观战选项。
    # 参数：无。
    # 返回：调试模式是否开启。
    def _agent_watch_available(self):
        return self.debug

    # 功能：计算底部操作按钮的缩放矩形。
    # 参数：screen 目标画面；width、height 基准宽高；dx 相对水平中心的基准偏移。
    # 返回：按钮的 pygame.Rect。
    def _action_rect(self, screen, width, height, dx):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(width), ui.px(height))
        rect.center = (ui.W // 2 + ui.px(dx),
                       ui.px(self._layout()["settings.btn_y"]))
        return rect

    # 功能：按观战按钮是否显示计算开始按钮区域。
    # 参数：screen 目标画面。
    # 返回：开始按钮的 pygame.Rect。
    def _start_rect(self, screen):
        if self._agent_watch_available:
            return self._action_rect(screen, 180, 58, -245)
        return self._action_rect(
            screen, self._layout()["settings.start_w"],
            self._layout()["settings.start_h"],
            self._layout()["settings.start_dx"])

    # 功能：计算 Agent 观战按钮区域。
    # 参数：screen 目标画面。
    # 返回：观战按钮的 pygame.Rect。
    def _watch_rect(self, screen):
        return self._action_rect(screen, 210, 58, 0)

    # 功能：按观战按钮是否显示计算返回按钮区域。
    # 参数：screen 目标画面。
    # 返回：返回按钮的 pygame.Rect。
    def _back_rect(self, screen):
        if self._agent_watch_available:
            return self._action_rect(screen, 170, 52, 245)
        return self._action_rect(
            screen, self._layout()["settings.back_w"],
            self._layout()["settings.back_h"],
            self._layout()["settings.back_dx"])

    # ---------- 行数据 ----------
    # 功能：根据玩法、设置和调试状态生成当前选项行。
    # 参数：ui 当前尺寸换算工具。
    # 返回：含键名、标签、显示值、箭头启用状态和纵坐标的字典列表。
    def _rows(self, ui):
        y0 = ui.px(self._layout()["settings.row_start"])
        step = ui.px(self._layout()["settings.row_step"])
        rows = []
        n_index = self.n_options.index(self.config["n"])
        rows.append({
            "key": "n", "label": "卡牌对数",
            "value": f"{self.config['n']} 对",
            "minus_on": n_index > 0,
            "plus_on": n_index < len(self.n_options) - 1,
        })
        obs = self.config["obs_time"]
        index = OBS_TIMES.index(obs)
        rows.append({
            "key": "time", "label": "观察时间",
            "value": f"{obs:g} 秒",
            "minus_on": index > 0,
            "plus_on": index < len(OBS_TIMES) - 1,
        })
        if self.info["players"]:
            players = self.config["players"]
            index = PLAYER_CHOICES.index(players)
            rows.append({
                "key": "players", "label": "玩家数量",
                "value": f"{players} 人",
                "minus_on": index > 0,
                "plus_on": index < len(PLAYER_CHOICES) - 1,
            })
            if self._agent_watch_available:
                for index in range(players):
                    key = "bot" if index == 0 else f"bot{index - 1}"
                    tier = (self.config["bot"] if index == 0
                            else self.config["bots"][index - 1])
                    rows.append({
                        "key": key, "label": f"Agent {index + 1} 难度",
                        "value": BOT_TIERS[tier],
                        "minus_on": tier > 0,
                        "plus_on": tier < len(BOT_TIERS) - 1,
                    })
            else:
                for index in range(players - 1):
                    tier = self.config["bots"][index]
                    rows.append({
                        "key": f"bot{index}",
                        "label": f"人机{index + 1}难度",
                        "value": BOT_TIERS[tier],
                        "minus_on": tier > 0,
                        "plus_on": tier < len(BOT_TIERS) - 1,
                    })
        if self.mode == "tarot_duel":
            deck = self.config["deck"]
            rows.append({"key": "deck", "label": "牌面样式",
                         "value": assets.DECK_LABELS[deck],
                         "minus_on": True, "plus_on": True})
            rows.append({
                "key": "pairing", "label": "配对方式",
                "value": "单次配对" if self.config["pairing"] == "single" else "完全配对",
                "minus_on": True, "plus_on": True,
            })
            reaction = self.config["reaction"]
            reaction_options = REACTION_TIMES
            reaction_index = reaction_options.index(reaction)
            rows.append({"key": "reaction", "label": "反应时间",
                         "value": f"{reaction:g} 秒",
                         "minus_on": reaction_index > 0,
                         "plus_on": reaction_index < len(reaction_options) - 1})
        if "player_bot" in self.config:
            if self.mode == "tarot_race":
                labels = (("player_bot", "对手 Player 难度"),)
            else:
                labels = (("player_bot", "对手玩家难度"),
                          ("witch_bot", "对手魔女难度"))
            for key, label in labels:
                tier = self.config[key]
                choices = (RACE_AGENT_TIERS if self.mode == "tarot_race"
                           else DIFFICULTY_NAMES if self.mode == "tarot_duel"
                           else BOT_TIERS)
                rows.append({
                    "key": key, "label": label,
                    "value": choices[tier],
                    "minus_on": tier > 0,
                    "plus_on": tier < len(choices) - 1,
                })
        elif ("bot" in self.config and not self.info["players"]
              and not self._agent_watch_available):
            tier = self.config["bot"]
            rows.append({
                "key": "bot", "label": "人机难度",
                "value": BOT_TIERS[tier],
                "minus_on": tier > 0,
                "plus_on": tier < len(BOT_TIERS) - 1,
            })
        rows.append({
            "key": "assist", "label": "辅助记忆",
            "value": "开" if self.config.get("assist") else "关",
            "minus_on": True, "plus_on": True,
        })
        for index, row in enumerate(rows):
            row["y"] = y0 + index * step
        return rows

    # ---------- 事件 ----------
    # 功能：处理设置调整、长按释放和底部按钮操作。
    # 参数：event pygame 键盘或鼠标事件。
    # 返回：start、watch_agents 或 back；无场景动作时为 None。
    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self._hold = None
            return None
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "back"
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        screen = display_surface()
        if self._start_rect(screen).collidepoint(event.pos):
            return "start"
        if (self._agent_watch_available
                and self._watch_rect(screen).collidepoint(event.pos)):
            return "watch_agents"
        if self._back_rect(screen).collidepoint(event.pos):
            return "back"
        ui = metrics.for_screen(screen)
        cx = ui.W // 2
        for row in self._rows(ui):
            if (row["minus_on"]
                    and self._arrow_hit(cx, row, "minus", ui)
                    .collidepoint(event.pos)):
                self._start_hold(row["key"], -1)
                return None
            if (row["plus_on"]
                    and self._arrow_hit(cx, row, "plus", ui)
                    .collidepoint(event.pos)):
                self._start_hold(row["key"], +1)
                return None
        self._hold = None
        return None

    # 功能：计算选项行增减箭头的中心。
    # 参数：cx 画面水平中心；row 含 y 的行字典；side minus 或 plus；ui 尺寸工具。
    # 返回：(横坐标, 纵坐标) 像素元组。
    def _arrow_center(self, cx, row, side, ui):
        offset = (self._layout()["settings.minus_dx"] if side == "minus"
                  else self._layout()["settings.plus_dx"])
        return (cx + ui.px(offset), row["y"])

    # 功能：计算不小于箭头显示尺寸的点击区域。
    # 参数：cx 画面水平中心；row 选项行；side minus 或 plus；ui 尺寸工具。
    # 返回：箭头命中区域的 pygame.Rect。
    def _arrow_hit(self, cx, row, side, ui):
        size = ui.px(max(self._layout()["settings.tri_hit"], self._layout()["settings.arrow_size"]))
        rect = pygame.Rect(0, 0, size, size)
        rect.center = self._arrow_center(cx, row, side, ui)
        return rect

    # 功能：立即调整一次选项并开始长按重复计时。
    # 参数：key 选项键；delta 选项增减方向，通常为 -1 或 1。
    # 返回：无。
    def _start_hold(self, key, delta):
        self._adjust(key, delta)
        self._hold = [key, delta, 0.0, HOLD_DELAY]

    # 功能：按选项规则限制、循环或切换配置值。
    # 参数：key 选项键；delta 选项索引或难度增量。
    # 返回：无。
    def _adjust(self, key, delta):
        if key == "n":
            index = self.n_options.index(self.config["n"]) + delta
            index = max(0, min(len(self.n_options) - 1, index))
            self.config["n"] = self.n_options[index]
        elif key == "time":
            index = OBS_TIMES.index(self.config["obs_time"]) + delta
            index = max(0, min(len(OBS_TIMES) - 1, index))
            self.config["obs_time"] = OBS_TIMES[index]
        elif key == "players":
            index = PLAYER_CHOICES.index(self.config["players"]) + delta
            index = max(0, min(len(PLAYER_CHOICES) - 1, index))
            self.config["players"] = PLAYER_CHOICES[index]
        elif key == "deck":
            self.config[key] = (self.config[key] + delta) % len(assets.DECK_LABELS)
        elif key == "pairing":
            self.config[key] = "full" if self.config[key] == "single" else "single"
        elif key == "reaction":
            options = (1.0, 2.0, 3.0, 4.0, 5.0)
            index = max(0, min(len(options) - 1,
                               options.index(self.config[key]) + delta))
            self.config[key] = options[index]
        elif key in ("player_bot", "witch_bot") and key in self.config:
            tier = self.config[key] + delta
            choices = (RACE_AGENT_TIERS if self.mode == "tarot_race"
                       else DIFFICULTY_NAMES if self.mode == "tarot_duel"
                       else BOT_TIERS)
            self.config[key] = max(0, min(len(choices) - 1, tier))
        elif key == "bot":
            tier = self.config["bot"] + delta
            self.config["bot"] = max(0, min(len(BOT_TIERS) - 1, tier))
        elif key.startswith("bot"):
            index = int(key[3:])
            tier = self.config["bots"][index] + delta
            self.config["bots"][index] = max(
                0, min(len(BOT_TIERS) - 1, tier))
        elif key == "assist":
            self.config["assist"] = not self.config.get("assist")

    # 功能：推进长按计时并逐步加快重复调整。
    # 参数：dt 本帧经过的秒数。
    # 返回：无。
    def update(self, dt):
        if not self._hold:
            return
        self._hold[2] += dt
        if self._hold[2] >= self._hold[3]:
            self._adjust(self._hold[0], self._hold[1])
            self._hold[2] = 0.0
            self._hold[3] = max(HOLD_MIN, self._hold[3] * 0.82)

    # ---------- 绘制 ----------
    # 功能：绘制玩法设置选项及操作按钮，并登记玩法专属调试区域。
    # 参数：screen 目标画面。
    # 返回：无。
    def draw(self, screen):
        metrics.setup_region_mode(self.mode)
        ui = metrics.for_screen(screen)
        style.draw_intro_bg(screen, ui.W, ui.H)
        cx = ui.W // 2
        panel = pygame.Rect(0, 0, ui.px(self._layout()["settings.panel_w"]),
                            ui.px(self._layout()["settings.panel_h"]))
        panel.center = (cx, ui.px(self._layout()["settings.panel_y"]))
        metrics.region(screen, panel, 'game.scene_mode_setup.ModeSetupScene.draw.264', ('settings.panel_h', 'settings.panel_w', 'settings.panel_y'))
        style.draw_panel(screen, panel, radius=ui.px(18))

        title = ui.font(self._layout()['mode_setup.draw.font_52'], bold=True).render(
            self.info["title"], True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(cx, ui.px(self._layout()["settings.title_y"]))))
        metrics.region(screen, _layout_rect, 'game.scene_mode_setup.ModeSetupScene.draw.268', ('mode_setup.draw.font_52', 'settings.title_y'))
        label_font = ui.font(self._layout()['mode_setup.draw.font_26'], bold=True)
        label_left = cx + ui.px(self._layout()["settings.label_dx"])
        value_x = cx + ui.px(self._layout()["settings.value_dx"])
        mouse = display_mouse_pos()
        rows = self._rows(ui)
        for row in rows:
            label = label_font.render(row["label"], True, style.C_TEXT)
            _layout_rect = screen.blit(label, label.get_rect(
                midleft=(label_left, row["y"])))
            metrics.region(screen, _layout_rect, 'game.scene_mode_setup.ModeSetupScene.draw.283', ('mode_setup.draw.font_26', 'settings.label_dx', 'settings.row_start', 'settings.row_step'))
            value = label_font.render(row["value"], True, style.C_ACCENT)
            _layout_rect = screen.blit(value, value.get_rect(center=(value_x, row["y"])))
            metrics.region(screen, _layout_rect, 'game.scene_mode_setup.ModeSetupScene.draw.286', ('mode_setup.draw.font_26', 'settings.row_start', 'settings.row_step', 'settings.value_dx'))
            for side, enabled in (("minus", row["minus_on"]),
                                  ("plus", row["plus_on"])):
                if not enabled:
                    continue
                hit = self._arrow_hit(cx, row, side, ui)
                metrics.region(screen, hit, 'game.scene_mode_setup.ModeSetupScene.draw.292' + ':' + str(side), ('settings.minus_dx', 'settings.plus_dx', 'settings.row_start', 'settings.row_step', 'settings.tri_hit', 'settings.arrow_size'))
                style.draw_arrow_button(
                    screen, self._arrow_center(cx, row, side, ui), side,
                    hit.collidepoint(mouse), size=ui.px(self._layout()['settings.arrow_size']))

        metrics.region(screen, self._start_rect(screen), 'game.scene_mode_setup.ModeSetupScene.draw.305', ('mode_setup.draw.button_font', 'settings.btn_y', 'settings.start_dx', 'settings.start_h', 'settings.start_w'))
        style.draw_button(screen, self._start_rect(screen), "开始",
                          big=True, primary=True, text_size=ui.px(self._layout()['mode_setup.draw.button_font']))
        if self._agent_watch_available:
            metrics.region(
                screen, self._watch_rect(screen),
                'game.scene_mode_setup.ModeSetupScene.draw.agent_watch',
                ('mode_setup.draw.button_font', 'settings.btn_y'))
            style.draw_button(screen, self._watch_rect(screen), "Agent观战",
                              big=True, text_size=ui.px(self._layout()['mode_setup.draw.button_font']))
        metrics.region(screen, self._back_rect(screen), 'game.scene_mode_setup.ModeSetupScene.draw.307', ('mode_setup.draw.button_font', 'settings.back_dx', 'settings.back_h', 'settings.back_w', 'settings.btn_y'))
        style.draw_button(screen, self._back_rect(screen), "返回",
                          big=True, text_size=ui.px(self._layout()['mode_setup.draw.button_font']))
        metrics.setup_region_mode(None)
