"""测试：愚者之旅 UI / 自动追踪弹 / 冲刺 / 通关间隙与平衡位置。"""
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame


def check_scene():
    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    from modes.fool_journey.pygame.scene import FoolJourneyScene
    scene = FoolJourneyScene()
    scene.update(1 / 60)
    scene.draw(screen)

    # J：向前连射，不追踪
    scene.player.facing = (0.0, -1.0)
    scene.player.fire_cd = 0
    scene._fire()
    assert scene.bullets, "J 没有打出子弹"
    bullet = scene.bullets[-1]
    assert bullet.friendly
    assert bullet.vy < 0 and abs(bullet.vx) < 50, "子弹不是向前直线"
    before = (bullet.x, bullet.y)
    scene.update(0.05)
    assert (bullet.x, bullet.y) != before, "子弹没有移动"

    # 敌人弹幕：Boss 会发射追踪弹
    for _ in range(240):
        scene.update(1 / 60)
        scene.draw(screen)
        if any(not b.friendly for b in scene.bullets):
            break
    assert any(not b.friendly for b in scene.bullets), "敌人没有发射弹幕"

    # K 长按：本体缩小、速度变快、伤害降低
    scene._k_down()
    scene.update(0.3)
    assert scene.player.small and scene.player.radius == 7
    assert scene.player.speed > 268
    scene._k_up()
    assert not scene.player.small and scene.player.radius == 12

    # K 点按：进入格挡窗口
    scene._k_down()
    scene._k_up()
    assert scene.player.parry_time > 0, "点按没有格挡窗口"

    # 格挡本身不弹文字，只有格挡成功才弹
    from modes.fool_journey.pygame.scene import PINK
    scene.texts.clear()
    scene.player.parry_cd = 0
    scene.player.parry_time = 0
    scene._k_down()
    scene._k_up()
    assert not any("格挡" in text["text"] for text in scene.texts)
    scene._bullet(scene.player.x, scene.player.y, 0.0, 0.0, PINK)
    scene._collide()
    assert any("格挡!" in text["text"] for text in scene.texts)

    # 死亡 / 重开
    scene.player.hp = 1
    scene.player.invuln = 0
    scene._collide()
    scene.draw(screen)
    print("fool journey: all passed")


def check_transition():
    """通关间隙：清弹幕 → 回平衡位置（下 1/3）→ 间隙可行动 → W 推背景 → 恢复。"""
    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    from modes.fool_journey.pygame.scene import (
        BALANCE_X, BALANCE_Y, CARD, INTRO_TIME, LEFT, PURPLE, RIGHT,
        TABLE_FRAME, FoolJourneyScene)

    class Keys:
        def __init__(self, held=()):
            self.held = set(held)

        def __getitem__(self, key):
            return key in self.held

    real_get_pressed = pygame.key.get_pressed
    scene = FoolJourneyScene()
    try:
        scene.update(1 / 60)

        # 两侧 UI 与卡牌上下、内沿完全对齐；外端仍在桌布金框内
        assert LEFT.top == CARD.top and LEFT.bottom == CARD.bottom
        assert RIGHT.top == CARD.top and RIGHT.bottom == CARD.bottom
        assert LEFT.right == CARD.left and RIGHT.left == CARD.right
        assert LEFT.left >= TABLE_FRAME.left
        assert RIGHT.right <= TABLE_FRAME.right

        scene.player.fire_cd = 0
        scene._fire()
        scene._bullet(720, 300, math.pi / 2, 120, PURPLE)
        assert len(scene.bullets) >= 3

        # 清空一间：弹幕立即消失，玩家自动回到平衡位置（下 1/3）
        for enemy in scene.enemies:
            enemy.hp = 0
        scene.player.x, scene.player.y = 900.0, 210.0
        pygame.key.get_pressed = lambda: Keys()
        scene.update(1 / 60)
        assert scene.phase == "clear", scene.phase
        assert not scene.bullets, "通关后没有清空弹幕"
        for _ in range(24):
            scene.update(1 / 60)
        assert scene.player.x == BALANCE_X
        assert scene.player.y == BALANCE_Y
        assert scene.scroll == 0.0

        # 间隙不作行为禁止：J / K / U 都能用
        scene.player.fire_cd = 0
        before = len(scene.bullets)
        scene._fire()
        assert len(scene.bullets) > before, "间隙里不能开火"
        scene._k_down()
        scene.update(1 / 60)
        assert scene.player.k_down
        pygame.key.get_pressed = lambda: Keys((pygame.K_j,))
        before = len(scene.bullets)
        scene.update(0.3)
        assert len(scene.bullets) > before, "间隙里按住 J 没有连射"
        pygame.key.get_pressed = lambda: Keys()
        scene._k_up()
        assert not scene.player.k_down and not scene.player.small
        scene.player.mp = 50
        scene.player.ult_cd = 0
        before = len(scene.bullets)
        scene._ultimate()
        assert len(scene.bullets) > before, "间隙里不能放命运组"
        scene.bullets.clear()

        # 平衡位置按 W：后移背景，玩家不前进
        pygame.key.get_pressed = lambda: Keys((pygame.K_w,))
        for _ in range(12):
            scene.update(1 / 60)
        assert scene.scroll > 0
        assert scene.player.y == BALANCE_Y

        # S 只正常后退，不移动背景
        scroll_before = scene.scroll
        pygame.key.get_pressed = lambda: Keys((pygame.K_s,))
        for _ in range(10):
            scene.update(1 / 60)
        assert scene.player.y > BALANCE_Y
        assert scene.scroll == scroll_before, "S 不应移动背景"

        # 从下方按 W：先正常走到平衡位置，站上去后再按 W 才推背景
        pygame.key.get_pressed = lambda: Keys((pygame.K_w,))
        walk = 0
        while scene.player.y > BALANCE_Y + 0.01 and walk < 200:
            scene.update(1 / 60)
            walk += 1
        assert scene.player.y == BALANCE_Y
        scroll_before = scene.scroll
        for _ in range(6):
            scene.update(1 / 60)
        assert scene.scroll > scroll_before

        # 间隙里横向移开，进入下一关后 x 不应被强行拉回中央
        pygame.key.get_pressed = lambda: Keys((pygame.K_d,))
        for _ in range(10):
            scene.update(1 / 60)
        x_before_enter = scene.player.x
        assert x_before_enter > BALANCE_X + 20

        # 推到底：进入下一关，保留 x；WS 恢复为移动
        pygame.key.get_pressed = lambda: Keys((pygame.K_w,))
        for _ in range(200):
            scene.update(1 / 60)
            if scene.phase == "play":
                break
        assert scene.phase == "play" and scene.room_index == 1
        assert scene.scroll == 0.0
        assert abs(scene.player.x - x_before_enter) < 0.01, (
            scene.player.x, x_before_enter)
        assert scene.player.y == BALANCE_Y
        assert scene.intro_timer > 0, "进入下一关后没有倒计时"

        # 倒计时期间敌人冻结
        boss_x = scene.boss.x
        pygame.key.get_pressed = lambda: Keys()
        for _ in range(10):
            scene.update(1 / 60)
        assert scene.boss.x == boss_x
        assert scene.intro_timer < INTRO_TIME

        # 倒计时结束后敌人恢复行动
        scene.intro_timer = 0.01
        scene.update(0.02)
        fire_cd = scene.boss.fire_cd
        scene.update(0.02)
        assert scene.boss.fire_cd < fire_cd

        pygame.key.get_pressed = lambda: Keys((pygame.K_w,))
        for _ in range(6):
            scene.update(1 / 60)
        assert scene.player.y < BALANCE_Y, "下一关 WS 没有恢复移动"

        # 最后一间：没有下一张牌，稍后直接结算
        scene._enter_room(77)
        for enemy in scene.enemies:
            enemy.hp = 0
        scene.update(1 / 60)
        assert scene.phase == "clear"
        for _ in range(90):
            scene.update(1 / 60)
        assert scene.victory and scene.phase == "done"
    finally:
        pygame.key.get_pressed = real_get_pressed
    print("fool journey transition: all passed")


def check_spread_layout():
    """三牌阵：默认尺寸下展开留小缝；过窄时按顺序堆叠。"""
    pygame.init()
    screen = pygame.display.set_mode((1440, 900))
    from modes.fool_journey.pygame.scene import (
        CARD_EDGE, CARD_MIN_W, FoolJourneyScene)

    scene = FoolJourneyScene()
    scene.draw(screen)
    panel = scene.left_panel
    width, _, centers, _ = scene._spread_metrics(panel)
    lefts = [center - width / 2 for center in centers]
    assert lefts[0] >= panel.x + CARD_EDGE - 1
    assert lefts[-1] + width <= panel.right - CARD_EDGE + 1
    for first, second in zip(lefts, lefts[1:]):
        assert first + width < second, "默认尺寸下三张牌不应堆叠"
    assert abs(centers[1] - panel.centerx) < 1

    narrow = pygame.Rect(0, 32, 250, 800)
    width, _, centers, _ = scene._spread_metrics(narrow)
    assert width == CARD_MIN_W
    assert centers[1] - centers[0] < width, "过窄时应按顺序堆叠"
    print("fool journey spread: all passed")


def check_responsive():
    """窗口变宽时，左右栏外端应拉伸到金框内沿，内端贴住卡牌。"""
    pygame.init()
    pygame.display.set_mode((1440, 900))
    from game.presentation import Presentation, activate, deactivate
    from modes.fool_journey.pygame.scene import CARD, FoolJourneyScene

    window = pygame.Surface((1920, 1080))
    presentation = Presentation(window)
    activate(presentation)
    try:
        scene = FoolJourneyScene()
        scene.draw(presentation.canvas)
        left, right = scene.left_panel, scene.right_panel
        # 16:9 时金框落在画布外沿，左右栏应铺到画布两端
        assert left.left == 0, left
        assert right.right == 1440, right
        assert left.right == CARD.left and right.left == CARD.right
        assert left.top == CARD.top and left.bottom == CARD.bottom
    finally:
        deactivate()
    print("fool journey responsive: all passed")


if __name__ == "__main__":
    check_scene()
    check_transition()
    check_spread_layout()
    check_responsive()
