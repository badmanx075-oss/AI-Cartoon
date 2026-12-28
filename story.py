"""python story.py input/script.txt --format reel|long|both
Gemini plans every scene (GEMINI_API_KEY). --storyboard file.json skips the AI call."""
import argparse, json, math, os, random, re, subprocess, sys, tempfile, time, urllib.request, urllib.error
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageChops, ImageEnhance
from cartoon import CREAM,RED,SKIN,HAIR,INK,GOLD,FPS,R,cut,banner,smooth,back,load_voice,speak,limb,font

OPT = dict(
 bg="street city village slum_home poor_room rich_room mansion construction road park school beach temple office hospital cafe sky".split(),
 time=["day","evening","night"], weather=["none","rain","snow"],
 action="idle walk run enter exit hug give hold sit sleep cry dance wave work argue laugh think".split(),
 emotion="neutral happy sad angry surprised love".split(), pos=["left","center","right"],
 camera="wide zoom_in zoom_out pan_left pan_right closeup".split(),
 fx="hearts sparkles petals money confetti leaves dust shake flash sepia vignette spotlight".split(),
 sfx="whoosh pop chime thunder heartbeat coins car_horn birds crickets sad_note hammer applause boing".split(),
 transition="fade slide circle zoom flash".split(), music=["happy","comedy","sad","romantic","tense"])
COLORS=dict(blue=(45,105,130),pink=(200,70,105),green=(70,125,80),red=(165,50,50),yellow=(215,160,50),purple=(110,75,140),white=(225,222,210),brown=(135,100,70),grey=(115,115,120),black=(50,48,55),orange=(210,115,50))

PROMPT = """You are the director of a Hindi paper-cutout cartoon video. Read the WHOLE story first, then plan one scene for every numbered line.
Understand meaning, not keywords: negation ("बड़ा घर न था" means show poverty, not a big house), names, who is speaking about whom, time passing.
Keep each character's look identical in every scene. Create every person the story mentions or implies (parents, siblings, relatives, friends, boss, neighbours) as separate characters. Show those relevant to the line (max 5). Set "crowd" 0-4 for passers-by where a real place would have people. Consecutive lines are one continuous story: keep place and people consistent. A narration-only line can show a symbolic situation.
A line written as 'नाम: ...' is spoken by that character. Use speaker=narrator for storytelling. The speaker must be in chars. Use bg street/road/village/city for outdoor life with houses.
Return ONLY JSON:
{"title":"short Hindi title",
 "characters":[{"id":"aryan","name":"आर्यन","gender":"m|f","age":"child|teen|adult|old","wealth":"poor|normal|rich","color":"<color>"}],
 "scenes":[{"line":1,"speaker":"<character id if the line is spoken by that character, else narrator>","bg":"","time":"","weather":"","music":"","camera":"","transition":"",
   "chars":[{"id":"","action":"","emotion":"","pos":"","hold":"<one emoji or empty>"}],
   "props":[{"emoji":"<one emoji>","x":0.8,"y":0.2,"size":1.0,"word":"<exact Hindi word from the line that triggers it>"}],
   "fx":[],"sfx":[],"crowd":0,"keyword":"<most important Hindi word or short phrase from the line>"}]}
x,y are screen fractions; keep sky objects in corners (y<0.3), ground objects near y=0.68, never cover faces (middle area y 0.4-0.65).
Use 1-4 props per scene. Allowed values: """+json.dumps(OPT)+" colors: "+", ".join(COLORS)

def split_lines(text,max_words=14):
    """Any pasted text -> shots of about 6 seconds, cut at natural pauses."""
    out=[];JOIN={"और","लेकिन","पर","मगर","क्योंकि","तो","जो","जब","तब","कि","फिर"}
    for sent in re.split(r"(?<=[।!?.])\s+|(?<=[।!?])|[\n|]+",text):
        words=sent.split()
        while len(words)>max_words:
            window=range(6,min(max_words,len(words)-4)+1)
            cut_=max((i for i in window if words[i-1].endswith((",",";"))),default=None) or \
                 max((i for i in window if words[i] in JOIN),default=None) or min(max_words,(len(words)+1)//2)
            out.append(" ".join(words[:cut_]));words=words[cut_:]
        if " ".join(words).strip(" ।,.!?"): out.append(" ".join(words))
    return out

SPK=re.compile(r"^\s*([^:：।!?]{1,20}?)\s*[:：]\s*(.+)$")
def script_lines(text):
    """'नाम: संवाद' keeps its speaker on every shot; other lines are narration."""
    out=[]
    for raw in re.split(r"[\n|]+",text):
        m=SPK.match(raw);who,body=(m[1],m[2]) if m else ("",raw)
        out+=[(who,l) for l in split_lines(body)]
    return out

def voice_for(c,narr):
    """(piper voice, pitch) by gender and age"""
    if narr or c is None: return "rohan",1.0
    girl=c.get("gender")=="f";age=c.get("age","adult")
    pitch={"child":1.32,"teen":1.12,"adult":1.0,"old":.88}.get(age,1.0)
    return ("priyamvada" if girl else "pratham"),pitch

_V={}
def say(text,name,pitch):
    from piper import SynthesisConfig
    if name not in _V: _V[name]=load_voice(name)
    ch=list(_V[name].synthesize(text,SynthesisConfig(length_scale=1.06*pitch)))
    x=np.concatenate([a.audio_float_array for a in ch]);sr=ch[0].sample_rate*pitch
    return np.interp(np.linspace(0,len(x)-1,int(len(x)*R/sr)),np.arange(len(x)),x)

def ask_gemini(lines):
    key=os.environ.get("GEMINI_API_KEY","").strip()
    if not key: sys.exit("GEMINI_API_KEY nahi mili. GitHub: Settings > Secrets and variables > Actions")
    body=json.dumps({"systemInstruction":{"parts":[{"text":PROMPT}]},
        "contents":[{"parts":[{"text":"\n".join(f"{i+1}. {l}" for i,l in enumerate(lines))}]}],
        "generationConfig":{"responseMimeType":"application/json","temperature":0.4}}).encode()
    models=[m for m in [os.environ.get("GEMINI_MODEL"),"gemini-3.8-flash","gemini-3.5-flash-lite","gemini-3.1-flash-lite"] if m]
    errors=[]
    for m in models:
        for attempt in range(3):
            try:
                req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",body,
                    {"Content-Type":"application/json","x-goog-api-key":key})
                res=json.load(urllib.request.urlopen(req,timeout=240))
                txt="".join(p.get("text","") for p in res["candidates"][0]["content"]["parts"])
                plan=json.loads(re.sub(r"^```(json)?|```$","",txt.strip()))
                if len(plan["scenes"])<len(lines): raise ValueError("scenes kam aaye")
                print("AI model:",m);return plan
            except urllib.error.HTTPError as e:
                errors.append(f"{m}: HTTP {e.code} {e.read()[:200]!r}")
                if e.code in(429,500,503) and attempt<2: time.sleep(30);continue
                break
            except Exception as e:
                errors.append(f"{m}: {e!r}")
    sys.exit("Gemini se plan nahi mila:\n"+"\n".join(errors[-6:]))

def clean(plan,n):
    """AI output is never trusted: unknown values fall back to safe defaults."""
    def pick(v,k,d): return v if v in OPT[k] else d
    def num(v,d,lo,hi):
        try: return min(hi,max(lo,float(v)))
        except (TypeError,ValueError): return d
    cast={str(c.get("id")):c for c in plan.get("characters",[]) if c.get("id")}
    by={int(num(s.get("line"),i+1,1,n)):s for i,s in enumerate(plan.get("scenes",[]))}
    out=[]
    for i in range(1,n+1):
        s=by.get(i,{})
        out.append(dict(speaker=str(s.get("speaker") or "narrator"),bg=pick(s.get("bg"),"bg","park"),time=pick(s.get("time"),"time","day"),weather=pick(s.get("weather"),"weather","none"),
          camera=pick(s.get("camera"),"camera","zoom_in"),transition=pick(s.get("transition"),"transition","fade"),music=pick(s.get("music"),"music","happy"),
          crowd=int(num(s.get("crowd"),0,0,4)),keyword=str(s.get("keyword") or "")[:30],
          fx=[x for x in s.get("fx") or [] if x in OPT["fx"]][:3],sfx=[x for x in s.get("sfx") or [] if x in OPT["sfx"]][:3],
          chars=[dict(id=str(c.get("id")),action=pick(c.get("action"),"action","idle"),emotion=pick(c.get("emotion"),"emotion","neutral"),
                      pos=pick(c.get("pos"),"pos","center"),hold=str(c.get("hold") or "")) for c in (s.get("chars") or [])[:5] if str(c.get("id")) in cast],
          props=[dict(emoji=str(p["emoji"]),x=num(p.get("x"),.8,.08,.92),y=num(p.get("y"),.2,.08,.72),size=num(p.get("size"),1,.5,2),word=str(p.get("word") or ""))
                 for p in (s.get("props") or [])[:4] if p.get("emoji")]))
    return cast,out,str(plan.get("title") or "")[:40]

# ---------- art ----------
EMOJI_FONT=next((p for p in ["/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",r"C:\Windows\Fonts\seguiemj.ttf"] if os.path.exists(p)),None)
_E={}
def sticker(ch,size):
    if (ch,size) not in _E:
        im=Image.new("RGBA",(180,180))
        if EMOJI_FONT:
            try: ImageDraw.Draw(im).text((90,90),ch,font=ImageFont.truetype(EMOJI_FONT,109),anchor="mm",embedded_color=True)
            except Exception as e: print("emoji skip:",ch,e)
        box=im.getbbox()
        if box:
            im=im.crop(box);im.thumbnail((140,140));pad=Image.new("RGBA",(im.width+30,im.height+30));pad.alpha_composite(im,(15,15));im=cut(pad)
        _E[ch,size]=im.resize((max(1,int(im.width*size/150)),max(1,int(im.height*size/150))))
    return _E[ch,size]

def person(c,emo,action,hold,look,blink,talk,walk,swing):
    girl=c.get("gender")=="f";age=c.get("age","adult");w=c.get("wealth","normal")
    top=COLORS.get(c.get("color"),(200,70,105) if girl else (45,105,130))
    if w=="poor": top=tuple(int(v*.7+45) for v in top)
    hair=(200,198,195) if age=="old" else HAIR
    im=Image.new("RGBA",(360,620));d=ImageDraw.Draw(im);cx=180
    if girl:
        if age=="old": d.ellipse((cx-45-look*40,85,cx+45-look*40,165),fill=hair)
        else: d.rounded_rectangle((cx-80,135,cx+80,340),50,fill=hair)
    leg=(85,55,100) if girl else (45,55,80)
    for s in (-1,1):
        x=cx+s*28;e=x+s*walk*22
        if action=="sit":
            kx=x+(look or 1)*75;d.line((x,430,kx,440,kx,510),fill=leg,width=34,joint="curve");d.ellipse((kx-26,495,kx+26,527),fill=INK)
        else:
            d.line((x,420,e,565),fill=leg,width=34);d.ellipse((e-26+look*12,550,e+26+look*12,582),fill=(120,80,55) if w=="poor" else INK)
    hw=92 if girl else 58
    d.polygon([(cx-52,260),(cx+52,260),(cx+hw,445),(cx-hw,445)],fill=top)
    if w=="poor":
        for x,y in ((cx-35,330),(cx+12,385)): d.rectangle((x,y,x+30,y+28),fill=(160,135,105),outline=INK,width=2)
    elif w=="rich":
        d.line((cx-hw+5,437,cx+hw-5,437),fill=GOLD,width=10)
        if girl: d.arc((cx-30,250,cx+30,300),0,180,fill=GOLD,width=7)
        else: d.polygon([(cx,262),(cx-13,285),(cx,370),(cx+13,285)],fill=RED)
    else:
        for y in range(290,400,35): d.ellipse((cx-6,y,cx+6,y+12),fill=GOLD)
    if girl and age=="old": d.line((cx-50,262,cx+45,440),fill=CREAM,width=16)
    d.ellipse((cx-72,120,cx+72,268),fill=SKIN);d.chord((cx-78,105,cx+78,225),180,360,fill=hair)
    if girl and age!="old": d.ellipse((cx+48,125,cx+78,155),fill=GOLD)
    fx=cx+look*24;k=20 if look else 29
    if look:
        ex=cx-look*56;d.ellipse((ex-13,188,ex+13,222),fill=SKIN,outline=(205,145,115),width=4)
        nx=cx+look*70;d.ellipse((nx-11,200,nx+11,220),fill=SKIN)
    for s in (-1,1):
        x=fx+s*k
        if blink or action in("hug","sleep") or emo=="love": d.arc((x-12,180,x+12,204),200,340,fill=INK,width=6)
        else:
            r=11 if emo=="surprised" else 8
            d.ellipse((x-r+look*4,192-r-2,x+r+look*4,192+r+2),fill=INK)
            if emo=="angry": d.line((x-15,172+s*9,x+15,172-s*9),fill=INK,width=6)
            elif emo=="sad": d.line((x-14,172-s*5,x+14,172+s*5),fill=INK,width=5)
        if age=="old": d.ellipse((x-19,174,x+19,210),outline=(90,80,80),width=4)
        if not look or s==-look: d.ellipse((x+s*12-13,207,x+s*12+13,225),fill=(235,140,130))
    mx=fx+look*8;mouth=(120,35,40)
    if talk or emo=="surprised" or action=="laugh": d.ellipse((mx-12,224,mx+12,252),fill=mouth)
    elif emo in("happy","love"): d.chord((mx-22,207,mx+22,246),0,180,fill=mouth)
    elif emo in("sad","angry"): d.arc((mx-17,228,mx+17,250),200,340,fill=INK,width=6)
    else: d.line((mx-13,236,mx+13,236),fill=INK,width=6)
    if age=="old" and not girl: d.chord((mx-28,216,mx+28,240),180,360,fill=hair)
    face=look or 1
    hands={s:[cx+s*(105-walk*15),385+s*walk*18] for s in (-1,1)}
    if action in("hold","give") or hold: hands[face]=[cx+face*(150 if action=="give" else 100),335]
    if action=="cry": hands={s:[cx+s*40,215] for s in (-1,1)}
    if action=="dance": hands={s:[cx+s*120,200+s*swing*55] for s in (-1,1)}
    if action=="wave": hands[face]=[cx+face*(115+swing*25),170]
    if action=="work": hands={s:[cx+s*72,105+swing*5] for s in (-1,1)}
    if action=="think": hands[face]=[cx+face*35,262]
    for s in (-1,1):
        if action=="hug" and s==face: continue
        limb(d,cx+s*48,285,*hands[s],top)
    if action=="work":
        for row,n in ((0,3),(1,2)):
            for j in range(n): x=cx-n*31+j*62;y=78-row*32+swing*5;d.rectangle((x,y,x+58,y+29),fill=(170,80,55),outline=CREAM,width=3)
        for k_ in range(2): y=150+((swing+1)*40+k_*30)%80;d.ellipse((cx+80+k_*10,y,cx+92+k_*10,y+17),fill=(130,195,235))
    if hold and action not in("cry","dance","work","hug"):
        hx,hy=hands[face];el=sticker(hold,115)
        im.alpha_composite(el,(int(hx-el.width/2),int(hy-el.height*.7)));d.ellipse((hx-15,hy-10,hx+15,hy+20),fill=SKIN)
    if action=="cry":
        for s in (-1,1): y=235+(swing+1)*30;d.ellipse((cx+s*36-7,y,cx+s*36+7,y+20),fill=(120,190,235))
    out=cut(im)
    if age=="child":
        small=out.resize((260,446));out=Image.new("RGBA",(360,620));out.alpha_composite(small,(50,155))
    return out

def backdrop(bg,tod,W,H):
    top,bot=dict(day=((105,155,195),(200,215,205)),evening=((95,65,110),(235,150,100)),night=((18,20,50),(60,52,95)))[tod]
    im=Image.composite(Image.new("RGB",(W,H),bot),Image.new("RGB",(W,H),top),Image.linear_gradient("L").resize((W,H))).convert("RGBA")
    d=ImageDraw.Draw(im);g=int(H*.66);r=random.Random(sum(map(ord,bg)))
    def box(x0,y0,x1,y1,c,o=CREAM): d.rectangle((x0,y0,x1,y1),fill=c,outline=o,width=4)
    def tree(x,s=1): d.rectangle((x-9,g-130*s,x+9,g),fill=(100,70,50));d.ellipse((x-70*s,g-240*s,x+70*s,g-90*s),fill=(90,130,66),outline=CREAM,width=3)
    def windows(x0,y0,x1,y1,step,c):
        for x in range(int(x0)+18,int(x1)-30,step):
            for y in range(int(y0)+20,int(y1)-40,step+8): box(x,y,x+step*.45,y+step*.55,c)
    if tod=="night":
        for _ in range(130): x,y=r.randrange(W),r.randrange(g);d.ellipse((x,y,x+4,y+4),fill=CREAM)
    elif bg not in("poor_room","rich_room","office","hospital","cafe"):
        for x,y in ((W*.15,H*.13),(W*.6,H*.08)):
            for dx,dy,q in ((0,10,34),(40,0,48),(90,14,30)): d.ellipse((x+dx-q,y+dy-q,x+dx+q,y+dy+q),fill=(235,232,225))
    lit=(250,215,120) if tod!="day" else (125,170,200)
    ground=(98,122,73)
    indoor=bg in("poor_room","rich_room","office","hospital","cafe")
    if indoor:
        wall=dict(poor_room=(160,130,105),rich_room=(150,80,90),office=(175,190,200),hospital=(205,225,220),cafe=(190,140,100))[bg]
        d.rectangle((0,0,W,g),fill=wall)
        for x in range(0,W,46): d.line((x,0,x,g),fill=tuple(v-14 for v in wall),width=3)
        d.rectangle((0,g,W,H),fill=(130,88,62))
        wx,wy=W*.07,H*.2;box(wx,wy,wx+170,wy+200,top,(110,70,50));d.line((wx+85,wy,wx+85,wy+200),fill=(110,70,50),width=8)
        if bg=="poor_room":
            for _ in range(9): x,y=r.randrange(W),r.randrange(int(g*.9));d.line((x,y,x+20,y+35,x+8,y+70),fill=(110,85,70),width=3)
            d.line((W*.8,0,W*.8,H*.18),fill=INK,width=3);d.ellipse((W*.8-18,H*.18,W*.8+18,H*.18+40),fill=(250,215,120))
        if bg=="rich_room":
            cx=W*.5;d.line((cx,0,cx,H*.1),fill=GOLD,width=5)
            for k in range(-3,4): d.ellipse((cx+k*32-9,H*.1+abs(k)*-7+28,cx+k*32+9,H*.1+abs(k)*-7+52),fill=(255,230,150))
            box(W*.72,H*.22,W*.92,H*.36,(90,130,120),GOLD);d.ellipse((W*.1,g+30,W*.9,g+170),fill=(120,35,45),outline=GOLD,width=8)
        if bg=="office": box(W*.62,H*.2,W*.94,H*.32,(240,240,235));d.line((W*.65,H*.29,W*.73,H*.24,W*.8,H*.27,W*.9,H*.22),fill=RED,width=6)
        if bg=="hospital": cx,cy=W*.8,H*.26;box(cx-45,cy-45,cx+45,cy+45,(245,245,240));d.rectangle((cx-10,cy-32,cx+10,cy+32),fill=RED);d.rectangle((cx-32,cy-10,cx+32,cy+10),fill=RED)
        if bg=="cafe": d.line((0,H*.15,W,H*.15),fill=INK,width=3);[d.ellipse((x-10,H*.15,x+10,H*.15+26),fill=(255,215,130)) for x in range(30,W,90)]
    else:
        d.ellipse((-W*.3,g-130,W*.75,H+300),fill=(120,140,90));d.ellipse((W*.35,g-90,W*1.4,H+300),fill=(100,130,82))
    if bg=="street":
        x=-30;k=0
        while x<W:
            w=r.randrange(190,260);h=r.randrange(230,330);col=[(255,190,90),(120,200,230),(245,130,130),(150,215,130),(215,160,235)][k%5]
            box(x,g-h,x+w,g,col);d.polygon([(x-14,g-h),(x+w/2,g-h-85),(x+w+14,g-h)],fill=(200,75,55),outline=CREAM)
            box(x+25,g-h+45,x+80,g-h+105,(140,215,250));box(x+w-80,g-h+45,x+w-25,g-h+105,(140,215,250));box(x+w/2-30,g-105,x+w/2+30,g,(130,80,50));x+=w+12;k+=1
        ground=(185,175,165)
    if bg=="city":
        x=0
        while x<W: w=r.randrange(90,160);h=r.randrange(int(H*.16),int(H*.36));box(x,g-h,x+w,g,r.choice([(150,110,120),(105,120,150),(170,135,105)]));windows(x,g-h,x+w,g,38,lit);x+=w+6
        ground=(95,92,100)
    elif bg=="village":
        for x in (.04,.62): x*=W;box(x,g-170,x+210,g,(190,145,100));d.polygon([(x-25,g-170),(x+105,g-270),(x+235,g-170)],fill=(150,110,60));box(x+80,g-95,x+130,g,(100,65,45))
        tree(W*.5);tree(W*.95);ground=(160,130,85)
    elif bg=="slum_home":
        for k in range(5):
            x=k*W/5-20;h=150+r.randrange(80);box(x,g-h,x+W/5+10,g,r.choice([(150,115,90),(120,130,120),(165,140,100)]),INK)
            d.polygon([(x-10,g-h),(x+W/5+20,g-h-25),(x+W/5+20,g-h),(x-10,g-h+18)],fill=(110,95,85));box(x+30,g-90,x+75,g,(85,60,45),INK)
        ground=(140,112,80)
    elif bg=="mansion":
        x0,x1,y0=W*.1,W*.9,g-H*.3;box(x0,y0,x1,g,(232,215,185));d.polygon([(x0-25,y0),(W/2,y0-H*.1),(x1+25,y0)],fill=(140,55,55))
        windows(x0,y0,x1,g-60,int(W*.11),lit)
        for k in range(6): x=x0+20+k*(x1-x0-40)/5;box(x-9,g-130,x+9,g,(245,240,225))
        for x in range(0,W,34): d.line((x,g-55,x,g+10),fill=(60,50,55),width=6)
        d.line((0,g-45,W,g-45),fill=(60,50,55),width=7)
    elif bg=="construction":
        for x in range(int(W*.5),int(W),90): d.line((x,g,x,g-H*.34),fill=(120,100,75),width=11)
        for k in range(4): y=g-k*H*.11;d.line((W*.5,y,W,y),fill=(120,100,75),width=11)
        box(W*.04,g-200,W*.34,g,(165,80,55))
        for y in range(g-200,g,28): d.line((W*.04,y,W*.34,y),fill=CREAM,width=3)
        d.line((W*.4,g,W*.4,H*.14,W*.78,H*.14),fill=GOLD,width=14);d.line((W*.7,H*.14,W*.7,H*.26),fill=INK,width=4)
        ground=(165,135,95)
    elif bg=="road":
        tree(W*.07);tree(W*.93);ground=(98,122,73)
    elif bg=="school":
        box(W*.15,g-H*.26,W*.85,g,(215,170,110));d.polygon([(W*.13,g-H*.26),(W/2,g-H*.35),(W*.87,g-H*.26)],fill=(150,60,50));windows(W*.15,g-H*.26,W*.85,g-70,int(W*.12),lit);box(W/2-35,g-90,W/2+35,g,(110,60,45))
    elif bg=="temple":
        box(W*.28,g-200,W*.72,g,(225,190,140));d.polygon([(W*.33,g-200),(W/2,g-420),(W*.67,g-200)],fill=(195,85,55));d.line((W/2,g-420,W/2,g-490),fill=GOLD,width=6);d.polygon([(W/2,g-490),(W/2+55,g-470),(W/2,g-450)],fill=(230,120,40));box(W/2-35,g-105,W/2+35,g,(90,50,40))
        tree(W*.08);tree(W*.92)
    elif bg in("park","sky"):
        for x in (.06,.17,.85,.95): tree(W*x)
    if not indoor:
        if bg=="beach": d.rectangle((0,g-110,W,g),fill=(60,125,165));[d.arc((x,g-80,x+50,g-50),200,340,fill=CREAM,width=4) for x in range(0,W,70)];ground=(220,190,135)
        d.rectangle((0,g,W,H),fill=ground)
        if bg=="street":
            d.line((0,g+int(H*.14),W,g+int(H*.14)),fill=CREAM,width=8);d.rectangle((0,g+int(H*.15),W,H),fill=(85,82,92));[d.rectangle((x,g+int(H*.23),x+65,g+int(H*.23)+12),fill=GOLD) for x in range(10,W,120)]
        if bg=="road":
            d.rectangle((0,g+25,W,g+200),fill=(75,72,80));[d.rectangle((x,g+107,x+60,g+118),fill=CREAM) for x in range(10,W,110)]
        else:
            for _ in range(int(W/22)):
                x,y=r.randrange(W),r.randrange(g+25,H);c=r.choice([(230,120,140),GOLD,(235,235,245)]) if bg in("park","mansion","temple") else tuple(v-30 for v in ground)
                d.ellipse((x,y,x+13,y+9),fill=c)
    if tod=="night": im=Image.blend(im,Image.new("RGBA",(W,H),(18,18,55,255)),.25)
    return im

def shadow(im,x0,y0,x1,y1):
    w,h=max(2,int(x1-x0)),max(2,int(y1-y0));e=Image.new("RGBA",(w,h));ImageDraw.Draw(e).ellipse((0,0,w-1,h-1),fill=(0,0,0,65))
    big=Image.new("RGBA",im.size);big.paste(e,(int(x0),int(y0)));im.alpha_composite(big)

# ---------- sound ----------
rng=np.random.default_rng(3)
def T(sec): return np.arange(int(sec*R))/R
def tone(f,sec,dec): t=T(sec);return np.minimum(1,t/.01)*np.exp(-t*dec)*np.minimum(1,(sec-t)/.05)*(np.sin(2*np.pi*f*t)+.3*np.sin(4*np.pi*f*t))
def noise(sec,k): x=rng.standard_normal(int(sec*R));return np.convolve(x,np.ones(k)/k,"same")
def seq(notes,gap,sec,dec):
    out=np.zeros(int((gap*len(notes)+sec)*R))
    for i,f in enumerate(notes):
        x=tone(f,sec,dec);s=int(i*gap*R);out[s:s+len(x)]+=x
    return out
def sfx(name):
    if name=="boing": t=T(.5);return .25*np.sin(2*np.pi*(220*t+60*np.sin(2*np.pi*9*t)*t+200*t*t))*np.exp(-t*5)
    if name=="whoosh": x=noise(.5,12);return .25*x*np.sin(np.linspace(0,np.pi,len(x)))**2
    if name=="pop": t=T(.14);return .3*np.sin(2*np.pi*(300*t+2500*t*t))*np.exp(-t*18)
    if name=="chime": return .12*seq([523,659,784,1047],.12,1.0,4)
    if name=="thunder": x=noise(1.8,120);return 2.0*x*np.exp(-T(1.8)[:len(x)]*2.2)
    if name=="heartbeat": return .6*seq([60,55,0,60,55],.2,.18,18)
    if name=="coins": return .08*seq([2100,2600,2300,2900,2500],.07,.25,16)
    if name=="car_horn": return .12*(tone(392,.6,.5)+tone(494,.6,.5))
    if name=="birds": return .06*seq([2800,3400,3000,0,3200,3600],.11,.09,20)
    if name=="crickets": t=T(2.0);return .03*np.sin(2*np.pi*4200*t)*(np.sin(2*np.pi*22*t)>0)*(np.sin(2*np.pi*2.2*t)>0)
    if name=="sad_note": return .14*seq([440,415,349],.45,1.1,2.2)
    if name=="hammer": return .3*seq([180,0,180,0,180],.22,.09,45)
    x=noise(1.8,3);return .07*x*(rng.random(len(x))>.6)*np.sin(np.linspace(0,np.pi,len(x)))   # applause
CHORDS=dict(happy=([[60,64,67],[65,69,72],[67,71,74],[60,64,67]],.34),romantic=([[57,60,64],[53,57,60],[48,52,55],[55,59,62]],.4),
            comedy=([[60,64,67],[67,71,74],[65,69,72],[67,71,74]],.22),
            sad=([[57,60,64],[50,53,57],[52,55,59],[57,60,64]],.6),tense=([[45,48,51],[44,47,50]],.3))

def mix_audio(clips,path):
    L=int(sum(c["dur"] for c in clips)*R);mu=np.zeros(L);fx=np.zeros(L);vo=np.zeros(L);at=0
    def add(b,t,x):
        s=int(t*R);e=min(L,s+len(x))
        if e>s:b[s:e]+=x[:e-s]
    for i,c in enumerate(clips):
        chords,beat=CHORDS[c["music"]]
        for k in range(int(c["dur"]/beat)):
            ch=chords[(k//8)%len(chords)];f=lambda m:440*2**((m-69)/12)
            add(mu,at+k*beat,.18*tone(f(ch[[0,1,2,1][k%4]]+12),.9,4))
            if k%8==0:
                for m in ch: add(mu,at+k*beat,.07*tone(f(m),2.4,.6))
        add(vo,at+.3,c["voice"])
        if i: add(fx,at,sfx("whoosh"))
        for j,n in enumerate(c["sfx"]): add(fx,at+.4+j*.5,sfx(n))
        for t in c["pops"]: add(fx,at+t,sfx("pop"))
        if c["rain"]: add(fx,at,.025*(rng.standard_normal(int(c["dur"]*R))))
        at+=c["dur"]
    vo*=.85/max(1e-6,np.abs(vo).max())
    duck=np.clip(np.convolve((np.abs(vo)>.02)*1.0,np.ones(R//4)/(R//4),"same")*2,0,1)
    mix=vo+fx+mu*(.5-.3*duck);mix*=np.minimum(1,(L-np.arange(L))/(R*1.2));mix*=min(1,.95/np.abs(mix).max())
    mix.astype(np.float32).tofile(path)

# ---------- video ----------
def particles(d,kind,t,W,H):
    r=random.Random(11)
    for k in range(34):
        x0,y0,sp=r.randrange(W),r.randrange(H),r.uniform(60,190)
        x=(x0+28*math.sin(t*2+k))%W;down=(y0+t*sp)%H;up=(y0-t*sp)%H;s=r.randrange(6,14)
        if kind=="hearts": d.ellipse((x-s,up-s,x,up),fill=RED);d.ellipse((x,up-s,x+s,up),fill=RED);d.polygon([(x-s,up-s*.3),(x+s,up-s*.3),(x,up+s)],fill=RED)
        elif kind=="sparkles":
            q=s*1.6*max(0,math.sin(t*4+k));d.polygon([(x,y0-q),(x+q/4,y0-q/4),(x+q,y0),(x+q/4,y0+q/4),(x,y0+q),(x-q/4,y0+q/4),(x-q,y0),(x-q/4,y0-q/4)],fill=(255,235,160))
        elif kind=="petals": d.ellipse((x,down,x+s*1.6,down+s),fill=(235,130,155))
        elif kind=="leaves": d.ellipse((x,down,x+s*2,down+s),fill=(195,125,50))
        elif kind=="confetti": d.rectangle((x,down,x+s,down+s*1.8),fill=list(COLORS.values())[k%11])
        elif kind=="money": d.rectangle((x,down,x+s*3.6,down+s*1.8),fill=(120,165,100),outline=CREAM,width=2);d.ellipse((x+s*1.3,down+s*.3,x+s*2.3,down+s*1.5),fill=CREAM)
        elif kind=="dust": d.ellipse((x,H*.7+(y0%int(H*.2))-s,x+s*2,H*.7+(y0%int(H*.2))+s),fill=(200,175,135))
        elif kind=="snow": d.ellipse((x,down,x+s*.7,down+s*.7),fill=(245,248,255))
        elif kind=="rain":
            for j in range(4): xx=(x+j*173)%W;yy=(y0+j*311+t*1100)%H;d.line((xx,yy,xx-8,yy+28),fill=(190,210,235),width=2)

def render(lines,cast,scenes,title,voices,speakers,fmt,out):
    W,H=(720,1280) if fmt=="reel" else (1280,720);hz=int(H*.66);g=hz+int(H*.085);sc=1.0 if fmt=="reel" else .74
    tmp=tempfile.mkdtemp();silent=os.path.join(tmp,"v.mp4");raw=os.path.join(tmp,"a.raw")
    enc=subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-","-c:v","libx264","-crf","21","-pix_fmt","yuv420p",silent],stdin=subprocess.PIPE)
    grain=Image.effect_noise((W,H),22).convert("RGB")
    yy,xx=np.mgrid[0:H,0:W];rad=np.sqrt(((xx-W/2)/(W/2))**2+((yy-H/2)/(H/2))**2)
    vig=Image.fromarray((np.clip((rad-.65)*1.4,0,1)*190).astype(np.uint8));black=Image.new("RGB",(W,H),(10,8,14))
    prev=None;clips=[]
    for i,(line,s,v) in enumerate(zip(lines,scenes,voices)):
        dur=max(len(v)/R+1.0,2.8);bg=backdrop(s["bg"],s["time"],W,H);cache={}
        spk=speakers[i];cap=banner((cast[spk].get("name",spk)+": " if spk else "")+line,36 if fmt=="reel" else 30,W-120);big=banner(s["keyword"],62 if fmt=="reel" else 48,W-100,RED) if s["keyword"] else None
        ttl=banner(title,54,W-120,RED) if i==0 and title else None
        chars=s["chars"];n=len(chars)
        slots={1:[.5],2:[.3,.7],3:[.2,.5,.8],4:[.14,.38,.62,.86],5:[.11,.3,.5,.7,.89]}.get(n,[])
        order=sorted(range(n),key=lambda k:["left","center","right"].index(chars[k]["pos"]))
        X={k:W*slots[j] for j,k in enumerate(order)}
        csc=sc*{3:.82,4:.68,5:.58}.get(n,1)
        Y={k:0 for k in range(n)}
        if fmt=="reel" and n>3:   # two rows so faces don't overlap
            back_,front=order[::2],order[1::2];csc=sc*.72
            for row,dy in ((back_,-55),(front,45)):
                for j,k in enumerate(row): X[k]=W*(j+.5)/len(row);Y[k]=dy
        draw_order=sorted(range(n),key=lambda k:Y[k])
        rr=random.Random(i);walkers=[]
        indoor=s["bg"] in("poor_room","rich_room","office","hospital")
        for j in range(0 if indoor else s["crowd"]):
            who_=dict(gender=rr.choice("mf"),age=rr.choice(["adult","adult","old","teen"]),wealth="normal",color=rr.choice(list(COLORS)));way=rr.choice((-1,1))
            frames=[person(who_,"neutral","walk","",way,False,False,w_,0).resize((int(360*sc*.5),int(620*sc*.5))) for w_ in (-1,0,1,0)]
            walkers.append((frames,way,rr.random(),rr.uniform(45,85)))
        acts=[c["action"] for c in chars];pops=[]
        for j,p in enumerate(s["props"]):
            k=line.find(p["word"]) if p["word"] else -1
            pops.append((.3+(k/max(1,len(line))*len(v)/R if k>=0 else j*.45),p))
        for f in range(int(dur*FPS)):
            t=f/FPS;im=bg.copy();move=smooth(t/(dur*.45));sw=math.sin(t*8);placed=[]
            for at,p in pops:   # props sit behind the characters so faces stay clear
                if t>=at:
                    q=back((t-at)/.4);e=sticker(p["emoji"],int(150*p["size"]*sc))
                    if q>.05:
                        e=e.resize((max(1,int(e.width*q)),max(1,int(e.height*q)))).rotate(5*math.sin(t*3+at))
                        im.alpha_composite(e,(int(W*p["x"]-e.width/2),int(H*p["y"]-e.height/2+6*math.sin(t*2.5+at))))
            for frames,way,start,speed in walkers:
                e=frames[int(t*7+start*4)%4];xx=(start*(W+300)+way*speed*t)%(W+300)-150
                shadow(im,xx-38*sc,hz+8,xx+38*sc,hz+26)
                im.alpha_composite(e,(int(xx-e.width/2),int(hz+17-e.height*.935)))
            d=ImageDraw.Draw(im)
            for j in range(0 if indoor or s["time"]=="night" else 3):   # birds
                bx=(t*70+j*55+i*130)%(W+200)-100;by=H*.2+j*22+10*math.sin(t*2+j);fl=9*math.sin(t*11+j)
                d.line((bx-14,by-fl,bx,by,bx+14,by-fl),fill=INK,width=3)
            for k in draw_order:
                c=chars[k];who=cast[c["id"]];a=c["action"];x=X[k];side=1 if x<=W/2 else -1
                partner=next((X[m] for m in range(n) if m!=k),None)
                look=(1 if partner>x else -1) if partner is not None else (side if a in("walk","run","give","wave","think","sit","exit") else 0)
                if a=="argue": look=-look or -side
                if a in("hug","give") and n==2:
                    gap=(108 if a=="hug" else 300)*csc;x+=((W/2-side*gap/2)-x)*move
                if a in("walk","run"): x+=(t/dur-.5)*W*(.42 if a=="run" else .24)*side
                if a=="enter": edge=-200 if side>0 else W+200;x=edge+(x-edge)*move
                if a=="exit": x+=(-side)*smooth((t-dur*.35)/(dur*.65))*W
                moving=a in("walk","run","exit") or (a in("enter","hug","give") and move<.95)
                walk=round(2*math.sin(t*(12 if a=="run" else 7)))/2 if moving else 0
                swing=round(2*sw)/2 if a in("dance","wave","cry","work") else 0
                speaking=c["id"]==spk and .3<t<.3+len(v)/R;talk=speaking and (f//4)%2==0
                gesture=speaking and a=="idle" and math.sin(t*2.6)>.2
                pa="idle" if a=="hug" and (move<.95 or n!=2) else a
                key=(k,walk,swing,(f+k*23)%90<5,talk,pa,look,gesture)
                if key not in cache:
                    p=person(who,"angry" if a=="argue" else c["emotion"],"wave" if gesture else pa,c["hold"],look,key[3],talk,walk,swing)
                    cache[key]=p.resize((int(360*csc),int(620*csc)))
                p=cache[key];d=ImageDraw.Draw(im)
                hop=abs(math.sin(t*6))*30*csc if a=="dance" else 0
                px=int(x-p.width/2);py=int(g+Y[k]-p.height*.935-hop+(40*csc if a=="sit" else 0))
                if a!="sleep": shadow(im,x-95*csc,g+Y[k]-16*csc,x+95*csc,g+Y[k]+18*csc)
                if a=="sit": d.rounded_rectangle((x-110*csc,g+Y[k]-85*csc,x+110*csc,g+Y[k]-63*csc),6,fill=(150,100,60),outline=CREAM,width=3);[d.line((x+q*csc,g+Y[k]-65*csc,x+q*csc,g+Y[k]+5),fill=(110,70,45),width=11) for q in (-85,85)]
                if a=="sleep":
                    d.rounded_rectangle((x-230*csc,g-60*csc,x+230*csc,g+15*csc),20,fill=(110,75,55),outline=CREAM,width=4)
                    lie=p.rotate(90,expand=True);im.alpha_composite(lie,(int(x-lie.width/2),int(g-60*csc-lie.height*.68)))
                    d=ImageDraw.Draw(im)
                    for j in range(3): q=(t*.6+j/3)%1;d.text((x-190*csc+q*60,g-210*csc-q*130),"Z",font=font(int(28+q*30)),fill=CREAM)
                    continue
                if pa!="hug":
                    br=1+.012*math.sin(t*2.6+k*1.7);p=p.resize((p.width,int(p.height*br))).rotate(.8*math.sin(t*1.7+k*2),resample=Image.BILINEAR,center=(p.width/2,p.height*br*.93))
                    py=int(py-(br-1)*p.height*.92)
                im.alpha_composite(p,(px,py));placed.append((px,py,who,a,look,move))
            if len(placed)==2 and all(q[3]=="hug" for q in placed) and move>.95:
                arms=Image.new("RGBA",(W,H));ad=ImageDraw.Draw(arms);L_,R_=sorted(placed,key=lambda q:q[0])
                for a_,b_,sh,tx,hy in ((L_,R_,228,235,370),(R_,L_,132,125,300)):
                    col=COLORS.get(a_[2].get("color"),(150,90,110));p0=(a_[0]+sh*csc,a_[1]+285*csc);p1=(b_[0]+tx*csc,b_[1]+hy*csc)
                    ad.line((*p0,(p0[0]+p1[0])/2,(p0[1]+p1[1])/2+25*csc,*p1),fill=col,width=int(30*csc),joint="curve")
                    q=17*csc;ad.ellipse((p1[0]-q,p1[1]-q,p1[0]+q,p1[1]+q),fill=SKIN)
                im.alpha_composite(cut(arms))
            d=ImageDraw.Draw(im)
            if s["weather"]!="none": particles(d,s["weather"],t,W,H)
            for name in s["fx"]:
                if name not in("shake","flash","sepia","vignette","spotlight"): particles(d,name,t,W,H)
            # camera
            p_=smooth(t/dur);cam=s["camera"];z,cx,cy=1.04,W/2,H/2
            focus=next((X[m] for m in range(n) if chars[m]["id"]==spk),X[0]) if n else W/2
            if cam=="zoom_in": z=1+.18*p_;cy=H/2+(g-250*sc-H/2)*p_
            elif cam=="zoom_out": z=1.22-.2*p_
            elif cam in("pan_left","pan_right"): z=1.14;cx=W/2+(1 if cam=="pan_right" else -1)*(p_-.5)*W*.12
            elif cam=="closeup": q=smooth(t/.8);z=1+(.4 if n<2 else .2)*q;cx=W/2+((focus if n<2 else W/2)-W/2)*q;cy=H/2+(g-300*sc-H/2)*q
            if dur>4.5 and t>dur*.55 and cam!="closeup" and n:
                q=(t-dur*.55)/(dur*.45);z=(1.3 if n<3 else 1.15)+.06*q;cx=focus if n<3 else W/2;cy=g-300*sc
            if "shake" in s["fx"] and t<.8: cx+=random.uniform(-14,14);cy+=random.uniform(-10,10);z=max(z,1.08)
            cw,ch=W/z,H/z;x0=min(max(cx-cw/2,0),W-cw);y0=min(max(cy-ch/2,0),H-ch)
            fr=im.convert("RGB").resize((W,H),Image.BILINEAR,box=(x0,y0,x0+cw,y0+ch))
            fr=ImageEnhance.Color(fr).enhance(1.3)
            fr=Image.blend(fr,ImageChops.soft_light(fr,grain),.4)
            if "sepia" in s["fx"]: l=fr.convert("L");fr=Image.blend(fr,Image.merge("RGB",(l.point(lambda q:min(255,q*1.1)),l.point(lambda q:q*.92),l.point(lambda q:q*.7))),.65)
            if "spotlight" in s["fx"]: fr=Image.composite(black,fr,vig.point(lambda q:min(255,q*2)))
            elif "vignette" in s["fx"] or s["music"] in("sad","tense"): fr=Image.composite(black,fr,vig)
            if "flash" in s["fx"] and .5<t<.75: fr=Image.blend(fr,Image.new("RGB",(W,H),(240,244,255)),.6 if f%2 else .2)
            fr=fr.convert("RGBA")
            fr.alpha_composite(cap,((W-cap.width)//2,int(H-cap.height-(45 if fmt=="reel" else 8)+(1-back(t/.35))*200)))
            text=ttl if ttl and t<1.8 else big if .7<t<min(dur-.3,2.6) else None
            if text:
                q=max(.05,back((t-(0 if text is ttl else .7))/.3));tt=text.resize((int(text.width*q),int(text.height*q)))
                fr.alpha_composite(tt,((W-tt.width)//2,max(0,int(H*(.12 if fmt=="reel" else .1)-tt.height/2))))
            fr=fr.convert("RGB");o=fr
            if prev is not None and f<13:
                q=smooth((f+1)/13);kind=s["transition"]
                if kind=="slide": o=prev.copy();o.paste(fr,(int(W*(1-q)),0))
                elif kind=="circle":
                    m=Image.new("L",(W,H));rr=int(q*math.hypot(W,H)/2);ImageDraw.Draw(m).ellipse((W//2-rr,H//2-rr,W//2+rr,H//2+rr),fill=255);o=Image.composite(fr,prev,m)
                elif kind=="zoom":
                    k=1+q*.5;o=Image.blend(prev.resize((W,H),box=(W/2-W/2/k,H/2-H/2/k,W/2+W/2/k,H/2+H/2/k)),fr,q)
                elif kind=="flash": o=Image.blend(prev if q<.5 else fr,Image.new("RGB",(W,H),CREAM),1-abs(q-.5)*2)
                else: o=Image.blend(prev,fr,q)
            enc.stdin.write(o.tobytes())
        prev=fr
        clips.append(dict(dur=int(dur*FPS)/FPS,voice=v,music=s["music"],sfx=s["sfx"],pops=[a for a,_ in pops if a<dur],rain=s["weather"]=="rain"))
    enc.stdin.close()
    if enc.wait(): sys.exit("ffmpeg video error")
    mix_audio(clips,raw)
    subprocess.run(["ffmpeg","-y","-v","error","-i",silent,"-f","f32le","-ar",str(R),"-ac","1","-i",raw,"-af","loudnorm=I=-15:TP=-1.5","-ar",str(R),"-c:v","copy","-c:a","aac","-shortest",out],check=True)

if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("script");a.add_argument("--format",choices=["reel","long","both"],default="both")
    a.add_argument("--voice",default="auto");a.add_argument("--storyboard");a=a.parse_args()
    pairs=script_lines(open(a.script,encoding="utf-8-sig").read())
    if not pairs: sys.exit("script khali hai")
    lines=[l for _,l in pairs]
    plan=json.load(open(a.storyboard,encoding="utf-8")) if a.storyboard else ask_gemini([f"{w}: {l}" if w else l for w,l in pairs])
    os.makedirs("output",exist_ok=True)
    json.dump(plan,open("output/storyboard.json","w",encoding="utf-8"),ensure_ascii=False,indent=1)
    cast,scenes,title=clean(plan,len(lines))
    speakers=[]
    for (name,_),sc_ in zip(pairs,scenes):
        if name:
            cid=next((i for i,c in cast.items() if name in(c.get("name"),i)),None)
            if cid is None:
                cid=name;cast[cid]=dict(id=cid,name=name,gender="f" if name.endswith(("ी","ा ")) or "माँ" in name else "m",age="adult",color="green")
        else: cid=sc_["speaker"] if sc_["speaker"] in cast else None
        if cid and cid not in [c["id"] for c in sc_["chars"]]:
            sc_["chars"]=sc_["chars"][:4]+[dict(id=cid,action="idle",emotion="neutral",pos="center",hold="")]
        speakers.append(cid)
    voices=[say(l,*voice_for(cast.get(c),c is None)) for l,c in zip(lines,speakers)]
    for fm in (["reel","long"] if a.format=="both" else [a.format]):
        render(lines,cast,scenes,title,voices,speakers,fm,os.path.join("output",f"{fm}.mp4"));print("done:",fm)
