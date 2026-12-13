"""B2 lunar phase redesign: coherent disk geometry and mirrored progress."""
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'design'/'race_b2_moons'
OUT.mkdir(exist_ok=True)
BG='#100c15'; GOLD='#cc9856'; LIGHT='#f0d29a'; DIM='#614b36'; PURPLE='#382442'; LILAC='#bd91cf'; EMPTY='#211727'
FONT='C:/Windows/Fonts/msyh.ttc'
def text(d,xy,s,size=20,c=LIGHT,anchor=None):d.text(xy,s,font=ImageFont.truetype(FONT,size),fill=c,anchor=anchor)
def diamond(d,x,y,r,c):d.polygon([(x,y-r),(x+r,y),(x,y+r),(x-r,y)],outline=c)

def moon(stage,on=True):
    im=Image.new('RGB',(65,73),BG);d=ImageDraw.Draw(im);x,y=32,37
    edge=GOLD if on else DIM
    d.ellipse((x-25,y-25,x+25,y+25),outline=edge)
    d.ellipse((x-21,y-21,x+21,y+21),fill=PURPLE if on else EMPTY,outline=DIM)
    for dx,h in ((-7,3),(0,6),(7,3)):
        d.line((x+dx,y-29-h,x+dx,y-29),fill=edge)
    r=15
    # Orthographic terminator: a single ellipse produces a consistent moon disk.
    # Lit area grows inward-facing (right-facing on the left player's track).
    k=(0.66,0,-0.66,-1.0)[stage]
    mask=Image.new('1',im.size,0)
    for yy in range(-r,r+1):
        half=math.sqrt(max(0,r*r-yy*yy))
        for xx in range(math.ceil(-half),math.floor(half)+1):
            if on and xx >= k*half:
                im.putpixel((x+xx,y+yy),(240,210,154));mask.putpixel((x+xx,y+yy),1)
            else: im.putpixel((x+xx,y+yy),(30,20,37) if on else (35,25,42))
    if on:
        # Subtle lunar maria, clipped to the illuminated surface.
        for px,py in ((7,-5),(9,-4),(7,-4),(4,7),(5,7),(4,8)):
            if mask.getpixel((x+px,y+py)):im.putpixel((x+px,y+py),(204,167,111))
    else:d.ellipse((x-r,y-r,x+r,y+r),outline='#49354f')
    return im,mask

def side(score):
    im=Image.new('RGB',(576,100),BG);d=ImageDraw.Draw(im);xs=(54,190,326,462);y=48
    for j in range(3):
        a,b=xs[j]+30,xs[j+1]-30
        for dy in (-2,3):d.line((a,y+dy,b,y+dy),fill=GOLD if j<score-1 else DIM)
        for x in (a+10,b-10):d.line((x,y-5,x,y+7),fill=DIM)
    for j,x in enumerate(xs):im.paste(moon(j,j<score)[0],(x-32,y-37))
    d.line((494,y,527,y),fill=DIM)
    d.line([(519,y-5),(526,y),(519,y+5)],fill=GOLD)
    diamond(d,543,y,7,GOLD)
    return im

def header(scores=(2,3)):
    im=Image.new('RGB',(1440,146),BG);d=ImageDraw.Draw(im)
    im.paste(side(scores[0]),(32,38));im.paste(side(scores[1]).transpose(Image.Transpose.FLIP_LEFT_RIGHT),(832,38))
    text(d,(54,12),'你',22);text(d,(1386,12),'魔女',22,anchor='rt')
    text(d,(569,12),f'{scores[0]} / 4',24,anchor='rt');text(d,(871,12),f'{scores[1]} / 4',24)
    text(d,(54,119),'你的回合',13,c=LILAC)
    text(d,(1386,119),'差 1 分获胜' if scores[1]==3 else '等待行动',13,c=LILAC,anchor='rt')
    text(d,(720,18),'塔罗竞速',24,anchor='mt');text(d,(720,58),'先得 4 分',17,anchor='mt')
    text(d,(720,100),'命运配对 +2',14,c='#ad8cbb',anchor='mt')
    for x in (644,796):diamond(d,x,70,3,GOLD)
    d.line((32,143,1408,143),fill=DIM)
    return im

counts=[sum(moon(j)[1].get_flattened_data()) for j in range(4)]
assert counts==sorted(counts) and len(set(counts))==4,counts
header().save(OUT/'header.png')
scene=Image.open(ROOT/'design/race_presentation/score_progress.png').convert('RGB');scene.paste(header(),(0,0));scene.save(OUT/'scene.png')
board=Image.new('RGB',(1560,1050),'#18121e');d=ImageDraw.Draw(board)
text(d,(60,28),'B2 月相仪 · 月相重绘',32)
text(d,(60,82),'统一月盘半径，以弧形明暗交界表现充盈；不再用偏移圆硬切出缺口。',18,c='#baa5c4')
labels=['01 · 蛾眉月','02 · 半月','03 · 盈凸月','04 · 满月']
for j in range(4):
    x=115+j*360
    im=moon(j)[0].resize((195,219),Image.Resampling.NEAREST)
    board.paste(im,(x,137));text(d,(x+97,378),labels[j],22,anchor='mt')
text(d,(60,448),'实装尺寸 / 左 2 分，右 3 分 / 月相与进度均朝内',22)
board.paste(header(),(60,493))
text(d,(60,682),'完整四阶段 / 左侧由左向右盈满，右侧由右向左盈满',22)
h=Image.new('RGB',(1440,100),BG)
h.paste(side(4),(32,0));h.paste(side(4).transpose(Image.Transpose.FLIP_LEFT_RIGHT),(832,0))
board.paste(h,(60,735))
text(d,(60,879),'未得分',19)
for j in range(4):board.paste(moon(j,False)[0],(210+j*110,860))
text(d,(730,887),'暗紫空月盘；得分后显现金色月相。',19,c='#baa5c4')
text(d,(60,1004),'B2 双轨与镜像布局保留 / 静态美术定稿候选 / 未替换游戏资源',16,c='#baa5c4')
board.save(OUT/'moon_redesign.png')
print('Illuminated pixel counts:',counts)
print(OUT/'moon_redesign.png')
