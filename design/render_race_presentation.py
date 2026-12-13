"""Render race presentation concepts without changing gameplay scenes."""
import os
os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')
from pathlib import Path
import sys
import math
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import pygame
from PIL import Image, ImageDraw, ImageFont
from game import style, assets, metrics
from game.card import Card
from modes.tarot_race.pygame.scene import TarotRaceScene

OUT=ROOT/'design'/'race_presentation'
OUT.mkdir(exist_ok=True)
pygame.init()
screen=pygame.display.set_mode((1440,900))
GOLD=(220,157,82); LIGHT=(245,205,140); DIM=(120,86,45)
TEAL=(111,194,178); WHITE=(243,230,207); BG=(15,12,18)

def text(surface,s,xy,size=22,color=WHITE,center=False):
    image=metrics.Ui(1440,900).font(size,bold=True).render(s,True,color)
    rect=image.get_rect(center=xy) if center else image.get_rect(topleft=xy)
    surface.blit(image,rect)

def diamond(surface,xy,r,color,width=0):
    x,y=xy
    pygame.draw.polygon(surface,color,[(x,y-r),(x+r,y),(x,y+r),(x-r,y)],width)

def pip(surface,rect,active,color):
    x,y,w,h=rect
    points=[(x+5,y),(x+w-5,y),(x+w,y+5),(x+w,y+h-5),(x+w-5,y+h),(x+5,y+h),(x,y+h-5),(x,y+5)]
    pygame.draw.polygon(surface,color if active else (34,28,35),points)
    pygame.draw.polygon(surface,color if active else (87,70,59),points,1)
    if active:
        pygame.draw.line(surface,WHITE,(x+7,y+3),(x+w-8,y+3),1)

def header(surface,scores=(2,3),selecting=False):
    pygame.draw.rect(surface,BG,(0,0,1440,118))
    pygame.draw.line(surface,DIM,(36,116),(1404,116))
    text(surface,'你',(56,18),24,LIGHT)
    text(surface,f'{scores[0]} / 4',(486,18),24,LIGHT)
    text(surface,'魔女',(884,18),24,TEAL)
    text(surface,f'{scores[1]} / 4',(1314,18),24,TEAL)
    for side,color,x0 in ((0,GOLD,56),(1,TEAL,884)):
        for i in range(4): pip(surface,(x0+i*118,58,106,18),i<scores[side],color)
    text(surface,'你的回合' if not selecting else '等待命运揭晓',(56,88),14,LIGHT)
    text(surface,'差 1 分获胜' if scores[1]==3 else '等待开局',(884,88),14,TEAL)
    text(surface,'塔罗竞速',(720,27),25,LIGHT,True)
    text(surface,'先得 4 分',(720,62),18,WHITE,True)
    diamond(surface,(644,62),3,GOLD);diamond(surface,(796,62),3,GOLD)
    text(surface,'命运牌 · 双倍得分' if not selecting else '命运待定',(720,94),14,(174,151,124),True)

class PreviewScene(TarotRaceScene):
    def _draw_header(self,surface,ui,width,height): header(surface)
    def _draw_turn(self,surface,ui,width): pass
    def _draw_edges(self,surface,ui,width,height): pass

scene=PreviewScene(n=12,seed=6)
scene.phase='idle'
scene.draw(screen)
header(screen)
pygame.image.save(screen,OUT/'score_progress.png')
base=screen.copy()

def draw_card(surface,value,rect,back=False):
    c=Card(1);c.value=value;c.flip=0 if back else 1
    style.draw_card(surface,c,pygame.Rect(rect),deck=assets.DECK_TAROT,back=assets.BACK_SIMPLE)

def selection(t):
    surface=base.copy()
    veil=pygame.Surface((1440,900),pygame.SRCALPHA);veil.fill((0,0,0,185));surface.blit(veil,(0,0))
    header(surface,(0,0),True)
    text(surface,'命运之轮',(720,218),36,LIGHT,True)
    locked=t>=2.4
    if t<3.05:
        # A deterministic presentation cursor; final result belongs to the game.
        cursor=min(24,int(25*(1-(1-min(t/2.4,1))**2)))%7 if not locked else 3
        for i in range(7):
            active=i==cursor
            w,h=(126,222) if active else (104,184)
            x=720+(i-3)*157-w//2
            y=445-h//2-(12 if active else 0)
            draw_card(surface,1,(x,y,w,h),True)
            if active:
                pygame.draw.rect(surface,LIGHT,(x-7,y-7,w+14,h+14),2)
                diamond(surface,(x+w//2,y-24),6,LIGHT)
                diamond(surface,(x+w//2,y+h+24),4,GOLD)
        text(surface,'命运已选定' if locked else '命运流转中',(720,638),24,LIGHT,True)
        for i in range(7): diamond(surface,(666+i*18,692),3,GOLD if i==cursor else DIM)
    else:
        progress=min(1,(t-3.05)/.5)
        width=max(4,int(190*abs(math.cos(progress*math.pi))))
        draw_card(surface,scene.game.fate_value,(720-width//2,281,width,335),progress<.5)
        text(surface,'本局命运牌',(720,672),26,LIGHT,True)
        text(surface,'配对成功  +2 分',(720,715),21,WHITE,True)
    return surface

pygame.image.save(selection(1.1),OUT/'fate_selection.png')
pygame.image.save(selection(2.7),OUT/'fate_locked.png')
pygame.image.save(selection(3.8),OUT/'fate_reveal.png')
frames=[]
for frame in range(53):
    surface=selection(frame*.1)
    im=Image.frombytes('RGB',surface.get_size(),pygame.image.tobytes(surface,'RGB'))
    frames.append(im.resize((960,600),Image.Resampling.LANCZOS))
frames[0].save(OUT/'fate_sequence.gif',save_all=True,append_images=frames[1:],duration=100,loop=0,optimize=False)
# A compact contact sheet explains the two components outside the game preview.
board=Image.new('RGB',(1520,1110),'#141215');d=ImageDraw.Draw(board)
def label(x,y,s,size=23,color='#eed8b6'):
    d.text((x,y),s,font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',size),fill=color)
label(40,25,'塔罗竞速 / 命运选牌与双方进度',32)
label(40,85,'01  随机轮选 → 减速锁定 → 翻面揭晓',23)
for i,name in enumerate(('fate_selection','fate_locked','fate_reveal')):
    im=Image.open(OUT/(name+'.png')).resize((464,290),Image.Resampling.LANCZOS)
    board.paste(im,(40+i*488,132))
    label(40+i*488,437,('轮选 · 约 2.4 秒','锁定 · 约 0.65 秒','翻面 · 0.5 秒，再展示')[i],18,'#b7a78f')
label(40,506,'02  顶部双侧四格进度 / 暖金与青绿区分双方',23)
im=Image.open(OUT/'score_progress.png').resize((864,540),Image.Resampling.LANCZOS)
board.paste(im,(40,553))
label(955,581,'逐分点亮',27)
label(955,636,'普通配对：点亮 1 格',21)
label(955,678,'命运配对：连续点亮 2 格',21)
label(955,745,'保留数字 2 / 4、3 / 4',21)
label(955,787,'不只依靠颜色判断进度',21)
label(955,854,'领先方提示距离胜利的分数',21)
label(955,948,'美术预览，未接入对局状态机',18,'#b7a78f')
board.save(OUT/'overview.png')
print(OUT/'overview.png')
pygame.quit()
