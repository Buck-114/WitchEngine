# 愚者之旅 · 弹幕肉鸽

## Architecture

- `judge/game.py`: standard-library-only simulation, entities, movement, combat,
  room progression, semantic commands, detached snapshots and event output.
- `judge/rooms.py`: UI-independent 78-room catalogue.
- `agent/__init__.py`: `ForwardAgent`, a deterministic baseline that fires and
  advances after a room is cleared; it does not promise to win.
- `pygame/scene.py`: keyboard mapping, asset loading, rendering, and animation
  effects driven by the core's events. `scene.game` owns the simulation.
- `pygame/rooms.py`: compatibility re-export; the authoritative catalogue is
  under `judge`. Existing scene entity imports and legacy state access remain
  supported during migration.

Headless example (no Pygame or assets required):

```python
from modes.fool_journey.judge import FoolJourneyGame
from modes.protocol import Command
from modes.session import ModeSession

session = ModeSession(FoolJourneyGame(seed=7))
result = session.dispatch(Command("tick", {
    "dt": 1 / 60, "held": ["left", "fire"],
}))
print(result.snapshot["player"]["hp"])
print([event.kind for event in result.events])
```

Commands are `tick`, `fire`, `guard_down`, `guard_up`, `ultimate`, and
`restart`. `tick` accepts finite non-negative `dt` and a `held` collection of
`up`, `down`, `left`, `right`, and `fire`. Key releases are represented by
removing held actions; guard release is the explicit `guard_up` command.
Snapshots and event payloads are JSON-compatible detached data. Events include
room changes, attacks, damage, defeat, terminal results and presentation
feedback (`particle`, `text`, `parry`). The core performs no drawing, asset
loading, keyboard polling, filesystem IO or network IO.

Use an explicit seed for reproducibility. `restart` resets world state but
continues the RNG stream, preserving the original game's behavior. Identical
seeds and complete command traces, including restarts, reproduce identical
results; constructing a new game with the seed starts the original stream.
The default `seed=None` retains the legacy module-level RNG behavior. Feedback
particle parameters consume the same RNG stream to preserve existing draw
order; their animation and lifetime updates belong to the adapter.

Verification:

```bash
python -B tests/test_fool_journey_core.py
python -B tests/test_fool_journey.py
```


运行：

```bash
python -m modes.fool_journey.pygame
```

## 界面

- **中间**：塔罗牌，与左右栏同高；整体上移，底边露出桌布金框；牌面即战场；
- **左右两栏**：与卡牌上下对齐、内沿贴住卡牌；外端随窗口比例拉伸到桌布金框内沿（内容尺寸不变，仅调整间距，HP/MP 条拉伸）；
- **左上**：HP / MP；
- **左中**：主三牌阵（大阿卡纳）+ 副三牌阵（小阿卡纳）；三张牌按栏宽自动分配大小，默认留小缝，过窄时按 1→2→3 顺序堆叠；
- **左下**：WASD 移动；移动提示写在键帽左侧；
- **右上**：星尘（代币）；
- **右中**：攻击 / 速度 / 暴击 / 护甲 / 连击；
- **右下**：J 攻击、K 格挡/缩小、U 命运组、Tab 状态、Esc 退出；
- **牌面顶部**：Boss 名称、血条；通关间隙显示「下一关：XX」横幅。

## 操作

| 键 | 功能 |
|---|---|
| WASD | 移动（八方向） |
| W / S（通关间隙） | W 前进；站在平衡位置（下 1/3）时按 W 改为下推背景、露出下一关；S 只正常后退，不移动背景 |
| J（按住） | 向上连射，纯弹幕，不追踪 |
| K（点按） | 格挡：可消掉粉色特殊弹 / 与粉色场景物交互；只有格挡成功才显示文字 |
| K（长按） | 本体缩小、移速变快、伤害降低（茶杯头空战式） |
| U | 命运组（消耗 25 MP，环形弹 + 追踪弹） |
| R | 死亡 / 通关后重开 |
| Esc | 退出 |

## 房间切换

- 清空一间后先清掉所有弹幕，玩家自动回到平衡位置（下 1/3 处）；
- 间隙里不禁止操作：J / K / U 和移动都可用；
- W/S 仍是前进 / 后退：站在平衡位置时按 W，玩家不再前进，改为把背景整体向下推、露出下一关；S 只会正常后退，不移动背景；
- 下一关牌面完全露出后**立刻**进入新房间：只把 y 拉回平衡位置，**不再强行把 x 拉回中央**；
- 进入后播放 3 秒倒计时，敌人冻结不动；「下一关：XX」横幅位于 3/4 卡牌高度、宽约 1/4 卡牌高度，倒计时结束后开战。

## 当前原型范围

- 主角、小怪、Boss 均为占位模型（程序绘制）；
- 玩家子弹自动追踪最近敌人；
- 小怪 / Boss 弹幕自动追踪玩家；
- 三牌阵、属性、星尘为界面数据，尚未接入真正的牌义/命运组；
- 设计文档：`docs/fool_journey_roguelike.md`。
