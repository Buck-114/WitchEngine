"""开局设置：经典模式（玩家）与魔女模式（人类当魔女）共用。

经典：配对方式、卡牌对数、观察时间、计时方式、牌面样式、游戏难度（魔女档位）。
魔女：配对方式、卡牌对数、反应时间、牌面样式、玩家难度（AI 玩家档位）。

右侧一列显示这一项对计分倍率的影响（只有 n / 时间 / 难度参与计分）。
"""
import pygame
from game.presentation import display_surface, display_mouse_pos
from game import assets, metrics, style
from game.config import (DIFFICULTY_NAMES, NET_REACTION_TIMES, N_CHOICES,
                         OBS_TIMES, REACTION_TIMES)
from scoring import player_factors, witch_factors

L = metrics.LAYOUT

HOLD_DELAY = 0.32
HOLD_MIN = 0.03

PAIRING_LABELS = {"single": "单次配对", "full": "完全配对"}

# 作用：设置页：箭头调选项、右侧显示倍率，开始 / 返回。
# 输入：mode 游戏模式；config 初始设置；net 联机开关；start_label 开始按钮文字；online 房间广播开关
# 输出：SetupScene 实例。
class SetupScene:
    """设置页：箭头调选项、右侧显示倍率，开始 / 返回。"""

    # 作用：创建设置页。
    # 输入：mode 游戏模式；config 初始设置；net 联机开关；start_label 开始按钮文字；online 房间广播开关
    # 输出：无。
    def __init__(self, mode="classic", config=None, net=False,
                 start_label=None, online=False):
        self.mode = mode
        self.net = net
        self.online = online
        self.layout_mode = mode if mode in ("classic", "witch", "net") else "classic"
        self.start_label = start_label or "开始"
        self.start_enabled = True
        self.config = {
            "n": 4, "obs_time": 2.0, "strict": False,
            "deck": 0, "difficulty": 4,
            "pairing": "single", "reaction": 3, "assist": False,
        }
        if config:
            self.config.update(config)
        self.config["assist"] = bool(self.config.get("assist"))
        self._hold = None

    # 作用：读取当前设置模式的布局参数。
    # 输入：无。
    # 输出：去掉模式前缀的布局字典。
    def _layout(self):
        prefix = f"setup.{self.layout_mode}."
        return {key.removeprefix(prefix): value
                for key, value in metrics.LAYOUT.items()
                if key.startswith(prefix)}

    # 作用：开始 / 返回按钮.
    # 输入：screen 画布
    # 输出：开始按钮矩形。
    def _start_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(self._layout()["settings.start_w"]),
                           ui.px(self._layout()["settings.start_h"]))
        rect.center = (ui.W // 2 + ui.px(self._layout()["settings.start_dx"]),
                       ui.px(self._layout()["settings.btn_y"]))
        return rect

    # 作用：计算返回按钮矩形。
    # 输入：screen 画布
    # 输出：返回按钮矩形。
    def _back_rect(self, screen):
        ui = metrics.for_screen(screen)
        rect = pygame.Rect(0, 0, ui.px(self._layout()["settings.back_w"]),
                           ui.px(self._layout()["settings.back_h"]))
        rect.center = (ui.W // 2 + ui.px(self._layout()["settings.back_dx"]),
                       ui.px(self._layout()["settings.btn_y"]))
        return rect

    # 作用：当前选择的计分倍率各项。
    # 输入：无。
    # 输出：计分倍率字典；联机时为空。
    def _factors(self):
        if self.mode == "net":
            return {}
        if self.mode == "witch":
            return witch_factors(self.config["n"], self.config["reaction"],
                                 self.config["difficulty"])
        return player_factors(self.config["n"], self.config["obs_time"],
                              self.config["difficulty"],
                              self.config["deck"], self.config["strict"])

    # 作用：联机偏好页的行：n / 观察时间 / 观察模式 / 反应时间。
    # 输入：factors 计分倍率
    # 输出：行列表（不含 y）。
    def _net_rows(self, factors):
        rows = []
        n_index = (N_CHOICES.index(self.config["n"])
                   if self.config["n"] in N_CHOICES else 0)
        rows.append({
            "key": "n", "label": "卡牌对数",
            "value": str(self.config["n"]),
            "mult": None,
            "minus_on": n_index > 0,
            "plus_on": n_index < len(N_CHOICES) - 1,
            "tip": "n",
        })
        obs = self.config["obs_time"]
        index = OBS_TIMES.index(obs) if obs in OBS_TIMES else 0
        rows.append({
            "key": "time", "label": "观察时间",
            "value": f"{obs:g} 秒",
            "mult": None,
            "minus_on": index > 0,
            "plus_on": index < len(OBS_TIMES) - 1,
            "tip": "time",
        })
        rows.append({
            "key": "strict", "label": "观察模式",
            "value": "严格" if self.config["strict"] else "标准",
            "mult": None,
            "minus_on": True, "plus_on": True, "tip": "strict",
        })
        reaction = self.config["reaction"]
        times = NET_REACTION_TIMES
        index = times.index(reaction) if reaction in times else 0
        rows.append({
            "key": "reaction", "label": "反应时间",
            "value": f"{reaction:g} 秒",
            "mult": None,
            "minus_on": index > 0,
            "plus_on": index < len(times) - 1,
            "tip": "reaction",
        })
        rows.append({
            "key": "assist", "label": "辅助记忆",
            "value": "开" if self.config.get("assist") else "关",
            "mult": None,
            "minus_on": True, "plus_on": True, "tip": "assist",
        })
        return rows

    # 作用：算当前选项行。
    # 输入：ui 缩放与字体上下文
    # 输出：行列表。
    def _rows(self, ui):
        y0 = ui.px(self._layout()["settings.row_start"])
        step = ui.px(self._layout()["settings.row_step"])
        factors = self._factors()
        rows = []

        rows.append({
            "key": "pairing", "label": "配对方式",
            "value": PAIRING_LABELS[self.config["pairing"]],
            "mult": None,
            "minus_on": True, "plus_on": True, "tip": "pairing",
        })

        if self.mode == "net":
            rows.extend(self._net_rows(factors))
            for index, row in enumerate(rows):
                row["y"] = y0 + index * step
            return rows

        n_index = (N_CHOICES.index(self.config["n"])
                   if self.config["n"] in N_CHOICES else 0)
        rows.append({
            "key": "n", "label": "卡牌对数",
            "value": str(self.config["n"]),
            "mult": factors["n"],
            "minus_on": n_index > 0,
            "plus_on": n_index < len(N_CHOICES) - 1,
            "tip": "n",
        })

        if self.mode == "witch":
            times = REACTION_TIMES
            current = self.config["reaction"]
            key, label = "reaction", "反应时间"
        else:
            times = OBS_TIMES
            current = self.config["obs_time"]
            key, label = "time", "观察时间"
        index = times.index(current) if current in times else 0
        rows.append({
            "key": key, "label": label,
            "value": f"{current:g} 秒",
            "mult": factors["t"],
            "minus_on": index > 0,
            "plus_on": index < len(times) - 1,
            "tip": "reaction" if self.mode == "witch" else "time",
        })

        if self.mode == "classic":
            rows.append({
                "key": "strict", "label": "计时方式",
                "value": "严格" if self.config["strict"] else "标准",
                "mult": factors["strict"],
                "minus_on": True, "plus_on": True, "tip": "strict",
            })
            deck = int(self.config["deck"]) % len(assets.DECK_LABELS)
            rows.append({
                "key": "deck", "label": "牌面样式",
                "value": assets.DECK_LABELS[deck],
                "mult": factors["deck"],
                "minus_on": True, "plus_on": True, "tip": "deck",
            })

        rows.append({
            "key": "diff",
            "label": "玩家难度" if self.mode == "witch" else "游戏难度",
            "value": DIFFICULTY_NAMES[self.config["difficulty"]],
            "mult": factors["diff"],
            "minus_on": True, "plus_on": True,
            "tip": "player" if self.mode == "witch" else "diff",
        })

        rows.append({
            "key": "assist", "label": "辅助记忆",
            "value": "开" if self.config.get("assist") else "关",
            "mult": None,
            "minus_on": True, "plus_on": True, "tip": "assist",
        })

        for index, row in enumerate(rows):
            row["y"] = y0 + index * step
        return rows

    # 作用：处理鼠标 / 键盘。
    # 输入：event pygame 事件
    # 输出：'start' / 'back' / None。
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
            return "start" if self.start_enabled else None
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

    # 作用：左右箭头中心 / 命中区域。
    # 输入：cx 水平中心；row 设置行；side 箭头方向；ui 缩放与字体上下文
    # 输出：箭头中心坐标。
    def _arrow_center(self, cx, row, side, ui):
        offset = (self._layout()["settings.minus_dx"] if side == "minus"
                  else self._layout()["settings.plus_dx"])
        return (cx + ui.px(offset), row["y"])

    # 作用：计算箭头点击区域。
    # 输入：cx 水平中心；row 设置行；side 箭头方向；ui 缩放与字体上下文
    # 输出：箭头点击矩形。
    def _arrow_hit(self, cx, row, side, ui):
        size = ui.px(max(self._layout()["settings.tri_hit"], self._layout()["settings.arrow_size"]))
        rect = pygame.Rect(0, 0, size, size)
        rect.center = self._arrow_center(cx, row, side, ui)
        return rect

    # 作用：按住箭头后连续调整。
    # 输入：key 条目标识；delta 调整方向
    # 输出：无。
    def _start_hold(self, key, delta):
        self._adjust(key, delta)
        self._hold = [key, delta, 0.0, HOLD_DELAY]

    # 作用：调整一项。
    # 输入：key 条目标识；delta 调整方向
    # 输出：无。
    def _adjust(self, key, delta):
        if key == "pairing":
            self.config["pairing"] = (
                "full" if self.config["pairing"] == "single" else "single")
        elif key == "n":
            index = N_CHOICES.index(self.config["n"]) + delta
            index = max(0, min(len(N_CHOICES) - 1, index))
            self.config["n"] = N_CHOICES[index]
        elif key == "time":
            index = OBS_TIMES.index(self.config["obs_time"]) + delta
            index = max(0, min(len(OBS_TIMES) - 1, index))
            self.config["obs_time"] = OBS_TIMES[index]
        elif key == "reaction":
            index = REACTION_TIMES.index(self.config["reaction"]) + delta
            index = max(0, min(len(REACTION_TIMES) - 1, index))
            self.config["reaction"] = REACTION_TIMES[index]
        elif key == "strict":
            self.config["strict"] = not self.config["strict"]
        elif key == "deck":
            count = len(assets.DECK_LABELS)
            self.config["deck"] = (int(self.config["deck"]) + delta) % count
        elif key == "diff":
            count = len(DIFFICULTY_NAMES)
            self.config["difficulty"] = (
                (self.config["difficulty"] + delta) % count)
        elif key == "assist":
            self.config["assist"] = not self.config.get("assist")

    # 作用：按住连调。
    # 输入：dt 经过秒数
    # 输出：无。
    def update(self, dt):
        if not self._hold:
            return
        self._hold[2] += dt
        if self._hold[2] >= self._hold[3]:
            self._adjust(self._hold[0], self._hold[1])
            self._hold[2] = 0.0
            self._hold[3] = max(HOLD_MIN, self._hold[3] * 0.82)

    # 作用：画整个设置页。
    # 输入：screen 画布
    # 输出：无。
    def draw(self, screen):
        metrics.setup_region_mode(self.layout_mode)
        ui = metrics.for_screen(screen)
        style.draw_intro_bg(screen, ui.W, ui.H)
        cx = ui.W // 2

        panel = pygame.Rect(0, 0, ui.px(self._layout()["settings.panel_w"]),
                            ui.px(self._layout()["settings.panel_h"]))
        panel.center = (cx, ui.px(self._layout()["settings.panel_y"]))
        metrics.region(screen, panel, 'modes.classic.pygame.scene_setup.SetupScene.draw.331', ('settings.panel_h', 'settings.panel_w', 'settings.panel_y'))
        style.draw_panel(screen, panel, radius=ui.px(18))

        if self.mode == "net":
            name = "联机设置"
        else:
            name = "魔女模式" if self.mode == "witch" else "经典单人"
            if self.online:
                name += " · 联机"
            elif self.net:
                name += " · 联机"
        title = ui.font(self._layout()['classic_setup.draw.font_52'], bold=True).render(
            name, True, style.C_ACCENT)
        _layout_rect = screen.blit(title, title.get_rect(
            center=(cx, ui.px(self._layout()["settings.title_y"]))))
        metrics.region(screen, _layout_rect, 'modes.classic.pygame.scene_setup.SetupScene.draw.343', ('classic_setup.draw.font_52', 'settings.title_y'))

        label_font = ui.font(self._layout()['classic_setup.draw.font_26'], bold=True)
        label_left = cx + ui.px(self._layout()["settings.label_dx"])
        value_x = cx + ui.px(self._layout()["settings.value_dx"])
        mult_x = cx + ui.px(self._layout()["settings.mult_dx"])
        mouse = display_mouse_pos()

        for row in self._rows(ui):
            label = label_font.render(row["label"], True, style.C_TEXT)
            _layout_rect = screen.blit(label, label.get_rect(
                midleft=(label_left, row["y"])))
            metrics.region(screen, _layout_rect, 'modes.classic.pygame.scene_setup.SetupScene.draw.354', ('classic_setup.draw.font_26', 'settings.label_dx', 'settings.row_start', 'settings.row_step'))
            value = label_font.render(row["value"], True, style.C_ACCENT)
            _layout_rect = screen.blit(value, value.get_rect(center=(value_x, row["y"])))
            metrics.region(screen, _layout_rect, 'modes.classic.pygame.scene_setup.SetupScene.draw.357', ('classic_setup.draw.font_26', 'settings.row_start', 'settings.row_step', 'settings.value_dx'))
            if row["mult"] is not None:
                colour = (style.C_ACCENT if row["mult"] > 1.0
                          else style.C_TEXT_DIM)
                mult = ui.font(self._layout()['classic_setup.draw.font_16'], bold=True).render(
                    f"×{row['mult']:.2f}", True, colour)
                _layout_rect = screen.blit(mult, mult.get_rect(
                    center=(mult_x, row["y"])))
                metrics.region(screen, _layout_rect, 'modes.classic.pygame.scene_setup.SetupScene.draw.363', ('classic_setup.draw.font_16', 'settings.mult_dx', 'settings.row_start', 'settings.row_step'))
            for side, enabled in (("minus", row["minus_on"]),
                                  ("plus", row["plus_on"])):
                if not enabled:
                    continue
                hit = self._arrow_hit(cx, row, side, ui)
                metrics.region(screen, hit, 'modes.classic.pygame.scene_setup.SetupScene.draw.370' + ':' + str(side), ('settings.minus_dx', 'settings.plus_dx', 'settings.row_start', 'settings.row_step', 'settings.tri_hit', 'settings.arrow_size'))
                style.draw_arrow_button(
                    screen, self._arrow_center(cx, row, side, ui), side,
                    hit.collidepoint(mouse), size=ui.px(self._layout()['settings.arrow_size']))

        total = self._factors().get("total")
        if total is not None:
            total_text = ui.font(self._layout()['classic_setup.draw.font_22'], bold=True).render(
                f"总倍率  ×{total:,.1f}", True, style.C_ACCENT)
            _layout_rect = screen.blit(total_text, total_text.get_rect(
                center=(cx, ui.px(self._layout()["settings.panel_y"]
                                  + self._layout()["settings.total_dy"]))))
            metrics.region(screen, _layout_rect, 'modes.classic.pygame.scene_setup.SetupScene.draw.378', ('classic_setup.draw.font_22', 'settings.panel_y', 'settings.total_dy'))

        metrics.region(screen, self._start_rect(screen), 'modes.classic.pygame.scene_setup.SetupScene.draw.382', ('classic_setup.draw.button_font', 'settings.btn_y', 'settings.start_dx', 'settings.start_h', 'settings.start_w'))
        style.draw_button(screen, self._start_rect(screen),
                          self.start_label, big=True,
                          primary=self.start_enabled, text_size=ui.px(self._layout()['classic_setup.draw.button_font']))
        if not self.start_enabled:
            veil = pygame.Surface(self._start_rect(screen).size,
                                  pygame.SRCALPHA)
            veil.fill((8, 6, 12, 155))
            _layout_rect = screen.blit(veil, self._start_rect(screen).topleft)
            metrics.region(screen, _layout_rect, 'modes.classic.pygame.scene_setup.SetupScene.draw.389', ('settings.btn_y', 'settings.start_dx', 'settings.start_h', 'settings.start_w'))
        metrics.region(screen, self._back_rect(screen), 'modes.classic.pygame.scene_setup.SetupScene.draw.390', ('classic_setup.draw.button_font', 'settings.back_dx', 'settings.back_h', 'settings.back_w', 'settings.btn_y'))
        style.draw_button(screen, self._back_rect(screen), "返回",
                          big=True, text_size=ui.px(self._layout()['classic_setup.draw.button_font']))
        metrics.setup_region_mode(None)

