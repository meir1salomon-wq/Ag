"""מלמד את המודל הקטן לדבר כמו דניאל. תוספת קטנה בלבד, על מעבד.  train.py <epochs> <out> [resume]"""
import torch,time,sys,json,random,math,re,os
from transformers import AutoModelForCausalLM,AutoTokenizer
from peft import LoraConfig,get_peft_model,PeftModel
torch.set_num_threads(4); torch.manual_seed(1); random.seed(1)
B='/opt/train/base'; EP=float(sys.argv[1]); OUT=sys.argv[2]; TOP=int(os.environ.get('TOP',0)); LR=float(os.environ.get('LR','2e-4')); TOK=int(os.environ.get('TOK','1400')); LIM=int(os.environ.get('LIM',0))
tok=AutoTokenizer.from_pretrained(B); rows=[json.loads(l) for l in open('/opt/train/data/train.jsonl')]
def enc(r):
    ids=[];lab=[]
    for x in [None,*r['m']]:
        if x is None: t='<bos>'; ids+=tok(t,add_special_tokens=False).input_ids; lab+=[0]*(len(ids)-len(lab)); continue
        role={'assistant':'model'}.get(x['role'],x['role'])
        h=tok(f'<|turn>{role}\n',add_special_tokens=False).input_ids; b=tok(x['content']+'<turn|>',add_special_tokens=False).input_ids; e=tok('\n',add_special_tokens=False).input_ids
        first=x is r['m'][1] and role=='model'
        ids+=h+b+e; lab+=[0]*len(h)+[int(role=='model' and not first)]*len(b)+[0]*len(e)
    return ids[:-1],lab[:-1]
S=[enc(r) for r in rows]; S=[s for s in S if sum(s[1])]; print('samples',len(S),'tokens',sum(len(s[0]) for s in S),'target',sum(sum(s[1]) for s in S),flush=True)
V=int(os.environ.get('V',sum(r['kind']=='val' for r in rows))); val,S=S[:V],S[V:]
def batches(S):
    S=S[:]; random.shuffle(S); out=[]
    for c in range(0,len(S),600):
        cur=[]
        for s in sorted(S[c:c+600],key=lambda s:len(s[0])):
            if cur and (len(cur)+1)*len(s[0])>TOK: out.append(cur); cur=[]
            cur.append(s)
        if cur: out.append(cur)
    random.shuffle(out); return out
from transformers import AutoConfig
cfg=AutoConfig.from_pretrained(B); cfg.audio_config=None; cfg.vision_config=None
m=AutoModelForCausalLM.from_pretrained(B,config=cfg,dtype=torch.bfloat16,attn_implementation='sdpa'); m.config.use_cache=False
tg=[n for n,x in m.named_modules() if isinstance(x,torch.nn.Linear) and (k:=re.search(r'language_model.*layers\.(\d+)\.',n)) and int(k[1])>=TOP and re.search(r'(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)$',n)]
m=PeftModel.from_pretrained(m,sys.argv[3],is_trainable=True) if len(sys.argv)>3 else get_peft_model(m,LoraConfig(r=16,lora_alpha=16,lora_dropout=0.05,target_modules=tg,task_type='CAUSAL_LM'))
P=[p for p in m.parameters() if p.requires_grad]
for p in P: p.data=p.data.float()
core=m.base_model.model; head=core.lm_head; cap=30.0
def loss(b):
    n=-(-max(len(s[0]) for s in b)//32)*32; I=torch.zeros(len(b),n,dtype=torch.long); A=torch.zeros_like(I); Y=torch.zeros_like(I)
    for i,(x,l) in enumerate(b): I[i,:len(x)]=torch.tensor(x); A[i,:len(x)]=1; Y[i,:len(x)]=torch.tensor(l)
    h=core.model(input_ids=I,attention_mask=A,use_cache=False).last_hidden_state
    w=Y[:,1:].bool(); g=head(h[:,:-1][w]).float(); g=cap*torch.tanh(g/cap)
    return torch.nn.functional.cross_entropy(g,I[:,1:][w]),int(w.sum()),I.numel()
def check():
    with torch.no_grad():
        t=[loss(b)[:2] for b in batches(val)]; return sum(float(a)*n for a,n in t)/sum(n for _,n in t)
plan=[b for e in range(math.ceil(EP)) for b in batches(S)]; plan=plan[:int(len(plan)*EP/math.ceil(EP))]
if LIM: plan=plan[:LIM]
best=9.0
SKIP=int(os.environ.get('SKIP',0))
opt=torch.optim.AdamW(P,lr=LR,weight_decay=0.01,betas=(0.9,0.99)); sch=torch.optim.lr_scheduler.LambdaLR(opt,lambda i:min(1,(i+1)/30)*max(0.05,0.5*(1+math.cos(math.pi*min(1,i/len(plan))))))
print('steps',len(plan),'val',round(check(),3),flush=True); t0=time.time(); run=0;seen=0
import ctypes; trim=ctypes.CDLL('libc.so.6').malloc_trim
for i,b in enumerate(plan):
    if i<SKIP: opt.step(); sch.step(); continue
    l,n,k=loss(b); l.backward(); torch.nn.utils.clip_grad_norm_(P,1.0); opt.step(); sch.step(); opt.zero_grad(); run=.95*run+.05*float(l) if run else float(l); seen+=k
    if i%10==9: trim(0)
    if i%20==19 or LIM: print(f'{i+1}/{len(plan)} loss {run:.3f} {seen/(time.time()-t0):.0f} tok/s left {(time.time()-t0)/(i+1-SKIP)*(len(plan)-i-1)/60:.0f}m',flush=True)
    if i%100==99:
        m.eval(); v=check(); m.train(); print('val',round(v,3),flush=True)
        if v<best: best=v; m.save_pretrained(OUT)
        m.save_pretrained(OUT+'_last')
        if i%300==299: m.save_pretrained(f'{OUT}_{i+1}')
m.eval(); v=check(); print('val',round(v,3)); m.save_pretrained(OUT+'_last')
if v<best: m.save_pretrained(OUT)
print('done')
