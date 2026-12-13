"""Generate six rotationally symmetric pixel-art cosmetic card backs."""
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent / 'card_back_collection'
OUT.mkdir(exist_ok=True)
W, H = 115, 203
THEMES = [
    ('01_lunar', '月相银辉', '银蓝 / 月轮与星轨', '#101722', '#8faabd', '#e6eef0', '#354858'),
    ('02_oath', '绯红誓印', '绯红 / 双刃与封印', '#241018', '#b95364', '#f1c5a3', '#572637'),
    ('03_garden', '翡翠秘庭', '墨绿 / 藤叶与秘钥', '#0c211e', '#5aaf94', '#d9d99b', '#285344'),
    ('04_frost', '霜晶圣印', '冰青 / 雪晶与棱镜', '#10252c', '#70bbc9', '#e2faf3', '#2a5666'),
    ('05_astrolabe', '鎏金星仪', '乌金 / 星盘与轨道', '#1b191a', '#ba8a42', '#f5d896', '#50422d'),
    ('06_rift', '黑曜裂隙', '黑银 / 裂晶与异界', '#17131e', '#9a83ac', '#b6f0d1', '#46344e'),
]

def line(d, points, color, width=1):
    d.line(points, fill=color, width=width)

def diamond(d, x, y, r, c, fill=False):
    pts = [(x,y-r),(x+r,y),(x,y+r),(x-r,y)]
    d.polygon(pts, fill=c if fill else None, outline=c)

def star(d, x, y, r, c):
    d.polygon([(x,y-r),(x+1,y-1),(x+r,y),(x+1,y+1),(x,y+r),(x-1,y+1),(x-r,y),(x-1,y-1)],fill=c)

def poly_ring(d, x, y, r, color, sides=12, angle=0):
    pts=[(round(x+r*math.cos(angle+i*math.tau/sides)), round(y+r*math.sin(angle+i*math.tau/sides))) for i in range(sides)]
    d.polygon(pts,outline=color)

def build(index, theme):
    key,name,desc,bg,metal,light,dim=theme
    im=Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(im)
    outline=[(7,0),(107,0),(107,3),(111,3),(111,7),(114,7),(114,195),(111,195),(111,199),(107,199),(107,202),(7,202),(7,199),(3,199),(3,195),(0,195),(0,7),(3,7),(3,3),(7,3)]
    d.polygon(outline,fill=bg,outline=metal)
    d.rectangle((4,7,110,195),outline=dim)
    d.rectangle((8,11,106,191),outline=metal)
    # Sparse woven field; all detail is mirrored after drawing.
    for y in range(18,190,8):
        for x in range(15,104,8):
            if (x+y)%16==1:
                d.point((x,y),fill=dim)
    for x in (13,101):
        line(d,[(x,21),(x,61),(x+(-3 if x<50 else 3),65),(x,69),(x,91)],dim)
        diamond(d,x,17,2,light,True)
    line(d,[(22,15),(45,15),(49,19),(65,19),(69,15),(92,15)],metal)
    star(d,57,14,4,light)
    for x in (18,96):
        line(d,[(x,25),(x,34),(x+(8 if x<50 else -8),42)],metal)
        diamond(d,x,28,2,light)
    cx,cy=57,101
    if index==0:
        poly_ring(d,cx,cy,37,metal,16)
        poly_ring(d,cx,cy,32,dim,16)
        d.ellipse((38,82,76,120),fill=light)
        d.ellipse((48,78,80,111),fill=bg)
        star(d,65,94,5,light)
        for y,r in ((36,3),(48,5),(64,7)):
            d.ellipse((57-r,y-r,57+r,y+r),outline=metal)
            line(d,[(57,22),(57,29)],dim)
        for x,y in ((29,62),(85,62),(25,82),(89,82)):
            star(d,x,y,3,light)
        for a in range(0,180,30):
            rad=math.radians(a)
            x=round(cx+42*math.cos(rad));y=round(cy-42*math.sin(rad))
            d.rectangle((x-1,y-1,x+1,y+1),fill=metal)
    elif index==1:
        diamond(d,57,101,36,metal)
        diamond(d,57,101,29,dim)
        poly_ring(d,57,101,21,metal,8,math.pi/8)
        d.polygon([(57,83),(69,95),(63,109),(57,117),(51,109),(45,95)],fill=dim,outline=light)
        line(d,[(57,84),(57,116)],light)
        for x in (32,82):
            d.polygon([(x,38),(x+4,48),(x+2,87),(x,92),(x-2,87),(x-4,48)],fill=metal,outline=light)
            line(d,[(x-8,51),(x+8,51)],light,2)
            diamond(d,x,31,3,metal,True)
        line(d,[(45,36),(57,44),(69,36)],metal)
        diamond(d,57,55,5,light)
        for x in (20,94):
            line(d,[(x,77),(x+(-3 if x<50 else 3),84),(x,91)],metal)
    elif index==2:
        for side in (-1,1):
            line(d,[(57+side*31,102),(57+side*29,79),(57+side*23,61),(57+side*10,40)],metal,2)
            for y,dx in ((51,16),(64,23),(78,28),(91,30)):
                x=57+side*dx
                d.polygon([(x,y+5),(x+side*10,y),(x+side*10,y-8),(x+side*3,y-4)],fill=dim,outline=metal)
                line(d,[(x,y+3),(x+side*8,y-5)],light)
        diamond(d,57,101,23,dim)
        d.ellipse((49,66,65,82),outline=light,width=2)
        diamond(d,57,74,4,metal)
        line(d,[(57,82),(57,112)],light,3)
        line(d,[(58,99),(65,99),(65,104),(60,104)],light,2)
        star(d,57,49,5,light)
        line(d,[(35,27),(45,30),(57,27),(69,30),(79,27)],metal)
    elif index==3:
        diamond(d,57,101,40,dim)
        diamond(d,57,101,32,metal)
        for a in range(0,360,60):
            rad=math.radians(a)
            ex=round(57+29*math.cos(rad)); ey=round(101+29*math.sin(rad))
            line(d,[(57,101),(ex,ey)],light,2)
            for length in (17,24):
                x=57+length*math.cos(rad);y=101+length*math.sin(rad)
                for b in (-1,1):
                    end=(round(x-6*math.cos(rad)+b*5*math.sin(rad)),round(y-6*math.sin(rad)-b*5*math.cos(rad)))
                    line(d,[(round(x),round(y)),end],metal)
        diamond(d,57,101,8,light)
        for x,y,r in ((57,44,10),(31,56,5),(83,56,5),(57,23,3)):
            diamond(d,x,y,r,metal)
            line(d,[(x,y-r+2),(x,y+r-2)],light)
        for x in (22,92):
            line(d,[(x,40),(x,65),(x+(-4 if x<50 else 4),69)],dim)
    elif index==4:
        for r,col in ((39,metal),(34,dim),(26,metal),(14,dim)):
            poly_ring(d,57,101,r,col,16)
        for a in range(0,360,15):
            rad=math.radians(a)
            line(d,[(round(57+35*math.cos(rad)),round(101+35*math.sin(rad))), (round(57+38*math.cos(rad)),round(101+38*math.sin(rad)))],light)
        line(d,[(28,74),(86,128)],metal)
        line(d,[(28,128),(86,74)],metal)
        star(d,57,101,22,light)
        diamond(d,57,101,7,bg,True)
        star(d,57,101,4,metal)
        poly_ring(d,57,43,10,metal,8)
        star(d,57,43,6,light)
        for x,y in ((30,42),(84,42),(39,55),(75,55)):
            diamond(d,x,y,2,metal,True)
        line(d,[(57,21),(57,31)],metal)
    else:
        diamond(d,57,101,36,dim)
        line(d,[(25,83),(25,69),(32,69),(32,48),(41,48),(41,32)],metal,2)
        line(d,[(89,83),(89,69),(82,69),(82,48),(73,48),(73,32)],metal,2)
        d.polygon([(57,58),(72,82),(67,100),(57,116),(47,100),(42,82)],fill=dim,outline=metal)
        line(d,[(57,60),(53,79),(60,86),(52,96),(57,113)],light,2)
        line(d,[(43,82),(53,79),(68,73)],metal)
        for x,y in ((29,38),(85,38),(22,93),(92,93)):
            diamond(d,x,y,3,light)
        d.polygon([(57,30),(61,38),(57,49),(53,38)],outline=light)
    # Exact 180-degree invariance, including the center scanline.
    top=im.crop((0,0,W,H//2))
    im.paste(top.transpose(Image.Transpose.ROTATE_180),(0,H//2+1))
    row=im.crop((0,H//2,W,H//2+1))
    for x in range(W//2):
        im.putpixel((W-1-x,H//2),row.getpixel((x,0)))
    assert im.tobytes()==im.transpose(Image.Transpose.ROTATE_180).tobytes()
    im.save(OUT/f'{key}_native.png')
    im.resize((230,406),Image.Resampling.NEAREST).save(OUT/f'{key}.png')
    return im

FONT=Path('C:/Windows/Fonts/msyh.ttc')
def font(size): return ImageFont.truetype(str(FONT),size)
def text(d,xy,s,size=20,color='#e3e7e5'):
    d.text(xy,s,font=font(size),fill=color)

cards=[build(i,t) for i,t in enumerate(THEMES)]
board=Image.new('RGB',(1680,1190),'#101315'); d=ImageDraw.Draw(board)
text(d,(56,35),'WITCH ENGINE  /  CARD BACK COLLECTION',18,'#9bada8')
text(d,(56,70),'牌背外观 · 首发概念系列',36)
text(d,(56,124),'六种独立纹样  /  像素绘制  /  上下旋转对称',18,'#9bada8')
line(d,[(56,165),(1624,165)],'#34403e')
for i,(card,theme) in enumerate(zip(cards,THEMES)):
    x=56+i*266
    board.paste(card.resize((230,406),Image.Resampling.NEAREST),(x,204),card.resize((230,406),Image.Resampling.NEAREST))
    text(d,(x,635),f'0{i+1}  {theme[1]}',24)
    text(d,(x,678),theme[2],16,'#9bada8')
    for j,c in enumerate(theme[3:]):
        d.rectangle((x+j*26,719,x+j*26+17,725),fill=c)
text(d,(56,786),'实战尺寸检查',25)
text(d,(56,826),'缩小后仍以轮廓识别，不依赖细字；外观不携带额外对局信息。',18,'#9bada8')
for i,card in enumerate(cards):
    x=56+i*266
    for j in range(2):
        small=card.resize((84,148),Image.Resampling.NEAREST)
        board.paste(small,(x+j*99,880),small)
    text(d,(x,1051),THEMES[i][1],18,'#9bada8')
line(d,[(56,1110),(1624,1110)],'#34403e')
text(d,(56,1135),'DESIGN STUDY 01     /     静态设计稿 · 未改动默认牌背与游戏规则',17,'#9bada8')
board.save(OUT/'collection.png')
print(OUT/'collection.png')
