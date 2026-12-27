"""בונה את דוגמאות האימון: המאגר של דניאל ושיחות שלמות."""
import sys,re,json,random,glob; sys.path.insert(0,'/home/user/Ag')
from pathlib import Path
from sochen.brain.meaning import read
from sochen.hebrew.gender import detect,adapt
from sochen.hebrew.numbers import FEM,MASC
random.seed(3); D=Path('/home/user/Ag/businesses/daniel'); SYS=open('/opt/train/system.txt').read().strip()
TAG={MASC:'[גבר] ',FEM:'[אישה] '}; out=[]
blocks=[*read(D/'replies.txt'),*read(D/'core.txt')]
lines=[s for b in blocks for s in b.say if '?' in s and '{' not in s]
def add(msgs,kind): out.append({'kind':kind,'m':[{'role':'system','content':SYS},*msgs]})
nb=0
for b in blocks:
    says=[s for s in b.say if '{' not in s and 3<=len(s.split())<=38]
    if not says or b.do in('demo',): continue
    prev=None
    if b.after:
        c=[l for l in lines if b.after.search(l[-160:])]
        if not c: continue
    asks=[a for a in b.asks if '{' not in a]; random.shuffle(asks)
    for k,s in enumerate(says[:3]):
        for a in asks[k*2:k*2+2] or asks[:1]:
            g=detect(a) or (FEM if random.random()<.35 else MASC)
            q=a if a[-1] in '.?!' else a+('?' if re.match(r'(?:ו?מה|איך|כמה|למה|מי|מתי|איפה|איזה|האם|אתה|את) ',a) else '')
            m=[{'role':'user','content':TAG[g]+q},{'role':'assistant','content':adapt(s,g)}]
            if b.after: m=[{'role':'assistant','content':adapt(random.choice(c),g)}]+m
            add(m,'bank'); nb+=1
nd=nr=0
for f in sorted(glob.glob('/tmp/claude-0/s/975389961746/scratchpad/talks/*[0-9].txt')):
    easy='easy' in f
    if not easy and 'simple' not in f: continue
    for q,t in enumerate(open(f).read().split('\n\n')):
        held=(q in(20,40)) if easy else (q==9 and f[-5] in '36')
        L=[l.strip() for l in t.strip().split('\n') if l.strip()]
        if len(L)<4 or L[0][0]!='#': print('?',f,L[:1]); continue
        g=FEM if 'אישה' in L[0].split(',')[0] else MASC; ms=[]
        for l in L[1:]:
            r={'ד':'assistant','א':'user'}.get(l[0])
            if not r or l[1]!=':': print('??',f,l[:50]); continue
            c=l[2:].strip()
            if ms and ms[-1]['role']==r: ms[-1]['content']+=' '+c; continue
            ms.append({'role':r,'content':(TAG[g] if r=='user' else '')+c})
        nd+=1; i=0
        for rep in range(1):                                   # שתי חלוקות שונות של אותה שיחה
            i=(0,2,0,1,4)[rep]
            while i<len(ms)-1:
                j=i+random.choice((5,5,7)); part=ms[i:j]
                while part and part[-1]['role']!='assistant': part=part[:-1]
                n=sum(x['role']=='assistant' for x in part)-(part[0]['role']=='assistant') if part else 0
                if n>0: add(part,'val' if held else 'talk'); nr+=n
                i=j-1 if ms[j-1:j] and ms[j-1]['role']=='assistant' else j
hold=[x for x in out if x['kind']=='val']; bank=[x for x in out if x['kind']=='bank']; talk=[x for x in out if x['kind']=='talk']
random.shuffle(bank); bank=bank[:int(sys.argv[1])]; out=bank+talk
print('bank',nb,'talks',nd,'replies',nr,len(out)); random.shuffle(out); out=hold+out; print('held',len(hold))
with open('/opt/train/data/train.jsonl','w') as f: [f.write(json.dumps(x,ensure_ascii=False)+'\n') for x in out]
