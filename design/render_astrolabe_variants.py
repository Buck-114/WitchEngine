"""Astrolabe variations using the exact four-color default card palette."""
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'design' / 'astrolabe_variants'
OUT.mkdir(exist_ok=True)
BG = (12,10,12,255)
DIM = (120,86,45,255)
GOLD = (220,157,82,255)
LIGHT = (245,205,140,255)
W,H = 115,203
CX,CY = 57,101
NAMES = [('A_solar','A · 日冕星仪','日轮主视觉 / 靠近默认款'),
         ('B_orbits','B · 同心天轨','多层星轨 / 保留 05 气质'),
         ('C_compass','C · 命运罗盘','八芒星核 / 强轮廓识别'),
         ('D_seal','D · 黄金秘印','菱形构图 / 留白更克制'),
         ('E_celestial','E · 王冠天仪','繁饰边框 / 典藏方向')]

def ring(d,r,c=GOLD,x=CX,y=CY):
    pts=[(round(x+r*math.cos(i*math.tau/24)),round(y+r*math.sin(i*math.tau/24))) for i in range(24)]
    d.polygon(pts,outline=c)

def line(d,pts,c=GOLD,w=1): d.line(pts,fill=c,width=w)

def diamond(d,x,y,r,c=GOLD,solid=False):
    d.polygon([(x,y-r),(x+r,y),(x,y+r),(x-r,y)],outline=c,fill=c if solid else None)

def star(d,x,y,r,c=LIGHT):
    d.polygon([(x,y-r),(x+2,y-2),(x+r,y),(x+2,y+2),(x,y+r),(x-2,y+2),(x-r,y),(x-2,y-2)],fill=c)

def rays(d,inner,outer,n=24):
    for i in range(n):
        a=i*math.tau/n
        r=outer if i%2==0 else outer-3
        line(d,[(round(CX+inner*math.cos(a)),round(CY+inner*math.sin(a))),
                (round(CX+r*math.cos(a)),round(CY+r*math.sin(a)))],GOLD if i%2==0 else DIM)

def frame(d,ornate=False):
    pts=[(7,0),(107,0),(107,3),(111,3),(111,7),(114,7),(114,195),(111,195),(111,199),(107,199),(107,202),(7,202),(7,199),(3,199),(3,195),(0,195),(0,7),(3,7),(3,3),(7,3)]
    d.polygon(pts,fill=BG,outline=GOLD)
    d.rectangle((3,6,111,196),outline=DIM,width=2)
    line(d,[(9,30),(9,11),(30,11)],GOLD)
    line(d,[(84,11),(105,11),(105,30)],GOLD)
    for x in (13,101): diamond(d,x,15,2,LIGHT,True)
    if ornate:
        d.rectangle((8,10,106,192),outline=GOLD)
        d.rectangle((11,13,103,189),outline=DIM)
        for side in (-1,1):
            x=57+side*39
            line(d,[(x,22),(x-side*12,22),(x-side*12,28),(x-side*6,28),(x-side*6,34),(x,34),(x,44)],GOLD)
            for y in (57,72,87): diamond(d,57+side*44,y,2,DIM)
    else:
        for x in (9,105):
            line(d,[(x,40),(x,88)],DIM)
            diamond(d,x,101,2,GOLD)

def build(i):
    im=Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(im)
    frame(d,i==4)
    if i==0:
        ring(d,27,DIM); ring(d,25,GOLD)
        rays(d,29,40,24)
        # Broad stepped sun repeats the original icon's visual weight.
        d.polygon([(53,91),(61,91),(61,94),(65,94),(65,98),(68,98),(68,104),(65,104),(65,108),(61,108),(61,111),(53,111),(53,108),(49,108),(49,104),(46,104),(46,98),(49,98),(49,94),(53,94)],fill=LIGHT)
        for y in (33,49): diamond(d,57,y,3,GOLD,y==33)
        line(d,[(57,17),(57,25)],DIM)
        for x in (26,88): star(d,x,50,3,GOLD)
    elif i==1:
        for r,c in ((39,GOLD),(35,DIM),(27,GOLD),(17,DIM)): ring(d,r,c)
        rays(d,36,39,32)
        line(d,[(29,74),(85,128)],DIM)
        line(d,[(29,128),(85,74)],DIM)
        star(d,57,101,19,LIGHT); diamond(d,57,101,5,BG,True); diamond(d,57,101,2,GOLD,True)
        ring(d,9,GOLD,57,40); star(d,57,40,5,LIGHT)
        line(d,[(57,19),(57,28)],DIM)
        for x,y in ((30,39),(84,39),(39,55),(75,55)): diamond(d,x,y,2,DIM,True)
    elif i==2:
        ring(d,34,GOLD); ring(d,30,DIM); rays(d,35,39,16)
        for a in range(0,360,45):
            rad=math.radians(a); tip=32 if a%90==0 else 22
            pts=[(57,101),(round(57+5*math.cos(rad+.8)),round(101+5*math.sin(rad+.8))),
                 (round(57+tip*math.cos(rad)),round(101+tip*math.sin(rad))),
                 (round(57+5*math.cos(rad-.8)),round(101+5*math.sin(rad-.8)))]
            d.polygon(pts,fill=LIGHT if a%90==0 else GOLD)
        diamond(d,57,101,7,BG,True); diamond(d,57,101,3,GOLD,True)
        line(d,[(57,23),(57,48)],DIM)
        diamond(d,57,35,7,GOLD); diamond(d,57,35,3,LIGHT,True)
        line(d,[(31,43),(39,51)],GOLD); line(d,[(83,43),(75,51)],GOLD)
    elif i==3:
        d.polygon([(57,51),(94,101),(57,151),(20,101)],outline=GOLD)
        d.polygon([(57,61),(86,101),(57,141),(28,101)],outline=DIM)
        ring(d,22,GOLD); ring(d,18,DIM)
        star(d,57,101,13,LIGHT); diamond(d,57,101,4,BG,True)
        line(d,[(57,25),(57,41)],DIM)
        diamond(d,57,24,4,GOLD); diamond(d,57,46,2,LIGHT,True)
        for x in (24,90):
            line(d,[(x,45),(x,63)],DIM)
            diamond(d,x,40,2,GOLD,True)
    else:
        ring(d,36,GOLD); ring(d,32,DIM); ring(d,26,GOLD); rays(d,28,31,24)
        for a in range(0,360,45):
            rad=math.radians(a)
            diamond(d,round(57+36*math.cos(rad)),round(101+36*math.sin(rad)),3,LIGHT,True)
        star(d,57,101,21,GOLD)
        star(d,57,101,12,LIGHT)
        diamond(d,57,101,4,BG,True)
        line(d,[(44,43),(44,32),(51,38),(57,28),(63,38),(70,32),(70,43),(44,43)],GOLD)
        line(d,[(45,46),(69,46)],LIGHT)
        diamond(d,57,54,3,GOLD,True)
    top=im.crop((0,0,W,101))
    im.paste(top.transpose(Image.Transpose.ROTATE_180),(0,102))
    for x in range(57): im.putpixel((114-x,101),im.getpixel((x,101)))
    assert im.tobytes()==im.transpose(Image.Transpose.ROTATE_180).tobytes()
    colors=set(im.get_flattened_data())
    assert all(c in (BG,DIM,GOLD,LIGHT) or c[3]==0 for c in colors)
    im.save(OUT/(NAMES[i][0]+'_native.png'))
    im.resize((230,406),Image.Resampling.NEAREST).save(OUT/(NAMES[i][0]+'.png'))
    return im

cards=[build(i) for i in range(5)]
original=Image.open(ROOT/'game/assets/cards/backs/simple.png').convert('RGBA')
board=Image.new('RGB',(1680,1140),'#141315');d=ImageDraw.Draw(board)
def text(x,y,s,size=20,c='#eee1cd'):
    d.text((x,y),s,font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',size),fill=c)
text(55,32,'05 / ASTROLABE VARIATIONS',18,'#c39357')
text(55,70,'鎏金星仪 · 暖金差分',36)
text(55,125,'沿用默认牌背原色：近黑底 / 古铜暗金 / 暖金 / 浅金高光',18,'#ad9f8f')
for j,c in enumerate((BG,DIM,GOLD,LIGHT)):
    d.rectangle((1370+j*60,83,1412+j*60,107),fill=c)
line(d,[(55,166),(1625,166)],'#44372c')
labels=[('现有默认','配色与视觉重量参考')]+[(v[1],v[2]) for v in NAMES]
for i,im in enumerate([original]+cards):
    x=55+i*266
    large=im.resize((230,406),Image.Resampling.NEAREST)
    board.paste(large,(x,207),large)
    text(x,642,labels[i][0],24)
    text(x,684,labels[i][1],16,'#ad9f8f')
text(55,761,'实战尺寸对照',24)
text(55,804,'统一暖金色系，比较中心轮廓、留白与细节密度。',18,'#ad9f8f')
for i,im in enumerate([original]+cards):
    x=55+i*266
    for j in range(2):
        small=im.resize((84,148),Image.Resampling.NEAREST)
        board.paste(small,(x+j*99,857),small)
line(d,[(55,1050),(1625,1050)],'#44372c')
text(55,1080,'A—E 均为旋转对称静态牌背  /  未替换游戏资源',17,'#ad9f8f')
board.save(OUT/'comparison.png')
print('Rendered 5 variants; symmetry and exact palette checks passed.')
print(OUT/'comparison.png')
