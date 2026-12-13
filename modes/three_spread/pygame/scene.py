"""三牌阵：完全配对的牌桌 + 过去 / 现在 / 未来三个牌位。

规则实现：
- 默认 n=22，塔罗牌面（塔罗 II）；
- 复用经典模式的完全配对（``MainGame(mode="full")``）；
- 魔女用 ``swap_probability=0.5`` 的“简单”档（difficulty=1）；
- 不设命运上限，只记录回合数（界面显示“命运 第 N 回合”）；
- 每配成一对，选择空牌位放入；按牌值区间判定正位 / 逆位；
- 第三次判定后停留 3 秒，再弹出结果与分析占位。
"""
import pygame
from game.presentation import display_surface
from game import assets, metrics, style
from game.card import Card
from modes.classic.pygame.scene_standard import StandardScene
from modes.three_spread.judge.game import SLOTS, ThreeSpreadGame
FINISH_DELAY = 3.0


# 作用：呈现三牌阵的翻牌、放置和结算流程。
# 输入：n 卡牌对数、obs_time 观察秒数、seed 随机种子、assist 辅助显示开关、game 对局对象。
# 输出：ThreeSpreadScene 实例。
class ThreeSpreadScene(StandardScene):
    """三牌阵场景：不画魔女，突出牌阵槽和牌桌。"""

    # 作用：初始化场景或展示状态及所需资源。
    # 输入：n 卡牌对数、obs_time 观察秒数、seed 随机种子、assist 辅助显示开关、game 对局对象。
    # 输出：无（返回 None）。
    def __init__(self, n=22, obs_time=3.0, seed=0, assist=False,
                 game=None):
        self._legacy_slots = [None, None, None]
        self._legacy_placements = []
        self._legacy_turn_count = 0
        self.finish_timer = 0.0
        self.matched_value = None
        self.placement_value = None
        self.tab_held = False
        self.replay_kind = "three_spread"
        game = game or ThreeSpreadGame(n=n, obs_time=obs_time, seed=seed,
                                       assist=assist)
        super().__init__(n, obs_time=obs_time, difficulty=1, seed=seed,
                         deck=assets.DECK_TAROT, strict=False, mode="full",
                         assist=assist, game=game)
        self.show_witch = False
        self.show_stats = False

    # 作用：读取规则对象的牌位，尚未初始化时读取兼容缓存。
    # 输入：无。
    # 输出：三个牌位状态列表。
    @property
    def slots(self):
        game = getattr(self, "game", None)
        return game.slots if game is not None else self._legacy_slots

    # 作用：设置对应规则字段，规则对象未就绪时写入兼容缓存。
    # 输入：value 数值。
    # 输出：无（返回 None）。
    @slots.setter
    def slots(self, value):
        game = getattr(self, "game", None)
        if game is not None:
            game.slots = value
        else:
            self._legacy_slots = value

    # 作用：读取规则对象的放置顺序，尚未初始化时读取兼容缓存。
    # 输入：无。
    # 输出：已放置牌位顺序列表。
    @property
    def placements(self):
        game = getattr(self, "game", None)
        return game.placements if game is not None else self._legacy_placements

    # 作用：设置对应规则字段，规则对象未就绪时写入兼容缓存。
    # 输入：value 数值。
    # 输出：无（返回 None）。
    @placements.setter
    def placements(self, value):
        game = getattr(self, "game", None)
        if game is not None:
            game.placements = value
        else:
            self._legacy_placements = value

    # 作用：读取规则对象的回合数，尚未初始化时读取兼容缓存。
    # 输入：无。
    # 输出：当前回合数。
    @property
    def turn_count(self):
        game = getattr(self, "game", None)
        return game.turn_count if game is not None else self._legacy_turn_count

    # 作用：设置对应规则字段，规则对象未就绪时写入兼容缓存。
    # 输入：value 数值。
    # 输出：无（返回 None）。
    @turn_count.setter
    def turn_count(self, value):
        game = getattr(self, "game", None)
        if game is not None:
            game.turn_count = value
        else:
            self._legacy_turn_count = value

    # 作用：以新种子重建三牌阵对局并清空放置与计时状态。
    # 输入：无。
    # 输出：无（返回 None）。
    def restart(self):
        self.seed += 1
        self._injected_game = ThreeSpreadGame(
            n=self.n, obs_time=self.obs_time, seed=self.seed,
            assist=self.assist)
        self.finish_timer = 0.0
        self.matched_value = None
        self.placement_value = None
        self.tab_held = False
        super()._start_game()
        self.phase = "idle"

    # 作用：计算三个牌位选择按钮的矩形位置。
    # 输入：width 宽度、height 高度。
    # 输出：三个牌位 Rect 的列表。
    def _placement_rects(self, width, height):
        ui = metrics.Ui(width, height)
        w, h = ui.px(metrics.LAYOUT['spread.placement_w']), ui.px(metrics.LAYOUT['spread.placement_h'])
        gap = ui.px(metrics.LAYOUT['spread.placement_gap'])
        total = 3 * w + 2 * gap
        x = (width - total) // 2
        y = height // 2 - h // 2 + ui.px(metrics.LAYOUT['spread.placement_dy'])
        return [pygame.Rect(x + index * (w + gap), y, w, h)
                for index in range(3)]

    # 作用：按当前阶段处理键鼠事件并产生场景切换指令。
    # 输入：event 待处理事件。
    # 输出：场景切换指令字符串；无切换时为 None。
    def handle_event(self, event):
        if self._annotation_event(event):
            return None
        if self._toggle_assist_event(event):
            return None
        if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
            self.tab_held = True
            return None
        if event.type == pygame.KEYUP and event.key == pygame.K_TAB:
            self.tab_held = False
            return None
        if self.phase == "over":
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                buttons = self._result_buttons(*display_surface()
                                               .get_size())
                if buttons["restart"].collidepoint(event.pos):
                    return "restart"
                if buttons["menu"].collidepoint(event.pos):
                    return "menu"
            return None
        if self.phase == "placing":
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                width, height = display_surface().get_size()
                for index, rect in enumerate(
                        self._placement_rects(width, height)):
                    if rect.collidepoint(event.pos) and self.slots[index] is None:
                        self._place(index)
                        break
            return None
        if self.phase == "finish_wait":
            return None
        return super().handle_event(event)

    # 作用：将牌桌点击交给当前阶段的翻牌或窥视操作。
    # 输入：pos。
    # 输出：父类点击处理结果；放置阶段为 None。
    def _handle_card_click(self, pos):
        return super()._handle_card_click(pos)

    # 作用：结算两张牌并切换放置、观察或结束阶段。
    # 输入：无。
    # 输出：无（返回 None）。
    def _finish_turn(self):
        self.matched = bool(self.presenter.call("settle"))
        self._remember_turn()
        self.turn_count = self.game.step_count
        self.debug_snapshot = self.game.card_values()
        if self.matched:
            self.matched_value = self.game.pending_value
            self.placement_value = self.game.pending_value
            self.phase = "placing"
            self.timer = 0.0
        else:
            self.phase = "observing"
            self.timer = 0.0

    # 作用：将匹配牌放入指定牌位并更新结束等待状态。
    # 输入：index 下标。
    # 输出：无（返回 None）。
    def _place(self, index):
        if self.matched_value is None or self.slots[index] is not None:
            return
        presenter = getattr(self, "presenter", None)
        if presenter is None:
            self.game.place(index)
        else:
            presenter.call("place", index=index)
        self.matched_value = None
        self.placement_value = None
        self._commit_removal()
        if self.game.complete:
            self.phase = "finish_wait"
            self.finish_timer = 0.0
        else:
            self.phase = "idle"

    # 作用：推进计时、动画及场景控制状态。
    # 输入：dt 时间步（秒）。
    # 输出：无（返回 None）。
    def update(self, dt):
        super().update(dt)
        if self.phase == "finish_wait":
            self.finish_timer += dt
            if self.finish_timer >= FINISH_DELAY:
                self.phase = "over"
                self.finish_timer = FINISH_DELAY

    # 作用：绘制当前场景及其状态和覆盖层。
    # 输入：surface 绘制目标。
    # 输出：无（返回 None）。
    def draw(self, surface):
        super().draw(surface)
        if self.phase == "over":
            return
        ui = metrics.Ui(*surface.get_size())
        width, height = surface.get_size()
        if self.phase == "placing":
            self._draw_placement(surface, ui, width, height)
        if self.tab_held:
            self._draw_tab(surface, ui, width, height)

    # 作用：按牌值和正逆位绘制已放置的卡牌。
    # 输入：surface 绘制目标、rect 绘制区域、value 数值、upright 正位状态或数量。
    # 输出：无（返回 None）。
    def _draw_placed_card(self, surface, rect, value, upright):
        card = Card(1)
        card.value = value
        card.flip = 1.0
        if upright:
            metrics.region(surface, rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_placed_card.188', ('game.grid_top',))
            style.draw_card(surface, card, rect, deck=self.deck,
                            back=assets.BACK_SIMPLE)
            return
        tile = pygame.Surface(rect.size, pygame.SRCALPHA)
        style.draw_card(tile, card, pygame.Rect(0, 0, rect.w, rect.h),
                        deck=self.deck, back=assets.BACK_SIMPLE)
        surface.blit(pygame.transform.rotate(tile, 180), rect.topleft)

    # 作用：绘制本模式的覆盖层或替代父类覆盖层。
    # 输入：surface 绘制目标、width 宽度、height 高度。
    # 输出：无（返回 None）。
    def _draw_overlay(self, surface, width, height):
        ui = metrics.Ui(width, height)
        self._draw_result(surface, ui, width, height)

    # 作用：绘制待放牌及三个牌位选择界面。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度、height 高度。
    # 输出：无（返回 None）。
    def _draw_placement(self, surface, ui, width, height):
        veil = pygame.Surface((width, height), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 155))
        surface.blit(veil, (0, 0))
        rects = self._placement_rects(width, height)
        panel = pygame.Rect(rects[0].x - ui.px(28),
                            rects[0].y - ui.px(116),
                            rects[-1].right - rects[0].x + ui.px(56),
                            rects[0].h + ui.px(160))
        metrics.region(surface, panel, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_placement.209', ('spread.placement_dy', 'spread.placement_gap', 'spread.placement_h', 'spread.placement_w'))
        style.draw_panel(surface, panel, radius=ui.px(16))
        title = ui.font(metrics.LAYOUT['spread.placement.font_30'], bold=True).render(
            f"选择牌阵位置 · {self.placement_value}", True, style.C_ACCENT)
        _layout_rect = surface.blit(title, title.get_rect(
            center=(panel.centerx, panel.y + ui.px(36))))
        metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_placement.212', ('spread.placement.font_30', 'spread.placement_dy', 'spread.placement_gap', 'spread.placement_h', 'spread.placement_w'))
        for index, (rect, (name, low, high)) in enumerate(
                zip(rects, SLOTS)):
            label = ui.font(metrics.LAYOUT['spread.placement.font_17'], bold=True).render(
                f"{name} · {low}-{high}", True, style.C_ACCENT)
            _layout_rect = surface.blit(label, label.get_rect(
                center=(rect.centerx, rect.y - ui.px(26))))
            metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_placement.218' + ':' + str(index), ('spread.placement.font_17', 'spread.placement_dy', 'spread.placement_gap', 'spread.placement_h', 'spread.placement_w'))
            filled = self.slots[index]
            if filled is None:
                plate = pygame.Surface(rect.size, pygame.SRCALPHA)
                pygame.draw.rect(plate, (*style.C_TEXT_DIM, 22),
                                 plate.get_rect(), border_radius=ui.px(10))
                pygame.draw.rect(plate, (*style.C_TEXT_DIM, 110),
                                 plate.get_rect(), ui.px(2),
                                 border_radius=ui.px(10))
                _layout_rect = surface.blit(plate, rect.topleft)
                metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_placement.228' + ':' + str(index), ('spread.placement_dy', 'spread.placement_gap', 'spread.placement_h', 'spread.placement_w'))
                tip = ui.font(metrics.LAYOUT['spread.placement.font_20'], bold=True).render(
                    "点击放入", True, style.C_ACCENT)
                _layout_rect = surface.blit(tip, tip.get_rect(center=rect.center))
                metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_placement.231' + ':' + str(index), ('spread.placement.font_20', 'spread.placement_dy', 'spread.placement_gap', 'spread.placement_h', 'spread.placement_w'))
            else:
                self._draw_placed_card(surface, rect, filled["value"],
                                       filled["upright"])

    # 作用：绘制完整状态或已放置牌阵的 Tab 面板。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度、height 高度。
    # 输出：无（返回 None）。
    def _draw_tab(self, surface, ui, width, height):
        panel = pygame.Rect(0, 0, ui.px(620), ui.px(360))
        panel.center = (width // 2, height // 2)
        veil = pygame.Surface((width, height), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 145))
        surface.blit(veil, (0, 0))
        style.draw_panel(surface, panel, radius=ui.px(16))
        title = ui.font(metrics.LAYOUT['spread.tab.font_26'], bold=True).render(
            "你的三牌阵", True, style.C_ACCENT)
        _layout_rect = surface.blit(title, title.get_rect(
            center=(panel.centerx, panel.y + ui.px(30))))
        metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_tab.245', ('spread.tab.font_26',))
        info = ui.font(metrics.LAYOUT['spread.tab.font_16']).render(
            f"命运 第 {self.turn_count} 回合 · 正位 "
            f"{sum(1 for slot in self.slots if slot and slot['upright'])}/3",
            True, style.C_TEXT_DIM)
        _layout_rect = surface.blit(info, info.get_rect(
            center=(panel.centerx, panel.y + ui.px(58))))
        metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_tab.251', ('spread.tab.font_16',))
        slot_w, slot_h = ui.px(120), ui.px(204)
        gap = ui.px(26)
        total = 3 * slot_w + 2 * gap
        x = panel.centerx - total // 2
        top = panel.y + ui.px(90)
        for index, (name, _low, _high) in enumerate(SLOTS):
            rect = pygame.Rect(x + index * (slot_w + gap), top,
                               slot_w, slot_h)
            _layout_rect = surface.blit(ui.font(metrics.LAYOUT['spread.tab.font_16'], bold=True).render(
                name, True, style.C_TEXT_DIM),
                (rect.centerx - ui.px(16), rect.y - ui.px(24)))
            metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_tab.261' + ':' + str(index), ('spread.tab.font_16',))
            filled = self.slots[index]
            if filled is None:
                continue
            self._draw_placed_card(surface, rect, filled["value"],
                                   filled["upright"])
            tag = ui.font(metrics.LAYOUT['spread.tab.font_15'], bold=True).render(
                "正位" if filled["upright"] else "逆位",
                True, style.C_ACCENT if filled["upright"]
                else style.C_DANGER)
            _layout_rect = surface.blit(tag, tag.get_rect(
                center=(rect.centerx, rect.bottom + ui.px(12))))
            metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_tab.273' + ':' + str(index), ('spread.tab.font_15',))

    # 作用：绘制最终结果、统计和返回按钮。
    # 输入：surface 绘制目标、ui 布局缩放工具、width 宽度、height 高度。
    # 输出：无（返回 None）。
    def _draw_result(self, surface, ui, width, height):
        veil = pygame.Surface((width, height), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 185))
        surface.blit(veil, (0, 0))
        panel = pygame.Rect(0, 0, max(1, min(width - ui.px(metrics.LAYOUT['spread.result_margin_x']), ui.px(metrics.LAYOUT['spread.result_w']))),
                            max(1, min(height - ui.px(metrics.LAYOUT['spread.result_margin_y']), ui.px(metrics.LAYOUT['spread.result_h']))))
        panel.center = (width // 2, height // 2)
        metrics.region(surface, panel, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_result.377', ('spread.result_h', 'spread.result_margin_x', 'spread.result_margin_y', 'spread.result_w'))
        style.draw_panel(surface, panel, radius=ui.px(18))
        title = ui.font(metrics.LAYOUT['spread.result.font_38'], bold=True).render(
            "三牌阵 · 完成", True, style.C_ACCENT)
        _layout_rect = surface.blit(title, title.get_rect(
            center=(panel.centerx, panel.y + ui.px(42))))
        metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_result.380', ('spread.result.font_38', 'spread.result_h', 'spread.result_margin_x', 'spread.result_margin_y', 'spread.result_w'))
        upright = sum(1 for slot in self.slots
                      if slot is not None and slot["upright"])
        info = ui.font(metrics.LAYOUT['spread.result.font_18']).render(
            f"命运：第 {self.turn_count} 回合 · 正位 {upright}/3",
            True, style.C_TEXT)
        _layout_rect = surface.blit(info, info.get_rect(
            center=(panel.centerx, panel.y + ui.px(78))))
        metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_result.387', ('spread.result.font_18', 'spread.result_h', 'spread.result_margin_x', 'spread.result_margin_y', 'spread.result_w'))

        slot_w, slot_h = ui.px(120), ui.px(204)
        gap = ui.px(28)
        total = 3 * slot_w + 2 * gap
        x = panel.centerx - total // 2
        top = panel.y + ui.px(128)
        for index, (name, _low, _high) in enumerate(SLOTS):
            rect = pygame.Rect(x + index * (slot_w + gap), top,
                               slot_w, slot_h)
            filled = self.slots[index]
            label = ui.font(metrics.LAYOUT['spread.result.font_16'], bold=True).render(
                name, True, style.C_TEXT_DIM)
            _layout_rect = surface.blit(label, label.get_rect(
                center=(rect.centerx, rect.y - ui.px(16))))
            metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_result.401' + ':' + str(index), ('spread.result.font_16', 'spread.result_h', 'spread.result_margin_x', 'spread.result_margin_y', 'spread.result_w'))
            if filled is None:
                continue
            self._draw_placed_card(surface, rect, filled["value"],
                                   filled["upright"])
            tag = ui.font(metrics.LAYOUT['spread.result.font_15'], bold=True).render(
                "正位" if filled["upright"] else "逆位",
                True, style.C_ACCENT if filled["upright"]
                else style.C_DANGER)
            _layout_rect = surface.blit(tag, tag.get_rect(
                center=(rect.centerx, rect.bottom + ui.px(14))))
            metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_result.411' + ':' + str(index), ('spread.result.font_15', 'spread.result_h', 'spread.result_margin_x', 'spread.result_margin_y', 'spread.result_w'))

        # 分数和占卜结果：本轮先占位，之后接计分公式和牌意库。
        total_w = panel.width - ui.px(108)
        half_w = (total_w - ui.px(16)) // 2
        top = panel.y + ui.px(366)
        boxes = (
            ("分数（占位）", ("本局分数：—", "计分公式待定，本轮先占位。")),
            ("占卜结果（占位）", ("过去 / 现在 / 未来 三张牌已归位。",
                                  "牌意和解牌文本之后接进来。")),
        )
        for index, (head, lines) in enumerate(boxes):
            box = pygame.Rect(panel.x + ui.px(54)
                              + index * (half_w + ui.px(16)),
                              top, half_w, ui.px(150))
            metrics.region(surface, box, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_result.427' + ':' + str(index), ('spread.result_h', 'spread.result_margin_x', 'spread.result_margin_y', 'spread.result_w'))
            pygame.draw.rect(surface, (20, 12, 26), box,
                             border_radius=ui.px(10))
            metrics.region(surface, box, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_result.429' + ':' + str(index), ('spread.result_h', 'spread.result_margin_x', 'spread.result_margin_y', 'spread.result_w'))
            pygame.draw.rect(surface, (110, 75, 42), box, ui.px(2),
                             border_radius=ui.px(10))
            title2 = ui.font(metrics.LAYOUT['spread.result.font_18'], bold=True).render(
                head, True, style.C_ACCENT)
            _layout_rect = surface.blit(title2, (box.x + ui.px(16),
                                  box.y + ui.px(12)))
            metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_result.433' + ':' + str(index), ('spread.result.font_18', 'spread.result_h', 'spread.result_margin_x', 'spread.result_margin_y', 'spread.result_w'))
            for row, line in enumerate(lines):
                text = ui.font(metrics.LAYOUT['spread.result.font_15']).render(line, True, style.C_TEXT_DIM)
                _layout_rect = surface.blit(text, (box.x + ui.px(16),
                                    box.y + ui.px(48) + row * ui.px(26)))
                metrics.region(surface, _layout_rect, 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_result.437' + ':' + str(index), ('spread.result.font_15', 'spread.result_h', 'spread.result_margin_x', 'spread.result_margin_y', 'spread.result_w'))

        buttons = self._result_buttons(width, height)
        metrics.region(surface, buttons['restart'], 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_result.441', ('spread.result.button_font', 'spread.result_button_bottom', 'spread.result_button_gap', 'spread.result_button_h', 'spread.result_button_w', 'spread.result_h', 'spread.result_margin_x', 'spread.result_margin_y', 'spread.result_w'))
        style.draw_button(surface, buttons["restart"], "再来一局",
                          primary=True, text_size=ui.px(metrics.LAYOUT['spread.result.button_font']))
        metrics.region(surface, buttons['menu'], 'modes.three_spread.pygame.scene.ThreeSpreadScene._draw_result.443', ('spread.result.button_font', 'spread.result_button_bottom', 'spread.result_button_gap', 'spread.result_button_h', 'spread.result_button_w', 'spread.result_h', 'spread.result_margin_x', 'spread.result_margin_y', 'spread.result_w'))
        style.draw_button(surface, buttons["menu"], "返回主菜单",
                          text_size=ui.px(metrics.LAYOUT['spread.result.button_font']))

    # 作用：计算结算页重开及返回按钮的矩形。
    # 输入：width 宽度、height 高度。
    # 输出：按钮名称到 Rect 的字典。
    def _result_buttons(self, width, height):
        ui = metrics.Ui(width, height)
        panel = pygame.Rect(0, 0, max(1, min(width - ui.px(metrics.LAYOUT['spread.result_margin_x']), ui.px(metrics.LAYOUT['spread.result_w']))),
                            max(1, min(height - ui.px(metrics.LAYOUT['spread.result_margin_y']), ui.px(metrics.LAYOUT['spread.result_h']))))
        panel.center = (width // 2, height // 2)
        bw, bh = ui.px(metrics.LAYOUT['spread.result_button_w']), ui.px(metrics.LAYOUT['spread.result_button_h'])
        gap = ui.px(metrics.LAYOUT['spread.result_button_gap'])
        y = panel.bottom - ui.px(metrics.LAYOUT['spread.result_button_bottom'])
        left = pygame.Rect(panel.centerx - bw - gap // 2,
                           y - bh // 2, bw, bh)
        right = pygame.Rect(panel.centerx + gap // 2,
                            y - bh // 2, bw, bh)
        return {"restart": left, "menu": right}
