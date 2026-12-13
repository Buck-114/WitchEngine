"""Black, gold, and purple race score HUD concept variants."""
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'design'/'race_score_variants'
OUT.mkdir(exist_ok=True)
BASE=Image.open(ROOT/'design'/'race_presentation'/'score_progress.png').convert('RGB')
BG='#100c15'; GOLD='#cc9856'; LIGHT='#f0d29a'; DIM='#614b36'; PURPLE='#724b91'; LILAC='#bd91cf'; EMPTY='#211727'
FONT='C:/Windows/Fonts/msyh.ttc'
NAMES=[('A_arcana','A · 塔罗牌位','四张小牌依次翻亮，最直接呼应塔罗。'),('B_orbit','B · 命运星轨','四枚星辰沿金线点亮，轻盈且留白充足。'),('C_seals','C · 四重秘印','四枚菱形印记逐次激活，仪式感更强。'),('D_steps','D · 王冠阶梯','四级刻度向终点抬升，强调竞速与胜利。')]

def text(d,xy,s,size=20,c=LIGHT,anchor=None): d.text(xy,s,font=ImageFont.truetype(FONT,size),fill=c,anchor=anchor)
def diamond(d,x,y,r,c,fill=None): d.polygon([(x,y-r),(x+r,y),(x,y+r),(x-r,y)],outline=c,fill=fill)
def star(d,x,y,r,c):
    d.polygon([(x,y-r),(x+2,y-2),(x+r,y),(x+2,y+2),(x,y+r),(x-2,y+2),(x-r,y),(x-2,y-2)],fill=c)
def stepped(d,box,fill,edge):
    x,y,w,h=box
    d.polygon([(x+4,y),(x+w-4,y),(x+w,y+4),(x+w,y+h-4),(x+w-4,y+h),(x+4,y+h),(x,y+h-4),(x,y+4)],fill=fill,outline=edge)
def crown(d,x,y):
    d.line([(x-13,y+5),(x-15,y-8),(x-6,y-2),(x,y-13),(x+6,y-2),(x+15,y-8),(x+13,y+5),(x-13,y+5)],fill=GOLD,width=2)
    d.line([(x-12,y+9),(x+12,y+9)],fill=LIGHT)

def header(index,scores=(2,3)):
    im=Image.new('RGB',(1440,140),BG);d=ImageDraw.Draw(im)
    d.line((32,135,1408,135),fill=DIM)
    for x in (32,1408): diamond(d,x,135,3,GOLD,GOLD)
    text(d,(720,16),'塔罗竞速',24,anchor='mt')
    text(d,(720,52),'先得 4 分',17,anchor='mt')
    diamond(d,655,63,3,GOLD);diamond(d,785,63,3,GOLD)
    text(d,(720,91),'命运配对 +2',15,c='#ad8cbb',anchor='mt')
    for side,start in enumerate((54,884)):
        score=scores[side]
        text(d,(start,13),'你' if side==0 else '魔女',22)
        text(d,(start+480,13),f'{score} / 4',24,anchor='rt')
        text(d,(start,111),'◆ 你的回合' if side==0 else ('差 1 分获胜' if score==3 else '等待行动'),13,c=LILAC if side==0 else '#a692ad')
        if index==0:
            for j in range(4):
                x=start+106+j*88;y=48;on=j<score
                stepped(d,(x,y,40,55),PURPLE if on else EMPTY,GOLD if on else DIM)
                d.rectangle((x+4,y+4,x+36,y+51),outline=GOLD if on else '#3c2d41')
                if on: star(d,x+20,y+27,8,LIGHT)
                else: diamond(d,x+20,y+27,6,DIM)
                text(d,(x+20,y+8),('I','II','III','IV')[j],9,c=LIGHT if on else '#806e83',anchor='mt')
            d.line((start,76,start+85,76),fill=DIM)
            star(d,start+38,76,7,GOLD)
        elif index==1:
            d.line((start+22,77,start+449,77),fill=DIM,width=2)
            if score: d.line((start+22,77,start+40+(score-1)*120,77),fill=GOLD,width=2)
            for j in range(4):
                x=start+40+j*120;on=j<score
                d.ellipse((x-18,59,x+18,95),fill=PURPLE if on else BG,outline=GOLD if on else DIM,width=1)
                star(d,x,77,12,LIGHT if on else DIM)
                for dx in (-26,26): diamond(d,x+dx,77,2,GOLD if on else DIM)
        elif index==2:
            for j in range(4):
                x=start+43+j*120;on=j<score
                diamond(d,x,77,25,GOLD if on else DIM,PURPLE if on else EMPTY)
                diamond(d,x,77,19,GOLD if on else '#44334b')
                if on: star(d,x,77,10,LIGHT)
                else: diamond(d,x,77,6,DIM)
                if j<3: d.line((x+32,77,x+88,77),fill=DIM)
        else:
            for j in range(4):
                x=start+j*100;h=16+j*7;on=j<score
                stepped(d,(x,100-h,87,h),PURPLE if on else EMPTY,GOLD if on else DIM)
                if on:
                    d.line((x+7,103-h,x+80,103-h),fill=LILAC)
                    diamond(d,x+43,100-h//2,4,LIGHT,LIGHT)
            crown(d,start+448,75)
            d.line((start,104,start+398,104),fill=DIM)
    return im

for i,(key,_,_) in enumerate(NAMES):
    im=BASE.copy();im.paste(header(i),(0,0));im.save(OUT/(key+'.png'))
    header(i).save(OUT/(key+'_header.png'))
# Large headers allow direct comparison at their actual 1440px logical width.
board=Image.new('RGB',(1560,1090),'#17121c');d=ImageDraw.Draw(board)
text(d,(60,25),'塔罗竞速 · 黑金紫得分进度',33)
text(d,(60,78),'统一示例：你 2 / 4，对手 3 / 4。以名称、数字和回合标记区分双方，不靠异色。',19,c='#b29fb8')
for i,(_,name,desc) in enumerate(NAMES):
    y=136+i*226
    text(d,(60,y),name,23)
    text(d,(350,y+4),desc,18,c='#b29fb8')
    board.paste(header(i),(60,y+48))
text(d,(60,1053),'静态美术差分 / 保留四分制与命运牌双倍得分 / 未替换游戏界面',16,c='#b29fb8')
board.save(OUT/'comparison.png')
# In-context overview, all four versions at the same scale.
contact=Image.new('RGB',(1500,1040),'#17121c');dc=ImageDraw.Draw(contact)
text(dc,(34,20),'实景对照 / 同一牌桌、同一比分',27)
for i,(key,name,_) in enumerate(NAMES):
    x=34+(i%2)*738;y=80+(i//2)*470
    text(dc,(x,y),name,21)
    image=Image.open(OUT/(key+'.png')).resize((700,438),Image.Resampling.LANCZOS)
    contact.paste(image,(x,y+30))
contact.save(OUT/'in_context.png')
print(OUT/'comparison.png')
