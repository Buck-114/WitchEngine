"""Transparent public status and a presentation-only, animated action timeline."""
import pygame
from game import metrics, style

P = "fate.hud."
DEFAULTS = {
    P + "frame_left": 76, P + "frame_right": 76,
    P + "top": 42, P + "height": 88, P + "split": 0.5,
    P + "gap": 24, P + "name_font": 18, P + "info_font": 14,
    P + "detail_font": 12, P + "opponent_step": 25,
    P + "timeline_top": 168, P + "timeline_width": 112,
    P + "timeline_gap": 12, P + "timeline_step": 64,
    P + "timeline_font": 15, P + "node_radius": 5,
    P + "travel_time": 0.34, P + "birth_delay": 0.11,
    P + "message_y": 146,
}
LABELS = dict(zip(DEFAULTS, (
    "命运信息左边界", "命运信息右边界", "状态顶部", "状态高度", "自己信息宽度比例",
    "双方信息间隔", "状态姓名字号", "状态信息字号", "状态细节字号", "对手信息行距",
    "行动轴顶部", "行动轴最大宽度", "行动轴与牌间隔", "行动节点间距", "行动姓名字号",
    "行动节点半径", "节点移动秒数", "节点生成间隔", "命运操作提示位置")))
BOUNDS = {key: (0, 1000) for key in DEFAULTS}
BOUNDS.update({P + "split": (0.3, 0.7), P + "travel_time": (0.1, 2.0),
               P + "birth_delay": (0.0, 0.8), P + "name_font": (8, 48),
               P + "info_font": (8, 40), P + "detail_font": (8, 32),
               P + "timeline_font": (8, 40), P + "node_radius": (2, 12),
               P + "timeline_step": (25, 110)})
metrics.register_layout(DEFAULTS, labels=LABELS, bounds=BOUNDS)
GOLD = (239, 190, 101)
GREEN = (103, 191, 163)
RED = (216, 113, 128)
DIM = (185, 173, 186)


# 作用：读取命运 HUD 的指定布局参数。
# 输入：name 名称。
# 输出：对应布局参数值。
def value(name):
    return metrics.LAYOUT[P + name]


# 作用：将文字截断到指定像素宽度并添加省略号。
# 输入：font 字体、text 文字、width 宽度。
# 输出：适配后的字符串。
def fit(font, text, width):
    if width <= 0:
        return ""
    if font.size(text)[0] <= width:
        return text
    while text and font.size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…" if text else ""


# 作用：维护公开状态栏和行动时间轴的展示动画。
# 输入：无。
# 输出：FateHud 实例。
class FateHud:
    # 作用：初始化场景或展示状态及所需资源。
    # 输入：无。
    # 输出：无（返回 None）。
    def __init__(self):
        self.seq = 0
        self.nodes = []
        self.current = None
        self.consumed = None
        self.serial = 0

    # 作用：生成带唯一编号和延迟的行动动画节点。
    # 输入：index 下标、delay 动画延迟。
    # 输出：包含编号、座位、位置及动画计时的节点字典。
    def _new(self, index, delay=0):
        self.serial += 1
        return {"id": self.serial, "index": index, "y": 0.0,
                "start": 0.0, "age": -delay, "born": True}

    # 作用：消费队列展示事件并同步时间轴节点。
    # 输入：game 对局对象。
    # 输出：无（返回 None）。
    def sync(self, game):
        events = game.queue_visual_events
        if self.seq and events and self.seq < events[0]["seq"] - 1:
            self.current = self._new(game.current)
            self.current["born"] = False
            self.nodes = [self._new(index, i * value("birth_delay"))
                          for i, index in enumerate(game.queue)]
            self.seq = game.queue_visual_seq
        for event in events:
            if event["seq"] <= self.seq:
                continue
            self.seq = event["seq"]
            kind = event["kind"]
            if kind == "initial":
                self.current = self._new(event["current"])
                self.current["born"] = False
                self.nodes = [self._new(index, i * value("birth_delay"))
                              for i, index in enumerate(event["queue"])]
            elif kind == "refill":
                self.nodes = [self._new(index, i * value("birth_delay"))
                              for i, index in enumerate(event["queue"])]
            elif kind == "insert":
                for node in self.nodes:
                    age = min(0.0, node["age"]) if node["born"] else 0.0
                    node.update(start=node["y"], age=age)
                self.nodes.insert(0, self._new(event["queue"][0]))
            elif kind == "consume":
                self.consumed = self.nodes.pop(0) if self.nodes else None
                for node in self.nodes:
                    age = min(0.0, node["age"]) if node["born"] else 0.0
                    node.update(start=node["y"], age=age)
            elif kind == "activate":
                self.current = self.consumed or self._new(event["current"])
                self.current.update(index=event["current"], born=False, y=0.0)
                self.consumed = None
        if (self.current is None or self.current["index"] != game.current
                or [node["index"] for node in self.nodes] != list(game.queue)):
            # A restored/test-injected state can bypass the journal entirely.
            self.current = self._new(game.current)
            self.current["born"] = False
            self.nodes = [
                self._new(index, i * value("birth_delay"))
                for i, index in enumerate(game.queue)
            ]

    # 作用：同步行动队列并按时间步插值节点位置。
    # 输入：game 对局对象、dt 时间步（秒）。
    # 输出：无（返回 None）。
    def update(self, game, dt):
        self.sync(game)
        duration = value("travel_time")
        for i, node in enumerate(self.nodes):
            node["age"] += max(0, dt)
            progress = max(0.0, min(1.0, node["age"] / duration))
            smooth = progress * progress * (3 - 2 * progress)
            node["y"] = node["start"] + (i + 1 - node["start"]) * smooth
            if progress >= 1:
                node["born"] = False

    # 作用：根据画布与牌桌位置计算状态栏和时间轴边界。
    # 输入：surface 绘制目标、cards。
    # 输出：状态栏与时间轴两个 Rect。
    def geometry(self, surface, cards):
        ui = metrics.Ui(*surface.get_size())
        width, height = surface.get_size()
        left = max(ui.px(76), ui.px(value("frame_left")))
        right = min(width - ui.px(76), width - ui.px(value("frame_right")))
        status = pygame.Rect(left, ui.px(value("top")), max(1, right-left),
                             max(1, ui.px(value("height"))))
        card_left = min((r.left for r in cards.values()), default=width//2)
        available = card_left - ui.px(value("timeline_gap")) - left
        timeline = pygame.Rect(left, max(status.bottom + ui.px(20), ui.px(value("timeline_top"))),
                               max(0, min(ui.px(value("timeline_width")), available)), 1)
        timeline.height = max(0, height - timeline.y - ui.px(100))
        return status, timeline

    # 作用：按指定位置和样式绘制文字。
    # 输入：surface 绘制目标、ui 布局缩放工具、text 文字、pos、width 宽度、size、color 颜色、identity 调试区域标识、keys 关联布局参数名、bold 粗体标记。
    # 输出：文字绘制区域的 pygame.Rect。
    def _text(self, surface, ui, text, pos, width, size, color, identity, keys, bold=False):
        font = ui.font(value(size), bold=bold)
        label = font.render(fit(font, str(text), width), True, color)
        rect = surface.blit(label, pos)
        metrics.region(surface, rect, P + identity, tuple(P + key for key in keys))
        return rect

    # 作用：绘制自己与其他玩家的公开状态。
    # 输入：surface 绘制目标、scene 场景对象。
    # 输出：无（返回 None）。
    def draw_status(self, surface, scene):
        ui = metrics.Ui(*surface.get_size())
        box, _ = self.geometry(surface, scene.rects)
        old_clip = surface.get_clip()
        surface.set_clip(box.clip(old_clip))
        keys = ("frame_left", "frame_right", "top", "height", "split", "gap")
        try:
            rows = scene.game.status_rows()
            own_index = scene.my_seat if scene.my_seat is not None else 0
            own = next(row for row in rows if row["index"] == own_index)
            split = box.x + int(box.w * value("split"))
            own_w = max(1, split-box.x-ui.px(value("gap")))
            name = own["name"] + (" · 当前行动" if own_index == scene.game.current else "")
            self._text(surface, ui, name, box.topleft, int(own_w*.38), "name_font", GOLD,
                       "own.name", keys + ("name_font",), True)
            self._text(surface, ui, f"HP {own['hp']} / {own['max_hp']}",
                       (box.x+int(own_w*.40), box.y+ui.px(3)), int(own_w*.27), "info_font", style.C_TEXT,
                       "own.hp", keys + ("info_font",))
            self._text(surface, ui, f"星辰 {own['dust']}",
                       (box.x+own_w-ui.px(82), box.y), ui.px(82), "name_font", GOLD,
                       "own.dust", keys + ("name_font",))
            bar = pygame.Rect(box.x, box.y+ui.px(31), own_w, max(2, ui.px(7)))
            pygame.draw.rect(surface, (59, 45, 65), bar)
            fill = bar.copy()
            fill.w = round(bar.w * max(0, own['hp']) / max(1, own['max_hp']))
            pygame.draw.rect(surface, GREEN if own['hp'] > own['max_hp']/3 else RED, fill)
            metrics.region(surface, bar, P + "own.bar", tuple(P+k for k in keys))
            slot_w = max(1, min(ui.px(60), own_w//6))
            for i, (number, upright) in enumerate(zip(own['slots'], own['upright'])):
                cell = pygame.Rect(box.x+i*(slot_w+ui.px(6)), box.y+ui.px(49), slot_w, ui.px(24))
                pygame.draw.rect(surface, (113, 82, 48), cell, 1)
                label = "—" if number is None else f"{number:02d}{'正' if upright else '逆'}"
                self._text(surface, ui, label, (cell.x+ui.px(5),cell.y+ui.px(2)), cell.w-ui.px(8),
                           "detail_font", DIM if number is None else GOLD if upright else RED,
                           f"own.slot.{i}", keys + ("detail_font",))
            buffs = []
            if own['damage_bonus']: buffs.append(f"下次伤害 +{own['damage_bonus']}")
            if own['free_peeks']: buffs.append(f"免费窥视 {own['free_peeks']}")
            if not own['alive']: buffs = ['已淘汰']
            offset = 3*(slot_w+ui.px(6))+ui.px(12)
            self._text(surface, ui, " · ".join(buffs), (box.x+offset, box.y+ui.px(52)),
                       own_w-offset, "detail_font", DIM, "own.buffs", keys + ("detail_font",))
            for i,row in enumerate(r for r in rows if r['index'] != own_index):
                x = split
                y = box.y + i * ui.px(value("opponent_step"))
                w = box.right - x
                col = DIM if not row['alive'] else GOLD if row['index']==scene.game.current else style.C_TEXT
                self._text(surface,ui,row['name'],(x,y),int(w*.18),"info_font",col,
                           f"other.{row['index']}.name",keys+("info_font","opponent_step"))
                hp=pygame.Rect(x+int(w*.20),y+ui.px(7),max(1,int(w*.23)),max(2,ui.px(5)))
                pygame.draw.rect(surface, (59, 45, 65), hp)
                filled = hp.copy()
                filled.w = round(hp.w * max(0, row['hp']) / max(1, row['max_hp']))
                pygame.draw.rect(surface,GREEN if row['hp']>row['max_hp']/3 else RED,filled)
                values = [f"{row['hp']}/{row['max_hp']}",f"星辰 {row['dust']}",
                          " ".join("—" if v is None else f"{v:02d}{'正' if u else '逆'}" for v,u in zip(row['slots'],row['upright']))]
                for j,(label,fraction,limit) in enumerate(zip(values,(.45,.61,.76),(.15,.14,.24))):
                    self._text(surface,ui,label,(x+int(w*fraction),y),int(w*limit),"detail_font",DIM,
                               f"other.{row['index']}.{j}",keys+("detail_font","opponent_step"))
        finally:
            surface.set_clip(old_clip)

    # 作用：绘制带移动动画的行动顺序时间轴。
    # 输入：surface 绘制目标、scene 场景对象。
    # 输出：无（返回 None）。
    def draw_timeline(self, surface, scene):
        self.sync(scene.game)
        ui = metrics.Ui(*surface.get_size())
        _, box = self.geometry(surface, scene.rects)
        if box.w <= ui.px(24) or box.h < ui.px(50):
            return
        old = surface.get_clip()
        surface.set_clip(box.clip(old))
        keys = ("frame_left", "frame_right", "timeline_top", "timeline_width",
                "timeline_gap", "timeline_step", "timeline_font", "node_radius",
                "travel_time", "birth_delay")
        try:
            self._text(surface, ui, '行动顺序', box.topleft, box.w, "detail_font",
                       GOLD, 'timeline.title', keys + ("detail_font",))
            x = box.x + ui.px(10)
            origin = box.y + ui.px(43)
            step = ui.px(value('timeline_step'))
            radius = max(2, ui.px(value('node_radius')))
            entries = ([dict(self.current, y=0, born=False)] if self.current else []) + self.nodes
            if entries:
                end = min(box.bottom - 1, origin + round(max(n['y'] for n in entries) * step))
                pygame.draw.line(surface, (112, 83, 51), (x, origin), (x, end), max(1, ui.px(2)))
            visible = 0
            for i, node in enumerate(entries):
                if node['age'] < 0 and node.get('born'):
                    continue
                y = origin + round(node['y'] * step)
                if y + ui.px(30) > box.bottom:
                    continue
                visible += 1
                row = scene.game.players[node['index']]
                active = i == 0
                color = GOLD if active else style.C_TEXT if row.alive else DIM
                pygame.draw.circle(surface, GOLD if active else (28, 19, 31), (x, y), radius)
                pygame.draw.circle(surface, GOLD if active else (128, 99, 66),
                                   (x, y), radius, max(1, ui.px(1)))
                if node['born']:
                    continue
                self._text(surface, ui, row.name, (x + ui.px(17), y - ui.px(12)),
                           box.right - x - ui.px(17), "timeline_font", color,
                           f"timeline.node.{node['id']}", keys, active)
                detail = ('已淘汰' if not row.alive else '当前' if active
                          else '下一位' if i == 1 else '等待')
                self._text(surface, ui, detail, (x + ui.px(17), y + ui.px(13)),
                           box.right - x - ui.px(17), "detail_font", DIM,
                           f"timeline.detail.{node['id']}", keys + ("detail_font",))
            if len(entries) > visible:
                self._text(surface, ui, f"+{len(entries) - visible} 待行动",
                           (box.x, box.bottom - ui.px(16)), box.w, "detail_font", DIM,
                           'timeline.more', keys + ("detail_font",))
        finally:
            surface.set_clip(old)
