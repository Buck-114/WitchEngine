"""开始界面：左侧旋转分类，右侧分类下的子条目。

操作：
- ↑ / ↓：左侧切换分类（滚轮式，焦点分类始终锁在中间）；
  右侧切换子条目；
- →：从左侧进入右侧，默认选中第一个子条目；
- ←：从右侧回到左侧，左侧仍停在中间那个分类；
- Enter：左侧进入右侧；右侧确认当前子条目；
- ESC：请求确认退出游戏。

主菜单按“新手教程 / 单人玩法 / 多人玩法 / 联机大厅 / 收藏与装扮 /
回放与统计 / 系统”分组；设置里可以调窗口大小和全屏。
"""
import pygame
from game.presentation import display_surface
from game import metrics, style
from game.password import verify_password
from game.password_dialog import PasswordDialog

L = metrics.LAYOUT


# 分类与子条目。action 为 None 的条目是后续功能的占位。
CATEGORIES = (
    {
        "key": "tutorial",
        "name": "新手教程",
        "items": (
            {"key": "pair", "name": "塔罗配对",
             "action": "tutorial:塔罗配对"},
            {"key": "fool", "name": "愚者之旅",
             "action": "tutorial:愚者之旅"},
            {"key": "race", "name": "塔罗竞速",
             "action": "tutorial:塔罗竞速"},
            {"key": "fate", "name": "命运对决",
             "action": "tutorial:命运对决"},
        ),
    },
    {
        "key": "solo",
        "name": "单人玩法",
        "items": (
            {"key": "classic", "name": "塔罗配对-标准", "action": "classic"},
            {"key": "witch", "name": "塔罗配对-魔女", "action": "witch"},
            {"key": "fool", "name": "愚者之旅", "action": "fool_journey"},
        ),
    },
    {
        "key": "multi",
        "name": "多人玩法",
        "items": (
            {"key": "duel", "name": "塔罗配对-双人", "action": "tarot_duel_setup"},
            {"key": "race", "name": "塔罗竞速", "action": "tarot_race"},
            {"key": "fate", "name": "命运对决", "action": "fate_battle"},
        ),
    },
    {
        "key": "online",
        "name": "联机大厅",
        "items": (
            {"key": "create", "name": "创建房间", "action": "net_create"},
            {"key": "join", "name": "加入房间", "action": "net_join"},
        ),
    },
    {
        "key": "collection",
        "name": "收藏与装扮",
        "items": (
            {"key": "backs", "name": "牌背", "action": None},
            {"key": "titles", "name": "称号与徽章", "action": None},
            {"key": "shop", "name": "星尘商店", "action": None},
        ),
    },
    {
        "key": "archive",
        "name": "回放与统计",
        "items": (
            {"key": "replays", "name": "对局回放", "action": "replays"},
            {"key": "stats", "name": "数据统计", "action": "stats"},
        ),
    },
    {
        "key": "system",
        "name": "系统",
        "items": (
            {"key": "settings", "name": "设置", "action": "settings"},
            {"key": "debug", "name": "调试模式", "action": "debug"},
            {"key": "quit", "name": "退出", "action": "quit"},
        ),
    },
)

NOTICE_TIME = 2.2


# 功能：管理主菜单分类滚轮、子项选择和调试密码框。
# 参数：无。
# 返回：主菜单场景实例。
class IntroScene:
    """左侧分类滚轮 + 右侧子项目。"""

    # 功能：初始化菜单焦点、滚轮动画和密码验证状态。
    # 参数：无。
    # 返回：无。
    def __init__(self):
        self.password = PasswordDialog(verify_password)
        self.debug = False
        self.col = 0                 # 0 左侧分类 / 1 右侧子项
        self.category = 0            # 选中的分类下标
        self.sub = 0                 # 选中的子项下标
        self.display = 0.0           # 左侧滚轮当前显示位置（可为小数）
        self.target = 0.0            # 滚轮目标位置
        self.notice = ""
        self.notice_timer = 0.0

    # ---------- 数据 ----------
    # 功能：按调试状态更新开关文字并追加调试选项分类。
    # 参数：无。
    # 返回：包含分类名称、标识和子项的独立字典列表。
    def _categories(self):
        out = []
        for category in CATEGORIES:
            items = [dict(item) for item in category["items"]]
            for item in items:
                if item["key"] == "debug":
                    item["name"] = "调试模式：开" if self.debug else "调试模式：关"
            out.append({"key": category["key"],
                        "name": category["name"], "items": items})
        if self.debug:
            debug_items = [
                {"key": "layout", "name": "界面调试", "action": "layout"},
                {"key": "debug_window", "name": "调试窗口",
                 "action": "debug_window"},
                {"key": "battle", "name": "人机对战",
                 "action": "debug_battle"},
            ]
            out.append({"key": "debug_options", "name": "调试选项",
                        "items": debug_items})
        return out

    # 功能：读取当前分类的菜单子项。
    # 参数：无。
    # 返回：子项字典列表。
    def _current_items(self):
        categories = self._categories()
        index = max(0, min(len(categories) - 1, self.category))
        return categories[index]["items"]

    # 功能：切换菜单分类集并保持选中分类居中。
    # 参数：debug 是否显示调试分类。
    # 返回：无。
    def _set_debug(self, debug):
        debug = bool(debug)
        if debug == self.debug:
            return
        categories = self._categories()
        selected_key = categories[self.category]["key"]
        self.debug = debug
        categories = self._categories()
        index = next((i for i, item in enumerate(categories)
                      if item["key"] == selected_key), None)
        if index is None:
            index = next((i for i, item in enumerate(categories)
                          if item["key"] == "system"), 0)
            self.col = 0
            self.sub = 0
        self.category = index
        self.sub = max(0, min(self.sub, len(categories[index]["items"]) - 1))
        self.display = self.target = float(index)

    # 功能：将分类和子项索引限制到当前菜单范围。
    # 参数：无。
    # 返回：无。
    def _clamp(self):
        categories = self._categories()
        self.category %= len(categories)
        items = categories[self.category]["items"]
        if not items:
            self.sub = 0
        else:
            self.sub = max(0, min(len(items) - 1, self.sub))

    # 功能：按标识选择分类并将焦点移到左栏，供测试和鼠标调用。
    # 参数：key 分类标识。
    # 返回：是否找到并选中分类。
    def select_category(self, key):
        for index, category in enumerate(self._categories()):
            if category["key"] == key:
                self._select_index(index)
                self.col = 0
                return True
        return False

    # 功能：按标识选中当前分类的子项但不触发动作，供测试使用。
    # 参数：key 子项标识。
    # 返回：是否找到并选中子项。
    def select_item(self, key):
        for index, item in enumerate(self._current_items()):
            if item["key"] == key:
                self.sub = index
                self.col = 1
                return True
        return False

    # 功能：切换分类，按最短环形距离设置滚轮目标并重置子项。
    # 参数：index 目标分类索引，可超出范围并循环归一化。
    # 返回：无。
    def _select_index(self, index):
        categories = self._categories()
        index %= len(categories)
        if index == self.category:
            self.sub = 0
            return
        delta = ((index - self.category + len(categories) // 2)
                 % len(categories)) - len(categories) // 2
        self.target += delta
        self.category = index
        self.sub = 0

    # ---------- 几何 ----------
    # 功能：计算可见分类的缩放矩形并登记调试区域。
    # 参数：screen 目标画面，用于尺寸换算。
    # 返回：分类标识到 pygame.Rect 的映射。
    def _category_rects(self, screen):
        ui = metrics.for_screen(screen)
        cx = ui.px(L["intro.wheel_x"])
        cy = ui.px(L["intro.btn_y"])
        gap = ui.px(L["intro.btn_gap"])
        base_w = ui.px(L["intro.btn_w"])
        base_h = ui.px(L["intro.btn_h"])
        out = {}
        for index, category in enumerate(self._categories()):
            offset = self._wheel_offset(index)
            if abs(offset) > 2.6:
                continue
            scale = max(0.55, 1.0 - abs(offset) * 0.18)
            rect = pygame.Rect(0, 0, int(base_w * scale),
                               int(base_h * scale))
            rect.center = (cx, int(cy + offset * gap))
            metrics.region(screen, rect, "intro.category." + category["key"],
                           ("intro.wheel_x", "intro.btn_y", "intro.btn_w",
                            "intro.btn_h", "intro.btn_gap", "intro.category_font",
                            "intro.wheel_line_w", "intro.wheel_line_dy"), "分类条目")
            out[category["key"]] = rect
        return out

    # 功能：计算分类相对滚轮显示中心的循环偏移。
    # 参数：index 分类索引。
    # 返回：以分类间距为单位的有符号偏移。
    def _wheel_offset(self, index):
        count = len(self._categories())
        return ((index - self.display + count / 2) % count) - count / 2

    # 功能：计算垂直居中、左对齐的子项矩形并登记调试区域。
    # 参数：screen 目标画面，用于尺寸换算。
    # 返回：子项标识到 pygame.Rect 的映射。
    def _sub_rects(self, screen):
        ui = metrics.for_screen(screen)
        items = self._current_items()
        width = ui.px(L["intro.sub_w"])
        height = ui.px(L["intro.sub_h"])
        gap = ui.px(L["intro.sub_gap"])
        total = len(items) * height + max(0, len(items) - 1) * gap
        top = ui.px(L["intro.btn_y"]) - total // 2
        left = ui.px(L["intro.sub_x"])
        rects = {item["key"]: pygame.Rect(left, top + index * (height + gap),
                                          width, height)
                 for index, item in enumerate(items)}
        for key, rect in rects.items():
            metrics.region(screen, rect, "intro.item." + key,
                           ("intro.sub_x", "intro.btn_y", "intro.sub_w",
                            "intro.sub_h", "intro.sub_gap", "intro.item_font"),
                           "菜单子项")
        return rects

    # 功能：提供当前子项按钮区域，兼容旧测试和鼠标调用。
    # 参数：screen 目标画面。
    # 返回：子项标识到 pygame.Rect 的映射。
    def _buttons(self, screen):
        return self._sub_rects(screen)

    # 功能：取得当前分类中的调试开关区域。
    # 参数：screen 目标画面。
    # 返回：调试子项矩形；不存在时为零尺寸矩形。
    def _debug_rect(self, screen):
        return self._sub_rects(screen).get("debug", pygame.Rect(0, 0, 0, 0))

    # ---------- 事件 ----------
    # 功能：分发密码框、键盘和鼠标事件并更新菜单选择。
    # 参数：event pygame 事件；debug 当前调试开关。
    # 返回：菜单动作字符串；无动作时为 None。
    def handle_event(self, event, debug=False):
        self._set_debug(debug)
        self._clamp()
        screen = display_surface()
        if self.password.active:
            if self.password.handle_event(event, screen):
                return "debug"
            return None
        if event.type == pygame.KEYDOWN:
            return self._handle_key(event)
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        for key, rect in self._category_rects(screen).items():
            if rect.collidepoint(event.pos):
                for index, category in enumerate(self._categories()):
                    if category["key"] == key:
                        self._select_index(index)
                        self.col = 0
                        return None
        for index, (key, rect) in enumerate(self._sub_rects(screen).items()):
            if rect.collidepoint(event.pos):
                self.sub = index
                self.col = 1
                return self._activate()
        return None

    # 功能：处理方向键导航和回车激活当前子项。
    # 参数：event pygame 按键事件。
    # 返回：菜单动作字符串；仅移动焦点或无动作时为 None。
    def _handle_key(self, event):
        if event.key == pygame.K_UP:
            if self.col == 0:
                self._move_category(-1)
            else:
                self._move_sub(-1)
            return None
        if event.key == pygame.K_DOWN:
            if self.col == 0:
                self._move_category(1)
            else:
                self._move_sub(1)
            return None
        if event.key == pygame.K_RIGHT:
            if self.col == 0 and self._current_items():
                self.col = 1
                self.sub = 0
            return None
        if event.key == pygame.K_LEFT:
            self.col = 0
            return None
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if self.col == 0:
                if self._current_items():
                    self.col = 1
                    self.sub = 0
                return None
            return self._activate()
        return None

    # 功能：按偏移循环选择分类。
    # 参数：delta 分类索引增量。
    # 返回：无。
    def _move_category(self, delta):
        count = len(self._categories())
        self._select_index((self.category + delta) % count)

    # 功能：在当前分类内循环移动子项选择。
    # 参数：delta 子项索引增量。
    # 返回：无。
    def _move_sub(self, delta):
        items = self._current_items()
        if not items:
            return
        self.sub = (self.sub + delta) % len(items)

    # 功能：激活子项，未实现项显示提示，调试入口必要时验证密码。
    # 参数：无。
    # 返回：菜单动作字符串；空项、占位项或等待密码时为 None。
    def _activate(self):
        items = self._current_items()
        if not items:
            return None
        item = items[max(0, min(len(items) - 1, self.sub))]
        if not item.get("action"):
            self.notice = f"「{item['name']}」还在制作中"
            self.notice_timer = NOTICE_TIME
            return None
        if item["action"] == "debug" and not self.debug:
            self.password.open()
            return None
        return item["action"]

    # 功能：推进密码框、滚轮动画和提示倒计时。
    # 参数：dt 本帧经过的秒数。
    # 返回：无。
    def update(self, dt):
        self.password.update(dt)
        self.display += (self.target - self.display) * min(1.0, dt * 14.0)
        if abs(self.target - self.display) < 0.002:
            self.display = self.target
        if self.notice_timer > 0:
            self.notice_timer = max(0.0, self.notice_timer - dt)
            if self.notice_timer <= 0:
                self.notice = ""

    # ---------- 绘制 ----------
    # 功能：绘制主菜单背景、分类、子项及活动密码框。
    # 参数：screen 目标画面；debug 当前调试开关。
    # 返回：无。
    def draw(self, screen, debug=False):
        self._set_debug(debug)
        self._clamp()
        ui = metrics.for_screen(screen)
        style.draw_intro_bg(screen, ui.W, ui.H)

        title = ui.font(L["intro.title_font"], bold=True).render(
            "魔女的游戏", True, style.C_ACCENT)
        rect = title.get_rect(center=(ui.W // 2, ui.px(L["intro.title_y"])))
        screen.blit(title, rect)
        metrics.region(screen, rect, "intro.title",
                       ("intro.title_y", "intro.title_font"), "标题")

        self._draw_wheel(screen, ui)
        self._draw_subs(screen, ui)

        if self.password.active:
            self.password.draw(screen)

    # 功能：按远近顺序绘制分类滚轮及选中标记。
    # 参数：screen 目标画面；ui 当前尺寸换算工具。
    # 返回：无。
    def _draw_wheel(self, screen, ui):
        categories = self._categories()
        rects = self._category_rects(screen)
        cy = ui.px(L["intro.btn_y"])
        # 锁定的中心刻度
        line_w = ui.px(L["intro.wheel_line_w"])
        for dy in (-ui.px(L["intro.wheel_line_dy"]), ui.px(L["intro.wheel_line_dy"])):
            pygame.draw.line(screen, (120, 78, 44),
                             (ui.px(L["intro.wheel_x"]) - line_w // 2,
                              cy + dy),
                             (ui.px(L["intro.wheel_x"]) + line_w // 2,
                              cy + dy), 1)
        ordered = sorted(
            categories,
            key=lambda category: abs(
                self._wheel_offset(self._index(category))),
            reverse=True)
        for category in ordered:
            index = self._index(category)
            offset = self._wheel_offset(index)
            rect = rects.get(category["key"])
            if rect is None:
                continue
            selected = index == self.category
            if selected:
                style.draw_button(screen, rect, category["name"],
                                  big=True, primary=True,
                                  text_size=ui.px(L["intro.category_font"]))
                if self.col == 0:
                    marker = (rect.left - ui.px(18), rect.centery)
                    pygame.draw.polygon(
                        screen, style.C_ACCENT,
                        [(marker[0], marker[1] - ui.px(8)),
                         (marker[0] + ui.px(10), marker[1]),
                         (marker[0], marker[1] + ui.px(8))])
            else:
                alpha = int(190 - min(110, abs(offset) * 55))
                colour = style.C_TEXT if abs(offset) < 1.1 \
                    else style.C_TEXT_DIM
                font = ui.font(max(min(16, L["intro.category_font"]),
                                   int(L["intro.category_font"] + 2 - abs(offset) * 4)),
                               bold=abs(offset) < 1.1)
                label = font.render(category["name"], True, colour)
                label.set_alpha(max(45, alpha))
                screen.blit(label, label.get_rect(center=rect.center))

    # 功能：绘制当前分类标题、子项及占位提示。
    # 参数：screen 目标画面；ui 当前尺寸换算工具。
    # 返回：无。
    def _draw_subs(self, screen, ui):
        categories = self._categories()
        category = categories[self.category]
        rects = self._sub_rects(screen)
        if not rects:
            return
        top = min(rect.top for rect in rects.values())
        head = ui.font(L["intro.subtitle_font"], bold=True).render(
            category["name"], True, style.C_ACCENT)
        rect = head.get_rect(topleft=(ui.px(L["intro.sub_x"]),
                                     top - ui.px(L["intro.subheading_gap"])))
        screen.blit(head, rect)
        metrics.region(screen, rect, "intro.subheading",
                       ("intro.sub_x", "intro.subheading_gap", "intro.subtitle_font"),
                       "分类标题")
        for index, item in enumerate(category["items"]):
            rect = rects.get(item["key"])
            if rect is None:
                continue
            selected = (self.col == 1 and index == self.sub)
            placeholder = not item.get("action")
            fill = (62, 33, 66) if selected else (25, 15, 30)
            edge = style.C_ACCENT if selected else (102, 68, 42)
            pygame.draw.rect(screen, fill, rect,
                             border_radius=ui.px(9))
            pygame.draw.rect(screen, edge, rect, ui.px(2),
                             border_radius=ui.px(9))
            if selected:
                pygame.draw.rect(screen, style.C_ACCENT,
                                 (rect.x, rect.y + ui.px(8),
                                  ui.px(5), rect.h - ui.px(16)),
                                 border_radius=ui.px(3))
            colour = style.C_TEXT if not placeholder else style.C_TEXT_DIM
            font = ui.font(L["intro.item_font"], bold=selected)
            text = font.render(item["name"], True, colour)
            screen.blit(text, text.get_rect(
                midleft=(rect.x + ui.px(20), rect.centery)))
            if placeholder:
                tag = ui.font(13).render(
                    "敬请期待", True, style.C_TEXT_DIM)
                screen.blit(tag, tag.get_rect(
                    midright=(rect.right - ui.px(16), rect.centery)))
            elif selected:
                arrow = ui.font(24, bold=True).render(
                    "›", True, style.C_ACCENT)
                screen.blit(arrow, arrow.get_rect(
                    midright=(rect.right - ui.px(18), rect.centery)))

    # 功能：按分类标识查找当前分类列表中的位置。
    # 参数：category 含 key 的分类字典。
    # 返回：匹配的分类索引；未找到时为 0。
    def _index(self, category):
        for index, item in enumerate(self._categories()):
            if item["key"] == category["key"]:
                return index
        return 0

