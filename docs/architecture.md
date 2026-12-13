# 模式分层与输入输出接口

## 依赖方向

```text
命令行 / 评测策略 / pygame 输入 / 联机消息
                    |
                Command
                    |
          ModeSession / 模式 handle
                    |
         judge 游戏状态 + 规则 + agent
                    |
       Transition(value, events, snapshot)
                    |
          ModePresenter / 专用 UI 适配
                    |
          翻牌、移除、提示、特效、绘制
```

规则与 agent 不依赖 pygame，不读取窗口、鼠标或键盘，不创建 Surface/Rect。
UI 将操作翻译为语义命令，负责显示时间与动画队列。输入输出协议不是网络鉴权协议：
远程座位权限、消息去重和重连仍由现有网络适配层处理。

## 目录

```text
modes/
  protocol.py          Command / Event / Transition 数据对象
  session.py           卡牌模式命令白名单、公开快照和领域事件
  registry.py          延迟加载所有模式的纯核心工厂
  evaluation.py        有命令数上限的无界面策略评测
  __main__.py          JSON Lines 命令行接口
  presentation.py      输出事件到动画提示的映射，不导入 pygame
  cards.py             牌值与牌面编号转换
  memory.py            不依赖图形的共享卡牌记忆
  classic/
    judge/game.py      MainGame / WitchGame（原 controller 的唯一实现）
    judge/judge.py     数组、选位、配对合法性评测
    judge/ports.py     玩家与魔女端口，支持注入远程端口
    agent/            手动输入、贪心、记忆与难度策略
    pygame/           场景、绘制、动画、输入适配
  three_spread/
    judge/game.py      配对、待放置牌、正逆位、三牌阵完成判定
    agent/            空位选择策略
    pygame/scene.py    槽位点击、牌阵绘制、结果停留时间
  tarot_race/
    judge/game.py      命运牌、交替回合、分数、胜负
    agent/            可复用玩家策略接口
    pygame/           命运开场、月相 HUD、场景与联机适配
  fate_battle/
    judge/            行动队列、技能、伤害、牌位、记忆、特性
    agent/            基于可见记忆的机器人
    pygame/           卡牌与行动动画、广播、HUD、输入适配
  fool_journey/
    judge/game.py      世界坐标模拟、移动、弹幕、碰撞、关卡与胜负
    judge/rooms.py     关卡数据
    agent/            语义行动基线策略
    pygame/scene.py    键位映射、资源、绘制及事件驱动特效
```

经典单次/完全配对、人类魔女及经典双人联机共用经典核心与可注入端口，
不是另外复制一份规则。经典旧 controller 路径、愚者旧 rooms 路径保留兼容导出，
其中不保留重复实现。兼容入口不视作死代码。

## Python 接口

```python
from modes.registry import create_session
from modes.protocol import Command

session = create_session('classic', n=8, mode='full', seed=42)
first = session.dispatch(Command('pick', {'position': 1}))
second = session.dispatch(Command('pick', {'position': 2}))
settled = session.dispatch(Command('settle'))
print(settled.to_dict())
```

工厂名称：`classic`、`witch`、`three_spread`、`tarot_race`、`fate_battle`、
`fool_journey`。构造参数沿用各核心签名；经典 `mode` 仍是 `single` / `full`。

`Transition.value` 保留原方法返回值，便于兼容现有调用；`events` 给适配器；
`snapshot` 是脱离内部可变对象的公开状态。普通快照不包含隐藏整副牌。
本地可信调试可调用 `session.snapshot(debug=True)`；不要把调试视图发给玩家策略。
数据对象可转为 JSON，但字段内的 dict 不是深度不可变对象，调用者不得将其作为共享可写状态。

卡牌常用命令：`pick(position)`、`settle()`；竞速与命运另有 `auto_pick()`。
魔女：`ai_pick()`、`choose_swap(target)`、`reveal()`、`settle()`、`begin_turn()`。
三牌阵：成功配对后 `place(index)`。命运：`choose_slot(index)`、`choose_target(index)`、
`skill_push()`、`skill_peek(position)`、`skill_heal()`、`skill_shuffle()`、
`complete_action()`。命令是否可执行仍由模式状态与规则检查，不是白名单即代表随时合法。

愚者之旅使用显式时间输入，不读取系统时钟：

```python
session = create_session('fool_journey', seed=42)
result = session.dispatch(Command('tick', {'dt': 1 / 60, 'held': ['up', 'fire']}))
```

愚者 `seed` 相同且命令序列相同可复现；`restart` 重置世界而继续随机流，
不会隐式回到初始种子。旧 UI 默认随机源行为保留。为兼容已有视觉效果，核心仍保留
部分颜色 token 与计时数字作为可序列化数据，但不调用图形 API。

## 调试窗口纯 I/O 面板

运行 `python -m debug.window`，切换到“全模式纯 I/O”页签即可从工厂选择六种模式。
填写构造参数 JSON（默认 `{"seed": 0}`）并创建会话；面板展示可用命令、公开快照，
并接受单条 `{"kind": "...", "payload": {...}}` 命令。每次执行显示 Transition 和命令历史。
面板直接调用 `ModeSession`，不创建场景、不依赖 pygame 动画；原“经典评测机”页签保留。

## JSON Lines 与评测

```powershell
'{"kind":"pick","payload":{"position":1}}' | python -m modes classic
```

启动输出一行公开快照；之后每行输入一个命令，输出一个 Transition 或错误对象。
不自动读写 UI 配置、不启动窗口。错误结果不是事务回滚保证，应只发送合法状态下的命令。

```python
from modes.evaluation import evaluate
from modes.fool_journey.agent import ForwardAgent

# 连续模拟示例；卡牌策略应根据 phase 发 pick / settle / place 等命令。
agent = ForwardAgent()
result = evaluate('fool_journey', agent.choose,
                  seed=42, max_commands=600)
print(result.finished, result.commands)
```

评测达到命令数上限时返回 `finished=False`，不把超时误判为失败或胜利。
现有经典 `python -m modes.classic.judge` 批量评测仍可使用。

## 动画与时序

`card_revealed` 对应翻牌，`pair_resolved` 表示配对结算，`cards_removed` 对应移除，
`score_changed` / `turn_changed` / `slots_changed` / `game_over` 对应各自 UI 提示。
评测机可能在第二次揭示时已标记配对移除，适配协议在显式 `settle` 时发出移除提示，
避免尚未看清牌面就消失。计时、缓动、卡牌透明度与绘制顺序留在 UI。
竞速保留成功配对立即消失、最终一对先消失再显示结果、固定 D1 魔女。

命运现有带序号事件仍供广播系统消费，统一接口也将新增记录作为 `domain_event` 返回。
其延迟换回合使用 `complete_action` 明确确认，不能用 UI 定时器直接修改行动队列。
愚者适配器消费粒子、文字、格挡等事件创建视觉对象，不在绘制时进行伤害判定。

## 已清理的重复与死代码

经典旧 controller、愚者旧关卡数据和旧 CardMemory 路径改为兼容导出，删除重复实现。
三牌阵移除了无调用的 `_make_rects`、`_slot_rects`、`_draw_slots`、`_draw_header`、
`_draw_message`，以及相关布局常量和未使用导入。共享经典 UI 的超时随机选位已移到核心，
不再在场景内重复选择逻辑。已导出的旧 Agent 和仍影响随机序列的字段没有仅凭名称删除。

## 兼容与验证

录像记录器保留为可选注入端口：核心只调用该对象的方法，不导入 UI 或存储实现。
这保证原有录像事件顺序及联机等待 `None` 的协议不被一次性改写。
网络测试覆盖模拟端口，不等同于真实多端在线长时间测试。

主要回归命令：

```powershell
python -B -m unittest tests.test_modes_headless tests.test_mode_protocol tests.test_fool_journey_core
python -B tests/test_core.py
python -B tests/test_agents.py
python -B tests/test_game.py
python -B tests/test_net.py
python -B tests/test_replay.py
python -B tests/test_fool_journey.py
```

`test_modes_headless` 在独立解释器里禁止导入 pygame、game UI 包及各模式 pygame 包，
然后构造所有模式并执行命令。这比仅设置 SDL dummy 更严格：验证真正无 UI 依赖。

本次重构使用 SDL dummy 逐文件运行整个 `tests/test_*.py`，30 个测试文件均退出成功。
涵盖现有玩法、联机模拟、录像、Agent golden traces、布局和新增核心协议检查。
调试窗口纯 I/O 适配另有 `test_debug_io.py` 覆盖六种模式。
未做真实多机联网长测；愚者没有覆盖任意长度战斗的旧新版本逐帧 golden 对照。
