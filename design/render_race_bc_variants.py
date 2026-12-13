"""Mirrored, outside-in tarot score HUD studies."""
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'design'/'race_bc_variants'
OUT.mkdir(exist_ok=True)
BG='#100c15'; GOLD='#cc9856'; LIGHT='#f0d29a'; DIM='#614b36'; PURPLE='#724b91'; LILAC='#bd91cf'; EMPTY='#211727'
FONT='C:/Windows/Fonts/msyh.ttc'
NAMES=[('B1','星链','细金轨道，圆环星核，保留原版轻盈感。'),('B2','月相仪','以月相圆盘作刻度，双轨与短刻线增强星仪感。'),('B3','星冠轨','八芒星嵌入刻度环，内侧终点用星冠收束。'),('C1','双层秘印','经典双菱形，金星点亮，细线连接。'),('C2','封印之钥','切角秘印嵌入菱形外框，短链如钥齿。'),('C3','圣印阶序','四枚秘印由小至大，向内侧终点聚拢。')]

def text(d,xy,s,size=20,c=LIGHT,anchor=None):
    d.text(xy,s,font=ImageFont.truetype(FONT,size),fill=c,anchor=anchor)
def diamond(d,x,y,r,c,fill=None):
    d.polygon([(x,y-r),(x+r,y),(x,y+r),(x-r,y)],outline=c,fill=fill)
def star(d,x,y,r,c,eight=False):
    if eight:
        pts=[]
        for j in range(16):
            a=j*math.pi/8; rr=r if j%2==0 else r*.28
            pts.append((round(x+rr*math.cos(a)),round(y+rr*math.sin(a))))
    else:
        pts=[(x,y-r),(x+2,y-2),(x+r,y),(x+2,y+2),(x,y+r),(x-2,y+2),(x-r,y),(x-2,y-2)]
    d.polygon(pts,fill=c)
def ring(d,x,y,r,c,fill=None):
    d.ellipse((x-r,y-r,x+r,y+r),outline=c,fill=fill)

def side_art(index,score):
    im=Image.new('RGB',(576,100),BG);d=ImageDraw.Draw(im)
    xs=[54,190,326,462]; y=48
    for j in range(3):
        a,b=xs[j]+29,xs[j+1]-29
        d.line((a,y,b,y),fill=GOLD if j<score-1 else DIM)
        if index in (1,4):
            d.line((a,y+5,b,y+5),fill=DIM)
            for x in (a+11,b-11):d.line((x,y-3,x,y+8),fill=DIM)
        if index in (2,5): diamond(d,(a+b)//2,y,3,GOLD if j<score-1 else DIM)
    d.line((15,y,25,y),fill=DIM)
    # Inward arrow and terminal ornament belong to the mirrored geometry.
    d.line((491,y,529,y),fill=DIM)
    d.line([(519,y-5),(526,y),(519,y+5)],fill=GOLD)
    diamond(d,543,y,7,GOLD)
    if index==2:star(d,543,y,12,GOLD,True)
    for j,x in enumerate(xs):
        on=j<score; edge=GOLD if on else DIM; fill=PURPLE if on else EMPTY; core=LIGHT if on else DIM
        if index==0:
            ring(d,x,y,19,edge,fill);star(d,x,y,12,core)
            for dx in (-26,26):diamond(d,x+dx,y,2,edge)
        elif index==1:
            ring(d,x,y,24,edge);ring(d,x,y,19,edge,fill)
            if on:
                ring(d,x,y,11,LIGHT,LIGHT)
                if j<3:
                    # Phase silhouettes remain readable without relying on text.
                    if j==0: ring(d,x+6,y-3,10,PURPLE,PURPLE)
                    elif j==1:d.rectangle((x,y-10,x+11,y+10),fill=PURPLE)
                    elif j==2:ring(d,x+9,y,6,PURPLE,PURPLE)
            else:ring(d,x,y,10,DIM)
            for dx in (-7,0,7):d.line((x+dx,y-31,x+dx,y-27),fill=edge)
        elif index==2:
            ring(d,x,y,24,edge,fill);ring(d,x,y,20,edge)
            star(d,x,y,16,core,True)
            diamond(d,x,y,4,BG,BG)
            for a in range(0,360,45):
                rad=math.radians(a)
                d.line((round(x+27*math.cos(rad)),round(y+27*math.sin(rad)),round(x+30*math.cos(rad)),round(y+30*math.sin(rad))),fill=edge)
        elif index==3:
            diamond(d,x,y,25,edge,fill);diamond(d,x,y,19,edge)
            star(d,x,y,10,core)
        elif index==4:
            diamond(d,x,y,29,edge)
            r=18;cut=7
            pts=[(x-r+cut,y-r),(x+r-cut,y-r),(x+r,y-r+cut),(x+r,y+r-cut),(x+r-cut,y+r),(x-r+cut,y+r),(x-r,y+r-cut),(x-r,y-r+cut)]
            d.polygon(pts,outline=edge,fill=fill)
            diamond(d,x,y,10,core);star(d,x,y,6,core)
            for dx in (-32,32):d.line((x+dx,y-6,x+dx,y+6),fill=edge)
        else:
            r=17+j*4
            diamond(d,x,y,r,edge,fill);diamond(d,x,y,r-5,edge)
            star(d,x,y,7+j*2,core)
            for dy in (-r-6,r+6):diamond(d,x,y+dy,2,edge)
    return im

def header(index,scores=(2,3)):
    im=Image.new('RGB',(1440,146),BG);d=ImageDraw.Draw(im)
    # Geometry is mirrored as a bitmap; text is laid out separately, never reversed.
    im.paste(side_art(index,scores[0]),(32,38))
    im.paste(side_art(index,scores[1]).transpose(Image.Transpose.FLIP_LEFT_RIGHT),(832,38))
    text(d,(54,12),'你',22)
    text(d,(1386,12),'魔女',22,anchor='rt')
    text(d,(569,12),f'{scores[0]} / 4',24,anchor='rt')
    text(d,(871,12),f'{scores[1]} / 4',24)
    text(d,(54,119),'◆ 你的回合',13,c=LILAC)
    text(d,(1386,119),'差 1 分获胜' if scores[1]==3 else '等待行动',13,c=LILAC,anchor='rt')
    text(d,(720,18),'塔罗竞速',24,anchor='mt')
    text(d,(720,58),'先得 4 分',17,anchor='mt')
    text(d,(720,100),'命运配对 +2',14,c='#ad8cbb',anchor='mt')
    for x in (644,796):diamond(d,x,70,3,GOLD)
    d.line((32,143,1408,143),fill=DIM)
    for x in (32,1408):diamond(d,x,143,2,GOLD,GOLD)
    return im

base=Image.open(ROOT/'design/race_presentation/score_progress.png').convert('RGB')
for i,(key,name,desc) in enumerate(NAMES):
    h=header(i);h.save(OUT/(key+'_header.png'))
    im=base.copy();im.paste(h,(0,0));im.save(OUT/(key+'_scene.png'))
    # Equal-score ornament layers must be pixel-perfect mirrors.
    left=side_art(i,2)
    assert left.tobytes()==left.transpose(Image.Transpose.FLIP_LEFT_RIGHT).transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes()
for group,start in (('B',0),('C',3)):
    sheet=Image.new('RGB',(1560,850),'#18121e');d=ImageDraw.Draw(sheet)
    text(d,(60,24),f'{group} 系列 · '+('命运星轨' if group=='B' else '四重秘印')+'差分',32)
    text(d,(60,77),'左右镜像布局：左方 → 中线 ← 右方。示例比分 2 : 3，亮起状态均从外向内。',18,c='#baa5c4')
    for j in range(3):
        i=start+j;key,name,desc=NAMES[i];y=140+j*225
        text(d,(60,y),key+' · '+name,23)
        text(d,(310,y+4),desc,18,c='#baa5c4')
        sheet.paste(header(i),(60,y+43))
    text(d,(60,817),'静态设计稿 / 姓名居外、比分居内 / 右方第 1 分位于最右端 / 未改动游戏界面',16,c='#baa5c4')
    sheet.save(OUT/(group+'_comparison.png'))
contact=Image.new('RGB',(1500,1560),'#18121e');d=ImageDraw.Draw(contact)
text(d,(36,20),'B / C 六款实景对照 · 进度向屏幕中心汇聚',28)
for i,(key,name,_) in enumerate(NAMES):
    col=0 if i<3 else 1;row=i%3
    x=36+col*738;y=85+row*487
    text(d,(x,y),key+' · '+name,22)
    im=Image.open(OUT/(key+'_scene.png')).resize((700,438),Image.Resampling.LANCZOS)
    contact.paste(im,(x,y+32))
contact.save(OUT/'in_context.png')
print('Rendered six mirrored, inward-progress variants:',OUT)
