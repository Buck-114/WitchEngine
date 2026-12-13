"""Compare pictorial pixel badges and matched-width turn banners."""
from pathlib import Path
import runpy
from PIL import Image, ImageDraw, ImageFont
ROOT=Path(__file__).resolve().parents[1]
runpy.run_path(str(ROOT/'tests'/'render_turn_broadcast_concepts.py'))
SRC=ROOT/'design'/'fate_turn_broadcast'
OUT=ROOT/'design'/'fate_turn_badges'
OUT.mkdir(parents=True,exist_ok=True)
GOLD=(240,193,109)
BG=(20,17,26)
FONT=lambda n:ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',n)


def icon(kind,end=False):
    im=Image.new('RGB',(25,25),BG)
    d=ImageDraw.Draw(im)
    c=GOLD if not end else (195,164,113)
    if kind==0:
        # Stepped wheel, hub and eight spokes, drawn on a native pixel grid.
        p=[(8,2),(16,2),(16,3),(19,3),(19,5),(21,5),(21,8),(22,8),(22,16),(21,16),(21,19),(19,19),(19,21),(16,21),(16,22),(8,22),(8,21),(5,21),(5,19),(3,19),(3,16),(2,16),(2,8),(3,8),(3,5),(5,5),(5,3),(8,3)]
        d.line(p+[p[0]],fill=c,width=1)
        for pt in ((12,3),(21,12),(12,21),(3,12),(6,6),(18,6),(6,18),(18,18)):
            d.line((12,12,*pt),fill=c,width=1)
        d.rectangle((9,9,15,15),fill=BG,outline=c)
        d.rectangle((11,11,13,13),fill=c)
    elif kind==1:
        d.rectangle((5,2,19,3),fill=c)
        d.rectangle((5,21,19,22),fill=c)
        d.line([(6,5),(6,8),(11,12),(6,16),(6,19)],fill=c,width=1)
        d.line([(18,5),(18,8),(13,12),(18,16),(18,19)],fill=c,width=1)
        if end:
            d.polygon([(7,19),(12,15),(17,19)],fill=c)
        else:
            d.polygon([(8,6),(16,6),(12,10)],fill=c)
            d.rectangle((12,13,12,16),fill=c)
            d.line((9,19,15,19),fill=c)
    elif kind==2:
        d.ellipse((2,4,19,21),fill=c)
        d.ellipse((8,1,23,17),fill=BG)
        d.line((19,3,19,9),fill=c)
        d.line((16,6,22,6),fill=c)
        d.point((4,2),fill=c)
        d.point((21,20),fill=c)
    else:
        d.rectangle((1,6,8,20),outline=c)
        d.rectangle((16,6,23,20),outline=c)
        d.rectangle((8,3,16,22),fill=BG,outline=c)
        d.line([(12,8),(14,12),(12,16),(10,12),(12,8)],fill=c)
        d.point((4,12),fill=c)
        d.point((20,12),fill=c)
    return im.resize((50,50),Image.Resampling.NEAREST)

names=['命运之轮','流沙计时','月与星','三牌印记']
comparison=Image.new('RGB',(1600,1390),(17,17,22))
d=ImageDraw.Draw(comparison)
d.text((24,15),'T2 图样徽章 / T3 同宽修订',font=FONT(32),fill=GOLD)
d.text((24,65),'每行一种徽章，左为轮次开始，右为轮次结束。徽章内不使用文字或数字。',font=FONT(21),fill=(194,182,166))
for kind,name in enumerate(names):
    y=112+kind*310
    d.text((24,y),f'B{kind+1} · {name}',font=FONT(24),fill=GOLD)
    for j,event in enumerate(('start','end')):
        im=Image.open(SRC/f'T2_{event}.png').convert('RGB')
        draw=ImageDraw.Draw(im)
        draw.rectangle((688,321,752,371),fill=BG)
        im.paste(icon(kind,event=='end'),(695,321))
        im.save(OUT/f'B{kind+1}_{event}.png')
        comparison.paste(im.crop((330,300,1110,564)),(16+j*792,y+36))
comparison.save(OUT/'badge_comparison.png')
turn=Image.open(SRC/'T3_turn.png')
turn.save(OUT/'T3_matched_width.png')
matched=Image.new('RGB',(1440,1936),(17,17,22))
dm=ImageDraw.Draw(matched)
dm.text((24,16),'宽度对照 / T2 与 T3 均为 720 px',font=FONT(32),fill=GOLD)
dm.text((24,65),'T2 暂以命运之轮徽章示意；T3 保留单行文字。',font=FONT(22),fill=(194,182,166))
matched.paste(Image.open(OUT/'B1_start.png'),(0,112))
matched.paste(turn,(0,1036))
matched.save(OUT/'matched_width_preview.png')
print('Created four pictorial badge pairs and matched-width preview:',OUT)
