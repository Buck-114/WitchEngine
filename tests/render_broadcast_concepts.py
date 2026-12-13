"""Render static announcement concepts over the existing Fate UI; no gameplay edits."""
import os
import sys
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pygame
from PIL import Image, ImageDraw, ImageFont
from game import assets, metrics
from modes.fate_battle.pygame.scene import FateBattleScene

OUT = ROOT / 'design' / 'fate_broadcast'
OUT.mkdir(parents=True, exist_ok=True)
pygame.init()
screen = pygame.display.set_mode((1440, 900))
scene = FateBattleScene(n=22, players=4, names=['玩家1', '玩家2', '玩家3', '玩家4'], seed=4)
scene.hud.update(scene.game, 2)
with patch.object(scene, '_draw_message'), patch.object(scene, '_draw_toast'):
    scene.draw(screen)
base = screen.copy()
pygame.image.save(base, str(OUT / 'existing_ui.png'))
GOLD = (241, 196, 112)
WHITE = (249, 240, 220)
DIM = (195, 182, 162)
GREEN = (126, 219, 181)
RED = (255, 145, 135)
BG = (23, 18, 28)
ui = metrics.for_screen(screen)


def text(s, value, size, xy, color=WHITE):
    im = ui.font(size, bold=True).render(value, True, color)
    assert im.get_width() <= 1260, value
    s.blit(im, im.get_rect(center=xy))


def plate(s, rect, alpha=244, border=GOLD):
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    layer.fill((*BG, alpha))
    s.blit(layer, rect)
    pygame.draw.rect(s, border, rect, 2)


def lines(s, y, width=900, color=GOLD):
    pygame.draw.line(s, color, (720-width//2, y), (720+width//2, y), 2)
    for x in (720-width//2, 720+width//2):
        pygame.draw.polygon(s, color, [(x,y-5),(x+5,y),(x,y+5),(x-5,y)])


def veil(s, alpha):
    v = pygame.Surface((1440, 690), pygame.SRCALPHA)
    v.fill((6, 5, 12, alpha))
    s.blit(v, (0, 140))


STATES = [
    ('round_start', '01 / 新轮次开始', '第 3 轮开始', '命运之轮再次转动', '轮次播报'),
    ('round_end', '02 / 本轮结束', '第 3 轮结束', '本轮行动已结算', '轮次播报'),
    ('turn', '03 / 玩家开始行动', '玩家3 开始行动', '当前行动者 · 玩家3', '行动播报'),
    ('damage', '04 / 普通伤害', '玩家3 → 玩家2', '造成 1 点伤害', '普通伤害'),
    ('upright', '05 / 正位效果触发', '过去 · 正位', '玩家3 恢复 2 点生命', '正位宣告'),
    ('judgment', '06 / 命运裁判触发', '命运裁判', '玩家3 对其余玩家各造成 5 点伤害', '裁判宣告'),
]
NAMES = [('A', '横幅播报', '沿用牌桌金边，横向铺开；宣告紧凑，节奏最快。'),
         ('B', '裁判铭牌', '双线铭牌与明确结果；信息层级最清楚，推荐。'),
         ('C', '塔罗宣告', '复用真实塔罗牌面；重大效果更有仪式感。')]


def damage(s, variant):
    # A tiny common toast replaces the existing message, without hiding cards.
    w = (580, 650, 600)[variant]
    rect = pygame.Rect(720-w//2, 123, w, 32)
    plate(s, rect, border=(154, 107, 90))
    text(s, '玩家3 → 玩家2    造成 1 点伤害', 21, rect.center, WHITE)
    text(s, '-1', 24, (1080, 52), RED)
    pygame.draw.line(s, RED, (720, 65), (1044, 65), 2)


def render(variant, state):
    key, label, title, subtitle, category = state
    for player in scene.game.players:
        player.hp = 16 if player.index == 2 else 20
    if key == 'damage':
        scene.game.players[1].hp = 19
    elif key == 'upright':
        scene.game.players[2].hp = 18
    elif key == 'judgment':
        for player in scene.game.players:
            if player.index != 2:
                player.hp = 15
    s = pygame.Surface((1440, 900))
    with patch.object(scene, '_draw_message'), patch.object(scene, '_draw_toast'):
        scene.draw(s)
    if key == 'damage':
        damage(s, variant)
        return s
    major = key in ('upright', 'judgment')
    accent = GREEN if key == 'upright' else GOLD
    if variant == 0:
        h = 236 if major else 156
        y = 450-h//2
        plate(s, pygame.Rect(170, y, 1100, h), 238, accent)
        lines(s, y+12, 1060, accent)
        lines(s, y+h-12, 1060, accent)
        if major:
            text(s, '命运裁判宣告' if key == 'upright' else '三牌位已满 · 命运裁判宣告', 20, (720,y+40),accent)
            text(s,title,44,(720,y+91),accent)
            text(s,subtitle,27,(720,y+149))
            text(s,'正位效果 · 立即插入一次行动' if key == 'upright' else '基础 2 + 正位 3 = 5 点伤害 / 每人',18,(720,y+193),DIM)
        else:
            text(s,title,44,(720,430))
            text(s,subtitle,20,(720,479),DIM)
    elif variant == 1:
        veil(s, 75 if major else 30)
        h = 304 if major else 192
        rect = pygame.Rect(310,450-h//2,820,h)
        plate(s,rect,250,accent)
        pygame.draw.rect(s,(115,93,61),rect.inflate(-14,-14),1)
        text(s, '命运裁判宣告' if major else category,20,(720,rect.y+36),accent)
        lines(s,rect.y+62,640,accent)
        text(s,title,44,(720,rect.y+105),accent if major else WHITE)
        if major:
            text(s,subtitle,26,(720,rect.y+163))
            text(s,'正位生效 · 追加一次行动' if key=='upright' else '基础 2  +  正位 3  +  组合 0',20,(720,rect.y+207),DIM)
            text(s,'生命 +2' if key=='upright' else '玩家1 −5     玩家2 −5     玩家4 −5',24,(720,rect.y+259),GREEN if key=='upright' else RED)
        else:
            text(s,subtitle,20,(720,rect.y+153),DIM)
    else:
        veil(s,100 if major else 35)
        if not major:
            # Unframed centered announcement; only the central text receives a scrim.
            panel=pygame.Surface((880,190),pygame.SRCALPHA)
            panel.fill((14,10,22,226))
            s.blit(panel,(280,355))
            lines(s,365,780)
            text(s,category,18,(720,391),GOLD)
            text(s,title,48,(720,446))
            text(s,subtitle,20,(720,497),DIM)
            lines(s,535,780)
        else:
            panel=pygame.Rect(220,268,1000,364)
            plate(s,panel,247,accent)
            art=assets.get_front_surface(assets.DECK_TAROT,3 if key=='upright' else 21,(150,255))
            assert art is not None
            s.blit(art,(266,322))
            pygame.draw.line(s,accent,(448,299),(448,601),1)
            cx=828
            text(s,'命运裁判宣告',20,(cx,310),accent)
            text(s,title,46,(cx,368),accent)
            if key=='upright':
                text(s,'玩家3 · 过去牌位',24,(cx,427))
                text(s,'生命 +2',38,(cx,480),GREEN)
                text(s,'正位生效 · 立即追加一次行动',20,(cx,542),DIM)
            else:
                text(s,'宣告者 · 玩家3',24,(cx,425))
                text(s,'其余玩家各受 5 点伤害',32,(cx,477),RED)
                text(s,'基础 2 + 正位 3  /  三牌位结算后清空',18,(cx,535),DIM)
                text(s,'玩家1 −5    玩家2 −5    玩家4 −5',20,(cx,579),WHITE)
    return s

fontfile='C:/Windows/Fonts/msyh.ttc'
def pf(n): return ImageFont.truetype(fontfile,n)
all_frames=[]
for idx,(code,name,desc) in enumerate(NAMES):
    sheet=Image.new('RGB',(1968,2118),(17,17,22))
    d=ImageDraw.Draw(sheet)
    d.text((32,24),f'{code}  {name}',font=pf(38),fill=GOLD)
    d.text((32,82),desc,font=pf(22),fill=(211,210,215))
    for i,state in enumerate(STATES):
        frame=render(idx,state)
        dest=OUT/f'{code}_{state[0]}.png'
        pygame.image.save(frame,str(dest))
        image=Image.open(dest).convert('RGB')
        x=24+(i%2)*972
        y=145+(i//2)*650
        d.text((x,y),state[1],font=pf(25),fill=(235,234,240))
        sheet.paste(image.resize((948,592),Image.Resampling.LANCZOS),(x,y+42))
        if state[0]=='judgment': all_frames.append(image)
    sheet.save(OUT/f'{code}_overview.png')
# One comparison sheet keeps the major-event contrast at full-width legibility.
compare=Image.new('RGB',(1440,2892),(17,17,22))
d=ImageDraw.Draw(compare)
for i,((code,name,desc),image) in enumerate(zip(NAMES,all_frames)):
    y=i*964
    d.text((24,y+12),f'{code} / {name} · 命运裁判',font=pf(30),fill=GOLD)
    compare.paste(image,(0,y+64))
compare.save(OUT/'comparison.png')
pygame.quit()
print(f'Created 18 full-size state images, 3 overview sheets and comparison in {OUT}')
