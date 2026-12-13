"""Independent layout registration for the room player list."""
from game import metrics


DEFAULTS = {
    "room.players.right": 24,
    "room.players.y": 230,
    "room.players.width": 300,
    "room.players.height": 610,
    "room.players.title_x": 14,
    "room.players.title_y": 8,
    "room.players.title_font": 15,
    "room.players.header_x": 0,
    "room.players.header_y": 32,
    "room.players.header_font": 13,
    "room.players.info_x": 0,
    "room.players.info_y": 52,
    "room.players.info_font": 15,
    "room.players.row_step": 26,
    "room.players.role_x": 14,
    "room.players.nick_x": 76,
    "room.players.status_x": 214,
    "room.players.column_gap": 6,
}
LABELS = {
    "room.players.right": "玩家栏右侧距离",
    "room.players.y": "玩家栏顶部位置",
    "room.players.width": "玩家栏宽度",
    "room.players.height": "玩家栏高度",
    "room.players.title_x": "玩家标题 X",
    "room.players.title_y": "玩家标题 Y",
    "room.players.title_font": "玩家标题字号",
    "room.players.header_x": "玩家表头 X 偏移",
    "room.players.header_y": "玩家表头 Y",
    "room.players.header_font": "玩家表头字号",
    "room.players.info_x": "玩家信息 X 偏移",
    "room.players.info_y": "玩家信息首行 Y",
    "room.players.info_font": "玩家信息字号",
    "room.players.row_step": "玩家信息行距（最小行高）",
    "room.players.role_x": "玩家身份列 X",
    "room.players.nick_x": "玩家昵称列 X",
    "room.players.status_x": "玩家状态列 X",
    "room.players.column_gap": "玩家列间留白",
}
BOUNDS = {key: (-400, 2000) for key in DEFAULTS}
BOUNDS.update({
    "room.players.right": (0, 1400),
    "room.players.width": (100, 1200),
    "room.players.height": (80, 900),
    "room.players.title_font": (8, 72),
    "room.players.header_font": (8, 72),
    "room.players.info_font": (8, 72),
    "room.players.row_step": (0, 160),
    "room.players.column_gap": (0, 80),
})
metrics.register_layout(DEFAULTS, labels=LABELS, bounds=BOUNDS)
