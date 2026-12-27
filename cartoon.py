"""python cartoon.py script.txt --format reel|long|both   (one sentence per line)"""
import argparse, math, os, random, re, subprocess, sys, tempfile, urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops, features
from piper import PiperVoice, SynthesisConfig

CREAM=(244,234,214);RED=(160,35,40);SKIN=(240,190,150);HAIR=(40,25,25);INK=(35,25,30);GOLD=(240,200,90)
FPS=30;R=44100;HERE=os.path.dirname(os.path.abspath(__file__))
FONT=next((p for p in [r"C:\Windows\Fonts\NirmalaB.ttf",r"C:\Windows\Fonts\Nirmala.ttc","/usr/share/fonts/truetype/freefont/FreeSansBold.ttf"] if os.path.exists(p)),None)
# word -> element
WORDS={"gift":"तोहफ गिफ्ट उपहार","heart":"प्यार दिल मोहब्बत इश्क","flower":"फूल गुलाब","cake":"केक जन्मदिन","phone":"फोन फ़ोन मैसेज कॉल",
 "book":"किताब पढ़","clock":"घड़ी वक्त वक़्त समय साल","star":"तारे सितार सपन","sun":"सूरज सुबह धूप","moon":"चाँद चांद रात",
 "tree":"पेड़","umbrella":"छाता छतरी","cloud":"बादल बारिश"}

def font(s): return ImageFont.truetype(FONT,s,layout_engine=ImageFont.Layout.RAQM)
def has(t,keys):
    """key_ = whole word only; a_b_ = whole phrase"""
    pad=" "+re.sub(r"[।,!?.\"']"," ",t)+" "
    return any((" "+k[:-1].replace("_"," ")+" " in pad) if k.endswith("_") else k.replace("_"," ") in t for k in keys.split())

WORDS.update(car="कार_ गाड़ी",house="मकान घर",bird="चिड़िया पंछी पक्षी",balloon="गुब्बार",ring="अंगूठी",letter="चिट्ठी खत_ ख़त",chai="चाय कॉफी")
ITEMS=["ring","letter","chai","balloon","flower","gift","cake","phone","book","umbrella"]
ACTIONS={"angry":"गुस्सा नाराज़ नाराज लड़ाई झगड़ा बिछड़ दूर_","sleep":"सो_गया_ सो_गई_ सो_गए_ सो_रहा सो_रही सो_रहे सोने_ सोया_ सोई_ सोए_ नींद","sit":"बैठ","hug":"गले लिपट बाहों गहरा hug","give":"उसे_दिया_ को_दिया_ तोहफा_दिया_ गिफ्ट_दिया_ उसे_दी_ को_दी_ देता_ देती_ भेंट","cry":"रो_ रोने रोती रोता आँसू","dance":"नाच झूम डांस","wave":"अलविदा नमस्ते हाय बाय","run":"दौड़ भाग","walk":"चल घूम टहल","enter":"आई_ आया_ आए_ पहुँच"}
BGS={"rain":"बारिश बरसात","night":"रात चाँद चांद तारे","room":"घर कमरा कमरे","school":"स्कूल कॉलेज क्लास","beach":"समुद्र बीच_पर_ किनारे","day":"सुबह धूप पार्क बाहर बगीचे"}

def analyze(line,st):
    """Sentence -> scene. Tags override: [bg=beach] [actor=girl] [action=hug] [item=cake]"""
    tags=dict(re.findall(r"\[(\w+)=(\w+)\]",line));t=re.sub(r"\[.*?\]","",line).strip()
    def hit(keys): return has(t,keys)
    st["bg"]=tags.get("bg") or next((k for k,v in BGS.items() if hit(v)),st["bg"])
    if hit("बाहर") and st["bg"]=="room": st["bg"]="day"
    if st["bg"]!=st.get("last"): st["held"]={};st["last"]=st["bg"]
    girl=hit("लड़की माँ बहन पत्नी");boy=hit("लड़का लड़के मैं_ पापा भाई पति")
    if girl and not boy: actor="girl"
    elif boy and not girl: actor="boy"
    elif hit("उसने उस_लड़के"): actor="boy" if st["actor"]=="girl" else "girl"
    else: actor=st["actor"]
    actor=tags.get("actor",actor)
    action=tags.get("action") or next((k for k,v in ACTIONS.items() if hit(v)),"idle")
    item=tags.get("item") or next((k for k in ITEMS if hit(WORDS[k])),None)
    other="girl" if actor=="boy" else "boy"
    both=hit("दोनों हम_ साथ प्यार तुम") or action in("hug","give","angry")
    st["seen"]|={actor}|({other} if both else set())
    cast=[actor,other] if both else [actor]
    if action=="enter" and other in st["seen"] and not both: cast.append(other)
    st["actor"]=actor
    if action=="give":
        item=item or st["held"].get(actor) or "gift"
    if item: st["held"][actor]=item
    held=dict(st["held"])
    if action=="give": st["held"].pop(actor,None);st["held"][other]=item
    if action=="idle" and hit("दिया_ दी_") and hit("उसे_ उसको_"): action="give";both=True;cast=[actor,other];st["seen"]|={other};item=item or st["held"].get(actor) or "gift";st["held"].pop(actor,None);st["held"][other]=item;held={actor:item}
    mood="angry" if action=="angry" else "sad" if action=="cry" or hit("उदास अकेल दुख दर्द याद") else "happy"
    return dict(text=t,bg=st["bg"],actor=actor,other=other,action=action,item=item,held=held,cast=sorted(cast),mood=mood)

def cut(l):
    e=l.getchannel("A").filter(ImageFilter.MaxFilter(9)); o=Image.new("RGBA",l.size)
    sh=Image.new("RGBA",l.size,(0,0,0,0)); sh.putalpha(e.filter(ImageFilter.GaussianBlur(5)).point(lambda v:v*90//255)); o.alpha_composite(sh,(6,8))
    b=Image.new("RGBA",l.size,CREAM+(255,)); b.putalpha(e); o.alpha_composite(b); o.alpha_composite(l); return o

def limb(d,sx,sy,hx,hy,col):
    ex,ey=(sx+hx)/2+(14 if hx>sx else -14),(sy+hy)/2+18
    d.line((sx,sy,ex,ey,hx,hy),fill=col,width=28,joint="curve");d.ellipse((hx-17,hy-17,hx+17,hy+17),fill=SKIN)

def person(girl,mood,sw,blink,talk,pose="idle",item=None,face=1,swing=0,look=0):
    """face: +1 looks right. pose: idle hold give cry dance wave hug"""
    im=Image.new("RGBA",(360,620));d=ImageDraw.Draw(im);cx=180
    if girl: d.rounded_rectangle((cx-80,135,cx+80,340),50,fill=HAIR)
    for s in (-1,1):
        x=cx+s*28;e=x+s*sw*22
        if pose=="sit":
            col=(85,55,100) if girl else (45,55,80);kx=x+face*75
            d.line((x,430,kx,440,kx,510),fill=col,width=34,joint="curve");d.ellipse((kx-26,495,kx+26,527),fill=INK);continue
        d.line((x,420,e,565),fill=(85,55,100) if girl else (45,55,80),width=34);d.ellipse((e-26+look*12,550,e+26+look*12,582),fill=INK)
    top=(200,70,105) if girl else (45,105,130);hw=90 if girl else 58
    d.polygon([(cx-52,260),(cx+52,260),(cx+hw,445),(cx-hw,445)],fill=top)
    for y in range(290,400,35): d.ellipse((cx-6,y,cx+6,y+12),fill=GOLD)
    d.ellipse((cx-72,120,cx+72,268),fill=SKIN); d.chord((cx-78,105,cx+78,225),180,360,fill=HAIR)
    if girl: d.ellipse((cx+48,125,cx+78,155),fill=GOLD)
    fx=cx+look*24; k=20 if look else 29
    if look:
        ex=cx-look*56;d.ellipse((ex-13,188,ex+13,222),fill=SKIN,outline=(205,145,115),width=4)
        nx=cx+look*70;d.ellipse((nx-11,200,nx+11,220),fill=SKIN)
    for s in (-1,1):
        x=fx+s*k
        if blink or pose in("hug","sleep"): d.arc((x-12,180,x+12,200),20,160,fill=INK,width=6)
        elif mood=="angry": d.ellipse((x-7,186,x+7,202),fill=INK);d.line((x-15,174+s*9,x+15,174-s*9),fill=INK,width=6)
        elif mood=="happy" and not look: d.arc((x-13,180,x+13,206),200,340,fill=INK,width=6)
        else:
            d.ellipse((x-8+look*4,182,x+8+look*4,202),fill=INK)
            if mood=="sad": d.line((x-14,174-s*5,x+14,174+s*5),fill=INK,width=5)
        if not look or s==-look: d.ellipse((x+s*12-13,207,x+s*12+13,225),fill=(235,140,130))
    mx=fx+look*8
    if talk and pose!="hug": d.ellipse((mx-12,224,mx+12,250),fill=(120,35,40))
    elif mood=="happy": d.chord((mx-22,207,mx+22,246),0,180,fill=(120,35,40))
    else: d.arc((mx-17,228,mx+17,250),200,340,fill=INK,width=6)
    hands={s:(cx+s*(105-sw*15),385+s*sw*18) for s in (-1,1)}
    if pose in("hold","give"): hands[face]=(cx+face*(150 if pose=="give" else 100),335)
    if pose=="cry": hands={s:(cx+s*40,215) for s in (-1,1)}
    if pose=="dance": hands={s:(cx+s*120,200+s*swing*55) for s in (-1,1)}
    if pose=="wave": hands[face]=(cx+face*(115+swing*25),170)
    for s in (-1,1):
        if pose=="hug" and s==face: continue   # that arm is drawn over the partner
        limb(d,cx+s*48,285,*hands[s],top)
    if item:
        hx,hy=hands[face];el=element(item).resize((120,120))
        im.alpha_composite(el,(int(hx-60),int(hy-(100 if item in("flower","umbrella") else 70))))
        d.ellipse((hx-15,hy-13,hx+15,hy+17),fill=SKIN)
    if pose=="cry":
        for s in (-1,1): y=235+(swing+1)*30;d.ellipse((cx+s*36-7,y,cx+s*36+7,y+20),fill=(120,190,235))
    return cut(im)

def element(k):
    im=Image.new("RGBA",(220,220));d=ImageDraw.Draw(im)
    def star(x,y,r,c): d.polygon([(x+(r if i%2==0 else r*.45)*math.sin(i*math.pi/5),y-(r if i%2==0 else r*.45)*math.cos(i*math.pi/5)) for i in range(10)],fill=c)
    if k=="heart": d.ellipse((30,40,115,125),fill=RED);d.ellipse((105,40,190,125),fill=RED);d.polygon([(35,100),(185,100),(110,190)],fill=RED)
    elif k=="gift": d.rectangle((45,90,175,190),fill=RED);d.rectangle((35,65,185,95),fill=(190,50,55));d.rectangle((100,65,120,190),fill=GOLD);d.ellipse((62,30,110,66),outline=GOLD,width=10);d.ellipse((110,30,158,66),outline=GOLD,width=10)
    elif k=="flower":
        d.line((110,120,110,200),fill=(70,120,60),width=10)
        for a in range(6): x,y=110+45*math.cos(a*1.047),90+45*math.sin(a*1.047);d.ellipse((x-30,y-30,x+30,y+30),fill=(230,110,140))
        d.ellipse((85,65,135,115),fill=GOLD)
    elif k=="cake":
        d.rectangle((45,110,175,185),fill=(150,90,60));d.rectangle((45,100,175,128),fill=(240,170,190));d.rectangle((105,55,117,100),fill=(90,140,200));d.ellipse((101,28,121,58),fill=GOLD)
    elif k=="phone": d.rounded_rectangle((65,25,155,195),18,fill=INK);d.rectangle((75,45,145,170),fill=(130,200,220))
    elif k=="book": d.polygon([(25,55),(110,80),(110,185),(25,160)],fill=(70,110,160));d.polygon([(195,55),(110,80),(110,185),(195,160)],fill=(90,135,185))
    elif k=="clock": d.ellipse((30,30,190,190),fill=CREAM,outline=(100,60,40),width=14);d.line((110,110,110,60),fill=INK,width=8);d.line((110,110,148,125),fill=INK,width=8)
    elif k=="star": star(110,100,75,GOLD);star(40,170,28,GOLD);star(185,175,22,GOLD)
    elif k=="sun":
        for a in range(10): d.line((110,110,110+95*math.cos(a*.628),110+95*math.sin(a*.628)),fill=GOLD,width=9)
        d.ellipse((55,55,165,165),fill=(250,215,100))
    elif k=="moon": d.ellipse((45,40,175,170),fill=(240,232,195));d.ellipse((90,20,215,145),fill=(0,0,0,0))
    elif k=="tree": d.rectangle((98,120,122,200),fill=(100,70,50));d.ellipse((35,20,185,155),fill=(100,140,70))
    elif k=="umbrella": d.pieslice((20,30,200,190),180,360,fill=(225,170,60));d.line((110,105,110,190),fill=INK,width=9)
    elif k=="car": d.rounded_rectangle((15,100,205,165),20,fill=(200,70,60));d.polygon([(55,102),(80,62),(150,62),(178,102)],fill=(200,70,60));d.rectangle((90,72,140,100),fill=(150,205,225));[d.ellipse((x-24,142,x+24,190),fill=INK) for x in (60,160)]
    elif k=="house": d.rectangle((45,95,175,195),fill=(215,170,110));d.polygon([(30,100),(110,30),(190,100)],fill=(150,60,50));d.rectangle((95,135,125,195),fill=(110,60,45))
    elif k=="bird": d.ellipse((60,90,160,140),fill=(80,130,180));d.ellipse((135,70,185,120),fill=(80,130,180));d.polygon([(182,90),(210,100),(182,108)],fill=GOLD);d.polygon([(80,105),(120,40),(135,110)],fill=(60,100,150));d.ellipse((165,85,173,93),fill=INK)
    elif k=="balloon": d.ellipse((55,15,165,145),fill=(210,60,80));d.line((110,145,100,215),fill=INK,width=4)
    elif k=="ring": d.ellipse((55,75,165,185),outline=GOLD,width=18);d.polygon([(110,30),(140,62),(110,92),(80,62)],fill=(150,215,240))
    elif k=="letter": d.rectangle((30,60,190,165),fill=(250,245,230),outline=(170,130,90),width=6);d.line((30,60,110,120,190,60),fill=(170,130,90),width=6)
    elif k=="chai": d.rectangle((60,100,150,180),fill=(240,240,245));d.arc((125,110,185,160),270,90,fill=(240,240,245),width=12);d.rectangle((68,100,142,115),fill=(150,100,60));[d.arc((x,35,x+30,90),90,270,fill=CREAM,width=6) for x in (75,110)]
    else:
        for x,y,r in ((70,120,45),(115,90,58),(160,120,45)): d.ellipse((x-r,y-r,x+r,y+r),fill=(200,205,220))
    return cut(im)

def background(kind,W,H):
    base="day" if kind in("school","beach") else kind
    top,bot={"rain":((70,80,110),(130,130,145)),"day":((100,145,180),(175,200,200)),"night":((20,22,55),(55,50,95)),"room":((205,190,165),(220,205,180))}[base]
    im=Image.composite(Image.new("RGB",(W,H),bot),Image.new("RGB",(W,H),top),Image.linear_gradient("L").resize((W,H))).convert("RGBA")
    d=ImageDraw.Draw(im);g=int(H*.74);r=random.Random(5)
    if kind=="room":
        for x in range(0,W,40): d.line((x,0,x,g),fill=(195,178,150),width=3)
        x,y=int(W*.08),int(H*.22);d.rectangle((x,y,x+170,y+220),fill=(110,160,190),outline=(110,60,45),width=14);d.line((x+85,y,x+85,y+220),fill=(110,60,45),width=9)
        d.rectangle((0,g,W,H),fill=(135,85,60));d.ellipse((W*.15,g+40,W*.85,g+180),fill=(160,60,50),outline=GOLD,width=8)
    else:
        if kind=="night":
            for _ in range(140): x,y=r.randrange(W),r.randrange(g);d.ellipse((x,y,x+4,y+4),fill=CREAM)
        d.ellipse((-W*.3,g-130,W*.75,H+300),fill=(120,140,90));d.ellipse((W*.35,g-90,W*1.4,H+300),fill=(100,130,82))
        for x in (W*.06,W*.16,W*.86,W*.95):
            d.rectangle((x-8,g-120,x+8,g),fill=(100,70,50));d.ellipse((x-65,g-220,x+65,g-90),fill=(95,135,68),outline=CREAM,width=3)
        d.rectangle((0,g,W,H),fill=(98,122,73))
        for x in range(15,W,47):
            y=r.randrange(g+40,H-30);d.ellipse((x-9,y-9,x+9,y+9),fill=r.choice([(230,120,140),GOLD,(235,235,245)]))
    if kind=="school":
        x0,x1,y0=W*.2,W*.8,g-H*.27
        d.rectangle((x0,y0,x1,g),fill=(215,170,110),outline=CREAM,width=5);d.polygon([(x0-20,y0),(W/2,y0-H*.09),(x1+20,y0)],fill=(150,60,50))
        for k in range(4): x=x0+(x1-x0)*(.07+k*.24);d.rectangle((x,y0+30,x+(x1-x0)*.13,y0+90),fill=(110,160,190),outline=CREAM,width=4)
        d.rectangle((W/2-35,g-90,W/2+35,g),fill=(110,60,45))
    if kind=="beach":
        d.rectangle((0,g-110,W,g),fill=(60,125,165))
        for x in range(0,W,70): d.arc((x,g-80,x+50,g-50),200,340,fill=CREAM,width=4)
        d.rectangle((0,g,W,H),fill=(220,190,135))
    if kind=="night": im=Image.blend(im,Image.new("RGBA",(W,H),(20,20,60,255)),.2)
    return im

def banner(text,size,maxw,color=INK):
    f=font(size);lines=[""]
    for w in text.split():
        t=(lines[-1]+" "+w).strip()
        if f.getlength(t)>maxw and lines[-1]: lines.append(w)
        else: lines[-1]=t
    lh=int(size*1.45);w=int(max(f.getlength(l) for l in lines))+60;h=lh*len(lines)+30
    im=Image.new("RGBA",(w+40,h+40));d=ImageDraw.Draw(im);d.rounded_rectangle((20,20,w+20,h+20),12,fill=CREAM)
    for i,l in enumerate(lines): d.text((w/2+20,35+lh*i+lh/2),l,font=f,fill=color,anchor="mm")
    return cut(im)

def smooth(q): q=min(1,max(0,q));return q*q*(3-2*q)
def back(q): q=min(1,max(0,q));return 1+2.7*(q-1)**3+1.7*(q-1)**2

def load_voice(name):
    d=os.path.join(HERE,"voices");os.makedirs(d,exist_ok=True);m=f"hi_IN-{name}-medium.onnx"
    for fn in (m,m+".json"):
        p=os.path.join(d,fn)
        if not os.path.exists(p):
            urllib.request.urlretrieve(f"https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/{name}/medium/{fn}",p+".part");os.replace(p+".part",p)
    return PiperVoice.load(os.path.join(d,m))

def speak(tts,text):
    c=list(tts.synthesize(text,SynthesisConfig(length_scale=1.08)))
    x=np.concatenate([a.audio_float_array for a in c]);sr=c[0].sample_rate
    return np.interp(np.linspace(0,len(x)-1,int(len(x)*R/sr)),np.arange(len(x)),x)

def render(lines,voices,fmt,out):
    W,H=(720,1280) if fmt=="reel" else (1280,720)
    grain=Image.effect_noise((W,H),24).convert("RGB");g=int(H*.74)
    sc=1.0 if fmt=="reel" else .72
    tmp=tempfile.mkdtemp();silent=os.path.join(tmp,"v.mp4");wav=os.path.join(tmp,"a.raw")
    enc=subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-","-c:v","libx264","-crf","21","-pix_fmt","yuv420p",silent],stdin=subprocess.PIPE)
    prev=None;total=0;events=[];meta=[];st=dict(bg="day",actor="boy",held={},seen=set())
    for i,(text,v) in enumerate(zip(lines,voices)):
        sc_=analyze(text,st);text=sc_["text"];bgk=sc_["bg"];act=sc_["action"];actor=sc_["actor"];dur=max(len(v)/R+1.2,3.0 if act in("hug","give") else 0);n=int(dur*FPS);start=total/FPS;total+=n;meta.append((start,n/FPS,v,bgk))
        bg=background(bgk,W,H);cap=banner(text,40 if fmt=="reel" else 34,W-140)
        cast=sc_["cast"]
        xs={"boy":.3,"girl":.7} if len(cast)==2 else {cast[0]:.5}
        # pops: timed by the word's position in the sentence
        pops=[];words=text.split();chars=max(1,len(text))
        for j,w in enumerate(words):
            for k,keys in WORDS.items():
                if has(w,keys) and k not in [p[1] for p in pops] and k!=sc_["item"] and k not in sc_["held"].values() and not (act=="hug" and k=="heart"):
                    at=.3+(len(" ".join(words[:j]))/chars)*len(v)/R
                    side=.26 if actor=="boy" else .74
                    pos={"sun":(.83,.2),"moon":(.17,.2),"cloud":(.2,.16),"star":(.78,.12),"tree":(.1,.66),"house":(.14,.55),
                         "car":(.3,.8),"bird":(.3,.26),"balloon":(.9,.4),"clock":(.15,.33),"heart":(.5,.36),"flower":(.88,.8)}.get(k,(side,.34))
                    pops.append((at,k,(int(W*pos[0]),int(H*pos[1])),element(k),w));events.append(start+at)
        cache={}
        for f in range(n):
            t=f/FPS;im=bg.copy();talk=.3<t<.3+len(v)/R and (f//4)%2==0
            move=smooth(t/(dur*.45));swing=math.sin(t*8)
            pos={w:W*xs[w] for w in cast}
            if len(cast)==2 and act in("hug","give"):
                gap=(105 if act=="hug" else 300)*sc
                for w in cast: pos[w]+=(W/2+(-gap/2 if w=="boy" else gap/2)-pos[w])*move
            if act in("walk","run"): pos[actor]+=(t/dur-.5)*W*(.45 if act=="run" else .25)
            if act=="enter":
                edge=-200 if actor=="boy" else W+200;pos[actor]=edge+(pos[actor]-edge)*move
            given=act=="give" and t>dur*.6
            hugging=act=="hug" and move>.95
            ppl={}
            for w in cast:
                me=w==actor;face=1 if w=="boy" else -1
                if act=="angry": face=-face
                walking_=me and act in("walk","run")
                look=face if (len(cast)==2 or walking_ or act in("sit","wave","give")) else 0
                item=sc_["held"].get(w);pose="hold" if item else "idle"
                if act=="give":
                    item=sc_["item"] if (me and not given) or (not me and given) else (None if me else item)
                    pose="give" if t>dur*.25 else ("hold" if item else "idle")
                if act=="hug": item=None;pose="hug" if hugging else "idle"
                elif act in("sit","sleep"): pose=act;item=None if act=="sleep" else item
                elif act=="dance": pose="dance";item=None
                elif me and act in("cry","wave"): pose=act;item=None if act=="cry" else item
                moving=(me and act in("walk","run","enter") and not (act=="enter" and move>.99)) or (act in("hug","give") and move<.95)
                sw=round(2*math.sin(t*(12 if act=="run" else 7)))/2 if moving else 0
                sq=round(swing*2)/2 if pose in("dance","wave","cry") else 0
                key=(w,sw,f%85<5,talk and me,pose,item,sq,look)
                if key not in cache:
                    p=person(w=="girl",sc_["mood"],sw,key[2],key[3],pose,item,face,sq,look);cache[key]=p.resize((int(360*sc),int(620*sc)))
                p=cache[key]
                if pose=="sit":
                    bx=int(pos[w]);d0=ImageDraw.Draw(im);by=g-int(85*sc)
                    d0.rounded_rectangle((bx-110*sc,by,bx+110*sc,by+22*sc),6,fill=(150,100,60),outline=CREAM,width=3)
                    for lx in (-85,85): d0.line((bx+lx*sc,by+20*sc,bx+lx*sc,g+5),fill=(110,70,45),width=12)
                if pose=="sleep":
                    by=g-int(60*sc);d0=ImageDraw.Draw(im);bx=int(pos[w])
                    d0.rounded_rectangle((bx-250*sc,by,bx+250*sc,by+80*sc),20,fill=(110,75,55),outline=CREAM,width=4)
                    lie=p.rotate(90,expand=True);im.alpha_composite(lie,(bx-lie.width//2,by-int(lie.height*.68)))
                    d0=ImageDraw.Draw(im)
                    for j in range(3):
                        q=(t*.6+j/3)%1;d0.text((bx-200*sc+q*60,by-150*sc-q*130),"Z",font=font(int(30+q*30)),fill=CREAM)
                    continue
                hop=abs(math.sin(t*6))*30*sc if act=="dance" else 0
                x0_=int(pos[w]-p.width/2);y0_=int(g-p.height*.92+(40*sc if pose=="sit" else 0)+(0 if hugging else 4*math.sin(t*3+(w=="girl")*2))-hop)
                im.alpha_composite(p,(x0_,y0_));ppl[w]=(x0_,y0_)
            if hugging and len(ppl)==2:
                arms=Image.new("RGBA",(W,H));ad=ImageDraw.Draw(arms)
                def pt(w,x,y): return (ppl[w][0]+x*sc,ppl[w][1]+y*sc)
                for a_,b_,col,sh,hy in (("boy","girl",(45,105,130),228,370),("girl","boy",(200,70,105),132,300)):
                    p0=pt(a_,sh,285);p1=pt(b_,235 if b_=="girl" else 125,hy)
                    mid=((p0[0]+p1[0])/2,(p0[1]+p1[1])/2+25*sc)
                    ad.line((*p0,*mid,*p1),fill=col,width=int(30*sc),joint="curve")
                    r_=17*sc;ad.ellipse((p1[0]-r_,p1[1]-r_,p1[0]+r_,p1[1]+r_),fill=SKIN)
                im.alpha_composite(cut(arms))
                hd=ImageDraw.Draw(im)
                for k in range(9):
                    hx=W/2+math.sin(t*2+k)*40+(k-4)*55*sc;hy=g-420*sc-((t*90+k*47)%220)*sc;r_=(12+k%3*5)*sc
                    hd.ellipse((hx-r_,hy-r_,hx,hy),fill=RED);hd.ellipse((hx,hy-r_,hx+r_,hy),fill=RED);hd.polygon([(hx-r_*.95,hy-r_*.3),(hx+r_*.95,hy-r_*.3),(hx,hy+r_)],fill=RED)
            for at,k,(px,py),el,_ in pops:
                q=back((t-at)/.4)
                if t>=at and q>0:
                    if k=="car": px=int(-150+(W+300)*((t-at)/3%1))
                    if k=="bird": px=int((px+(t-at)*170)%(W+200))-100
                    if k=="balloon": py=int(py-(t-at)*45)
                    e=el.resize((max(1,int(220*q*sc)),)*2).rotate(6*math.sin(t*4),expand=False)
                    im.alpha_composite(e,(px-e.width//2,int(py-e.height/2+8*math.sin(t*3))))
            d=ImageDraw.Draw(im)
            if bgk=="rain":
                r=random.Random(7)
                for _ in range(160):
                    x=r.randrange(W);y=(r.randrange(H)+int(t*1100))%H;d.line((x,y,x-8,y+28),fill=(190,210,235),width=2)
            # camera: start on speaker, fly to each popped element, then pull back
            keys=[(0,W/2,H/2,1.0),(.6,W/2 if len(cast)==2 else W*xs[actor],g-330*sc,1.06 if len(cast)==2 else 1.15)]
            if act=="sleep": keys=[(0,W/2,H/2,1.0),(1.0,W/2,g-120*sc,1.2)]
            if act in("hug","give"): keys+=[(dur*.5,W/2,g-260*sc,1.3 if act=="give" else 1.4),(dur-.3,W/2,g-260*sc,1.45 if act=="hug" else 1.3)]
            elif sc_["item"]: keys.append((dur*.5,W*xs[actor]+(60 if actor=="boy" else -60)*sc,g-250*sc,1.45))
            for at,_,(px,py),_,_ in pops: keys+=[(at+.35,px,py,1.12 if len(cast)==2 else 1.3),(at+1.5,W/2,H/2,1.02)]
            if act not in("hug","give"): keys.append((max(keys[-1][0]+.8,dur-.7),W/2,H/2,1.02))
            keys.sort()
            a=keys[0]
            for b in keys[1:]:
                if t<b[0]:
                    q=smooth((t-max(a[0],b[0]-.55))/min(.55,max(.01,b[0]-a[0])));a=tuple(a[m]+(b[m]-a[m])*q for m in range(4));break
                a=b
            _,cx,cy,z=a;cw,ch=W/z,H/z;x0=min(max(cx-cw/2,0),W-cw);y0=min(max(cy-ch/2,0),H-ch)
            fr=im.convert("RGB").resize((W,H),Image.BILINEAR,box=(x0,y0,x0+cw,y0+ch))
            fr=ImageChops.soft_light(fr,grain).convert("RGBA")
            # screen layer: caption + keyword tag (never cropped by zoom)
            y=int(H-cap.height-(150 if fmt=="reel" else 20)+(1-back(t/.35))*200)
            fr.alpha_composite(cap,((W-cap.width)//2,y))
            for at,_,_,_,word in pops:
                if at<=t<at+1.2:
                    tag=banner(word.strip("।,!?."),64 if fmt=="reel" else 50,W-100,RED);q=max(.05,back((t-at)/.25))
                    tag=tag.resize((int(tag.width*q),int(tag.height*q)))
                    fr.alpha_composite(tag,((W-tag.width)//2,int(H*(.14 if fmt=="reel" else .1)-tag.height/2)))
            fr=fr.convert("RGB");o=fr
            if prev is not None and f<14:
                q=smooth((f+1)/14);kind=i%3
                if kind==0: o=Image.blend(prev,fr,q)
                elif kind==1:
                    o=prev.copy();o.paste(fr,(int(W*(1-q)),0))
                else:
                    m=Image.new("L",(W,H));rad=int(q*math.hypot(W,H)/2);ImageDraw.Draw(m).ellipse((W//2-rad,H//2-rad,W//2+rad,H//2+rad),fill=255);o=Image.composite(fr,prev,m)
            enc.stdin.write(o.tobytes())
        prev=fr
    enc.stdin.close();enc.wait()
    mix_audio(total/FPS,meta,events,wav)
    subprocess.run(["ffmpeg","-y","-v","error","-i",silent,"-f","f32le","-ar",str(R),"-ac","1","-i",wav,"-af","loudnorm=I=-15:TP=-1.5","-ar",str(R),"-c:v","copy","-c:a","aac","-shortest",out],check=True)

def mix_audio(length,meta,events,path):
    L=int(length*R);mu=np.zeros(L);fx=np.zeros(L);vo=np.zeros(L);rng=np.random.default_rng(3)
    def add(b,at,x):
        s=int(at*R);e=min(L,s+len(x))
        if e>s:b[s:e]+=x[:e-s]
    def tone(m,dur,dec):
        t=np.arange(int(dur*R))/R;f=440*2**((m-69)/12)
        return np.minimum(1,t/.01)*np.exp(-t*dec)*np.minimum(1,(dur-t)/.05)*(np.sin(2*np.pi*f*t)+.3*np.sin(4*np.pi*f*t))
    ch=[[57,60,64],[53,57,60],[48,52,55],[55,59,62]]
    for k in range(int(length/.375)+1):
        c=ch[(k//8)%4];add(mu,k*.375,.2*tone(c[[0,1,2,1][k%4]]+12,.9,4))
        if k%8==0:
            for m in c:add(mu,k*.375,.08*tone(m,3,.5))
    for at,dur,v,bg in meta:
        add(vo,at+.3,v)
        n=int(.45*R);add(fx,at,.2*np.convolve(rng.standard_normal(n),np.ones(12)/12,"same")*np.sin(np.linspace(0,np.pi,n))**2)
        if bg=="rain": x=rng.standard_normal(int(dur*R));add(fx,at,.022*(x-np.convolve(x,np.ones(8)/8,"same")))
    for at in events:
        t=np.arange(int(.14*R))/R;add(fx,at,.3*np.sin(2*np.pi*(300*t+2500*t*t))*np.exp(-t*18));add(fx,at+.1,.1*tone(84,.7,6))
    vo*=.85/max(1e-6,np.abs(vo).max())
    duck=np.clip(np.convolve((np.abs(vo)>.02)*1.0,np.ones(R//4)/(R//4),"same")*2,0,1)
    mix=vo+fx+mu*(.5-.3*duck);mix*=np.minimum(1,(L-np.arange(L))/(R*1.2));mix*=min(1,.95/np.abs(mix).max())
    mix.astype(np.float32).tofile(path)

if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("script");a.add_argument("--format",choices=["reel","long","both"],default="both");a.add_argument("--voice",default="priyamvada");a=a.parse_args()
    if not FONT or not features.check("raqm"): sys.exit("Hindi font / libraqm missing: see README.txt")
    text=open(a.script,encoding="utf-8-sig").read()
    allowed=dict(bg=list(BGS),actor=["boy","girl"],action=list(ACTIONS)+["idle"],item=ITEMS)
    bad=[f"[{k}={v}]" for k,v in re.findall(r"\[(\w+)=(\w+)\]",text) if v not in allowed.get(k,[])]
    if bad: sys.exit("Galat tag: "+", ".join(bad)+"  (sahi tags README.md mein hain)")
    lines=[l.strip() for l in text.replace("। ","।\n").splitlines() if l.strip()]
    lines=[l for l in lines if re.sub(r"\[.*?\]","",l).strip(" ।")]
    if not lines: sys.exit("script khali hai")
    if not any("\u0900"<=ch<="\u097f" for ch in " ".join(lines)): sys.exit("Script Hindi (Devanagari) mein likho")
    tts=load_voice(a.voice);voices=[speak(tts,re.sub(r"\[.*?\]","",l)) for l in lines]
    os.makedirs("output",exist_ok=True)
    for fm in (["reel","long"] if a.format=="both" else [a.format]):
        render(lines,voices,fm,os.path.join("output",f"{fm}.mp4"));print("done:",fm)
