"""Round/turn transition artwork on the existing UI; static concepts only."""
import os
import sys
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import pygame
from PIL import Image, ImageDraw, ImageFont
from game import metrics
from modes.fate_battle.pygame.scene import FateBattleScene
OUT=ROOT/'design'/'fate_turn_broadcast'
OUT.mkdir(parents=True,exist_ok=True)
pygame.init()
pygame.display.set_mode((1440,900))
scene=FateBattleScene(n=22,players=4,names=['玩家1','玩家2','玩家3','玩家4'],seed=4)
scene.hud.update(scene.game,2)
ui=metrics.Ui(1440,900)
GOLD=(240,193,109)
WHITE=(249,239,218)
DIM=(194,182,166)
MUTED=(124,96,57)
GREEN=(126,219,181)


def text(s,t,size,pos,color=WHITE):
    im=ui.font(size,bold=True).render(t,True,color)
    assert im.get_width()<950
    s.blit(im,im.get_rect(center=pos))


def plate(s,r):
    p=pygame.Surface(r.size,pygame.SRCALPHA)
    p.fill((20,17,26,246))
    s.blit(p,r)


def corners(s,r,c=GOLD):
    pygame.draw.rect(s,MUTED,r,1)
    pygame.draw.rect(s,c,r.inflate(-10,-10),1)
    for sx,sy in ((1,1),(-1,1),(1,-1),(-1,-1)):
        x=r.left if sx==1 else r.right
        y=r.top if sy==1 else r.bottom
        pts=[(x,y+sy*28),(x,y+sy*8),(x+sx*8,y+sy*8),(x+sx*8,y),(x+sx*28,y)]
        pygame.draw.lines(s,c,False,pts,3)
        pygame.draw.rect(s,c,(x+sx*14-2,y+sy*14-2,4,4))


def pixel_mark(s,x,y,end=False):
    if end:
        pts=[(x-13,y),(x-3,y+10),(x+17,y-12)]
        pygame.draw.lines(s,GOLD,False,pts,5)
    else:
        for dx,dy in ((0,0),(-8,0),(8,0),(0,-8),(0,8),(0,-16),(0,16),(-16,0),(16,0)):
            pygame.draw.rect(s,GOLD,(x+dx-3,y+dy-3,6,6))


states=[('start','轮次开始','第 3 轮开始','行动顺序已更新'),
        ('end','轮次结束','第 3 轮结束','本轮行动已结算'),
        ('turn','玩家行动','玩家3 开始行动','当前行动者 · 玩家3')]
names=['阶梯横幅','像素徽章','轻量中轴']
descriptions=['C2 边框压缩成窄横幅，信息直接，遮挡较少。',
              '像素徽章与居中标题组合，轮次切换更有仪式感。',
              '减去完整外框，只保留中轴与阶梯端点，适合高频行动播报。']


def render(variant,state):
    key,label,title,sub=state
    s=pygame.Surface((1440,900))
    with patch.object(scene,'_draw_message'),patch.object(scene,'_draw_toast'):
        scene.draw(s)
    if variant==0:
        r=pygame.Rect(260,375,920,150)
        plate(s,r)
        corners(s,r)
        pygame.draw.line(s,MUTED,(430,401),(430,499),1)
        text(s,'行动' if key=='turn' else '轮次',18,(350,412),DIM)
        text(s,'03' if key!='turn' else 'P3',38,(350,462),GOLD)
        text(s,title,40,(795,431),GOLD if key=='start' else WHITE)
        text(s,sub,19,(795,482),DIM)
    elif variant==1:
        r=pygame.Rect(360,348,720,204)
        plate(s,r)
        corners(s,r)
        accent = GOLD if key != 'end' else (174, 146, 99)
        badge_points = [(686,312),(754,312),(766,324),(766,368),
                        (754,380),(686,380),(674,368),(674,324)]
        pygame.draw.polygon(s,(20,17,26),badge_points)
        pygame.draw.polygon(s,accent,badge_points,3)
        inner = [(690,319),(750,319),(759,328),(759,364),
                 (750,373),(690,373),(681,364),(681,328)]
        pygame.draw.polygon(s,MUTED,inner,1)
        text(s,'P3' if key=='turn' else '03',30,(720,345),accent)
        for x in (660,780):
            pygame.draw.rect(s,accent,(x-3,343,6,6))
        text(s,'第 3 轮' if key=='turn' else '轮次交替',17,(720,402),DIM)
        text(s,title,42,(720,451),GOLD if key=='start' else WHITE)
        text(s,sub,19,(720,505),DIM)
    else:
        r=pygame.Rect(360,402,720,96)
        plate(s,r)
        # Open-ended pixel rules retain the chosen stepped border language.
        for y,sy in ((402,1),(498,-1)):
            pygame.draw.line(s,MUTED,(385,y),(1055,y),1)
            for x,sx in ((360,1),(1080,-1)):
                pygame.draw.lines(s,GOLD,False,[(x,y+sy*22),(x,y+sy*6),(x+sx*10,y+sy*6),(x+sx*10,y),(x+sx*54,y)],3)
        text(s,title,40,(720,450),GOLD if key=='start' else WHITE)
    return s

font=lambda n:ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',n)
for v,name in enumerate(names):
    sheet=Image.new('RGB',(1440,2940),(17,17,22))
    d=ImageDraw.Draw(sheet)
    d.text((24,15),f'T{v+1} / {name}',font=font(34),fill=GOLD)
    d.text((24,65),descriptions[v],font=font(22),fill=DIM)
    for i,state in enumerate(states):
        dest=OUT/f'T{v+1}_{state[0]}.png'
        pygame.image.save(render(v,state),str(dest))
        y=112+i*940
        d.text((24,y),state[1],font=font(23),fill=WHITE)
        sheet.paste(Image.open(dest),(0,y+32))
    sheet.save(OUT/f'T{v+1}_overview.png')
comparison=Image.new('RGB',(2256,990),(17,17,22))
d=ImageDraw.Draw(comparison)
d.text((28,12),'回合切换广播 / C2 像素阶梯风格延展',font=font(32),fill=GOLD)
for j,state in enumerate(states):
    d.text((32+j*744,68),state[1],font=font(23),fill=DIM)
for v,name in enumerate(names):
    y=110+v*290
    d.text((28,y),f'T{v+1} · {name}',font=font(23),fill=WHITE)
    for j,state in enumerate(states):
        im=Image.open(OUT/f'T{v+1}_{state[0]}.png')
        crop=im.crop((240,304,1200,576)).resize((720,204),Image.Resampling.LANCZOS)
        comparison.paste(crop,(24+j*744,y+40))
comparison.save(OUT/'turn_comparison.png')
selected=Image.new('RGB',(1440,2940),(17,17,22))
d=ImageDraw.Draw(selected)
d.text((24,15),'选定组合 / T2 轮次数字章 + T3 单行行动播报',font=font(32),fill=GOLD)
d.text((24,65),'轮次开始与结束沿用阶梯边框；行动广播只保留一行文字。',font=font(22),fill=DIM)
for i,(variant,state) in enumerate(((1,states[0]),(1,states[1]),(2,states[2]))):
    y=112+i*940
    d.text((24,y),state[1],font=font(23),fill=WHITE)
    selected.paste(Image.open(OUT/f'T{variant+1}_{state[0]}.png'),(0,y+32))
selected.save(OUT/'selected_revision.png')
pygame.quit()
print('Created revised turn concepts and selected composition:',OUT)
