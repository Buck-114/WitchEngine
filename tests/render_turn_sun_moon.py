"""Selected sun/moon broadcast artwork centered on the actual card bounds."""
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
OUT=ROOT/'design'/'fate_turn_sun_moon'
OUT.mkdir(parents=True,exist_ok=True)
pygame.init()
pygame.display.set_mode((1440,900))
scene=FateBattleScene(n=22,players=4,names=['玩家1','玩家2','玩家3','玩家4'],seed=4)
scene.hud.update(scene.game,2)
base=pygame.Surface((1440,900))
with patch.object(scene,'_draw_message'),patch.object(scene,'_draw_toast'):
    scene.draw(base)
rects=list(scene.rects.values())
bounds=rects[0].unionall(rects[1:])
cx,cy=bounds.center
ui=metrics.Ui(1440,900)
GOLD=(240,193,109)
DIM=(194,182,166)
WHITE=(249,239,218)
MUTED=(124,96,57)
BG=(20,17,26)


def text(s,t,size,x,y,c=WHITE):
    im=ui.font(size,bold=True).render(t,True,c)
    assert im.get_width()<680
    s.blit(im,im.get_rect(center=(x,y)))


def panel(s,r):
    layer=pygame.Surface(r.size,pygame.SRCALPHA)
    layer.fill((*BG,246))
    s.blit(layer,r)


def corners(s,r):
    pygame.draw.rect(s,MUTED,r,1)
    pygame.draw.rect(s,GOLD,r.inflate(-10,-10),1)
    for sx,sy in ((1,1),(-1,1),(1,-1),(-1,-1)):
        x=r.left if sx==1 else r.right
        y=r.top if sy==1 else r.bottom
        pygame.draw.lines(s,GOLD,False,[(x,y+sy*28),(x,y+sy*8),(x+sx*8,y+sy*8),(x+sx*8,y),(x+sx*28,y)],3)
        pygame.draw.rect(s,GOLD,(x+sx*14-2,y+sy*14-2,4,4))


def badge(s,x,y,end):
    color=(207,198,174) if end else GOLD
    points=[(x-34,y-34),(x+34,y-34),(x+46,y-22),(x+46,y+22),(x+34,y+34),(x-34,y+34),(x-46,y+22),(x-46,y-22)]
    pygame.draw.polygon(s,BG,points)
    pygame.draw.polygon(s,GOLD,points,2)
    inner=[(x+int((px-x)*.84),y+int((py-y)*.80)) for px,py in points]
    pygame.draw.polygon(s,MUTED,inner,1)
    icon=pygame.Surface((25,25))
    icon.fill(BG)
    if end:
        pygame.draw.circle(icon,color,(11,12),9)
        pygame.draw.circle(icon,BG,(16,8),8)
    else:
        pygame.draw.circle(icon,color,(12,12),5)
        for a,b in (((12,1),(12,4)),((12,20),(12,23)),((1,12),(4,12)),((20,12),(23,12)),((4,4),(6,6)),((18,18),(20,20)),((4,20),(6,18)),((18,6),(20,4))):
            pygame.draw.line(icon,color,a,b,2)
    s.blit(pygame.transform.scale(icon,(50,50)),(x-25,y-25))


for key,title,sub in [('start','第 3 轮开始','行动顺序已更新'),('end','第 3 轮结束','本轮行动已结算'),('turn','玩家3 开始行动','')]:
    s=base.copy()
    r=pygame.Rect(0,0,720,96 if key=='turn' else 204)
    r.center=bounds.center
    assert r.center==bounds.center
    panel(s,r)
    if key=='turn':
        for y,sy in ((r.top,1),(r.bottom,-1)):
            pygame.draw.line(s,MUTED,(r.left+25,y),(r.right-25,y),1)
            for x,sx in ((r.left,1),(r.right,-1)):
                pygame.draw.lines(s,GOLD,False,[(x,y+sy*22),(x,y+sy*6),(x+sx*10,y+sy*6),(x+sx*10,y),(x+sx*54,y)],3)
        text(s,title,40,cx,cy)
    else:
        corners(s,r)
        badge(s,cx,r.top-2,key=='end')
        text(s,'轮次交替',17,cx,cy-48,DIM)
        text(s,title,42,cx,cy+1,GOLD if key=='start' else WHITE)
        text(s,sub,19,cx,cy+55,DIM)
    pygame.image.save(s,str(OUT/f'{key}.png'))
    print(key,'panel=',tuple(r),'center=',r.center)
font=lambda n:ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',n)
sheet=Image.new('RGB',(1440,2940),(17,17,22))
d=ImageDraw.Draw(sheet)
d.text((24,16),'日月轮次广播 / 横幅主体与牌堆中心对齐',font=font(32),fill=GOLD)
d.text((24,66),'开始用日，结束用月；T2 / T3 均为 720 px 宽。',font=font(22),fill=DIM)
for i,(key,label) in enumerate((('start','轮次开始 · 日'),('end','轮次结束 · 月'),('turn','玩家行动 · 单行'))):
    y=112+i*940
    d.text((24,y),label,font=font(23),fill=WHITE)
    sheet.paste(Image.open(OUT/f'{key}.png'),(0,y+32))
sheet.save(OUT/'overview.png')
print('Card bounds=',tuple(bounds),'center=',bounds.center)
pygame.quit()
