# 玩法分类

按五个玩法大类组织：`judge/` 与 `agent/` 是不依赖 UI 的纯核心，`pygame/` 是界面适配层。
统一命令、输出事件、快照和无界面入口见 [新结构说明](../docs/architecture.md)。

- `classic/`：经典模式（经典单人 / 魔女 / 双人对战）；
- `three_spread/`：三牌阵（配对、放置与正逆位判定）；
- `fool_journey/`：愚者之旅（弹幕肉鸽，单机）；
- `tarot_race/`：塔罗竞速（单机 / 联机）；
- `fate_battle/`：命运对战（单机 + 房间组队开局）。

共享资源仍放在顶层的 `game/`、`net/`、`scoring/`、`debug/`、`tests/`。
竞速 / 命运的设置页是共享的：`game/scene_mode_setup.py`（三牌阵没有设置页，
固定 22 对 / 观察 3 秒）。
