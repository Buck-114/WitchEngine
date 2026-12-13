"""Static C-style border and single/triple-card mockups, without gameplay changes."""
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

OUT = ROOT / 'design' / 'fate_broadcast_c_borders'
OUT.mkdir(parents=True, exist_ok=True)
pygame.init()
pygame.display.set_mode((1440,900))
scene=FateBattleScene(n=22,players=4,names=['玩家1','玩家2','玩家3','玩家4'],seed=4)
scene.hud.update(scene.game,2)
ui=metrics.Ui(1440,900)
GOLD=(240,193,109)
MUTED=(124,96,57)
WHITE=(249,239,218)
DIM=(194,182,166)
GREEN=(126,219,181)
RED=(255,145,135)
R=pygame.Rect(180,250,1080,400)


def txt(s,t,size,x,y,c=WHITE,width=610):
    im=ui.font(size,bold=True).render(t,True,c)
    assert im.get_width()<=width,(t,im.get_width(),width)
    s.blit(im,im.get_rect(center=(x,y)))


def diamond(s,x,y,r=6,c=GOLD):
    pygame.draw.polygon(s,c,[(x,y-r),(x+r,y),(x,y+r),(x-r,y)],1)


def clipped(r,k):
    x,y,w,h=r
    return [(x+k,y),(x+w-k,y),(x+w,y+k),(x+w,y+h-k),(x+w-k,y+h),(x+k,y+h),(x,y+h-k),(x,y+k)]


def frame(s,style):
    layer=pygame.Surface((1440,900),pygame.SRCALPHA)
    if style==2:
        pygame.draw.polygon(layer,(20,17,26,249),clipped(R,22))
    else:
        pygame.draw.rect(layer,(20,17,26,249),R)
    s.blit(layer,(0,0))
    if style==0:
        pygame.draw.rect(s,GOLD,R,2)
        pygame.draw.rect(s,MUTED,R.inflate(-14,-14),1)
    elif style==1:
        pygame.draw.rect(s,MUTED,R,1)
        pygame.draw.rect(s,GOLD,R.inflate(-10,-10),2)
        for sx,sy in ((1,1),(-1,1),(1,-1),(-1,-1)):
            x=R.left if sx==1 else R.right
            y=R.top if sy==1 else R.bottom
            pts=[(x,y+sy*40),(x,y+sy*12),(x+sx*12,y+sy*12),(x+sx*12,y),(x+sx*40,y)]
            pygame.draw.lines(s,GOLD,False,pts,4)
            pygame.draw.rect(s,GOLD,(x+sx*19-3,y+sy*19-3,6,6))
    elif style==2:
        pygame.draw.polygon(s,GOLD,clipped(R,22),3)
        pygame.draw.polygon(s,MUTED,clipped(R.inflate(-14,-14),17),1)
        for x in (R.left+35,R.right-95):
            pygame.draw.line(s,WHITE,(x,R.top),(x+60,R.top),3)
            pygame.draw.line(s,GOLD,(x,R.bottom),(x+60,R.bottom),3)
    else:
        pygame.draw.rect(s,MUTED,R,1)
        pygame.draw.rect(s,GOLD,R.inflate(-12,-12),1)
        for x in (R.left+15,R.right-15):
            for y in (R.top+15,R.bottom-15):
                diamond(s,x,y,11)
                diamond(s,x,y,4)
        for y in (R.top,R.bottom):
            pygame.draw.line(s,GOLD,(620,y),(820,y),2)
            diamond(s,720,y,10)
            for x in (696,744): diamond(s,x,y,4)
    pygame.draw.line(s,MUTED,(602,292),(602,608),1)


def card(s,val,x,y,w,h,reverse=False):
    art=assets.get_front_surface(assets.DECK_TAROT,val,(w,h))
    assert art is not None
    if reverse: art=pygame.transform.rotate(art,180)
    s.blit(art,(x,y))


def render(style,triple):
    for p in scene.game.players:
        p.hp=(16 if p.index==2 else 15) if triple else (18 if p.index==2 else 20)
    s=pygame.Surface((1440,900))
    with patch.object(scene,'_draw_message'),patch.object(scene,'_draw_toast'):
        scene.draw(s)
    shade=pygame.Surface((1440,690),pygame.SRCALPHA)
    shade.fill((5,5,10,95))
    s.blit(shade,(0,140))
    frame(s,style)
    cx=924
    txt(s,'命运裁判宣告' if triple else '正位效果宣告',20,cx,299,GOLD)
    if triple:
        for val,x,name in ((3,214,'过去'),(10,340,'现在'),(18,466,'未来')):
            txt(s,name,18,x+55,314,DIM,width=112)
            card(s,val,x,339,110,187)
            txt(s,'正位',18,x+55,552,GREEN,width=112)
        txt(s,'三牌阵已集齐',20,395,600,GOLD,width=380)
        txt(s,'命运裁判',46,cx,359,GOLD)
        txt(s,'宣告者 · 玩家3',23,cx,416)
        txt(s,'其余玩家各受 5 点伤害',31,cx,472,RED)
        txt(s,'基础 2 + 正位 3 + 组合 0',20,cx,524,DIM)
        txt(s,'玩家1 −5    玩家2 −5    玩家4 −5',22,cx,567)
        txt(s,'结算后清空三牌位',18,cx,610,DIM)
    else:
        card(s,3,320,306,150,255)
        txt(s,'II · 女祭司',22,395,586,GOLD,width=380)
        txt(s,'过去牌位 · 正位',18,395,617,GREEN,width=380)
        txt(s,'过去 · 正位',46,cx,359,GREEN)
        txt(s,'玩家3 放置「女祭司」',25,cx,416)
        txt(s,'生命 +2',40,cx,479,GREEN)
        txt(s,'HP 16 → 18',21,cx,528)
        txt(s,'正位放置 · 立即追加一次行动',22,cx,577,DIM)
    return s

names=['细双线','像素阶梯','切角金属','菱形纹饰']
desc=['最接近原 C 版，边框克制。','呼应现有像素牌面与牌桌金边。','轮廓硬朗，宣告更醒目。','增加仪式感，装饰集中在边缘。']
font=lambda n: ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',n)
for style,name in enumerate(names):
    sheet=Image.new('RGB',(1440,1960),(17,17,22))
    d=ImageDraw.Draw(sheet)
    d.text((24,15),f'C{style+1} / {name}',font=font(34),fill=GOLD)
    d.text((24,65),desc[style],font=font(22),fill=DIM)
    for i,triple in enumerate((True,False)):
        s=render(style,triple)
        path=OUT/f'C{style+1}_{"triple" if triple else "single"}.png'
        pygame.image.save(s,str(path))
        y=104+i*928
        d.text((24,y),'三牌阵集齐 · 命运裁判' if triple else '单张塔罗牌 · 正位放置效果',font=font(22),fill=WHITE)
        sheet.paste(Image.open(path),(0,y+32))
    sheet.save(OUT/f'C{style+1}_pair.png')
# Crop comparison keeps borders legible; full screenshots remain separately available.
comparison=Image.new('RGB',(2240,1924),(17,17,22))
d=ImageDraw.Draw(comparison)
d.text((28,16),'C 版边框对照 / 左：三牌阵裁判   右：单牌正位',font=font(32),fill=GOLD)
for j,name in enumerate(names):
    y=78+j*460
    d.text((28,y),f'C{j+1} · {name}',font=font(25),fill=WHITE)
    for i,kind in enumerate(('triple','single')):
        im=Image.open(OUT/f'C{j+1}_{kind}.png')
        comparison.paste(im.crop((166,236,1274,664)),(12+i*1114,y+32))
comparison.save(OUT/'border_comparison.png')
pygame.quit()
print('Created 8 full-size screenshots, 4 paired sheets, and border comparison:',OUT)
