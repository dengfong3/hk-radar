import json, glob, math, time, os
from statistics import mean
from pathlib import Path
BASE=Path(r'E:\12-1-good\hk-radar-pwa')
TDX=BASE/'research'/'data_tdx'
OUT=BASE/'research'/'focus'/'w1_full_a_daily.json'

def wilson(k,n,z=1.96):
    if not n: return [0.0,0.0]
    p=k/n; d=1+z*z/n
    c=(p+z*z/(2*n))/d
    h=z*math.sqrt((p*(1-p)+z*z/(4*n))/n)/d
    return [round((c-h)*100,1),round((c+h)*100,1)]

def calc(daily):
    out={}
    for i in range(31,len(daily)-1):
        c=daily[i]['close']; nxt=daily[i+1]['close']
        if not c or not nxt: continue
        ma=sum(daily[j]['close'] for j in range(i-30,i))/30.0
        pl=daily[i-1]['low']
        sig={}
        if c < ma*0.997: sig['MA30']=1
        if pl and c < pl*0.997: sig['PRIORLOW']=1
        if not sig: continue
        r1=(nxt/c-1)*100
        r5=None
        if i+5<len(daily):
            r5=(daily[i+5]['close']/c-1)*100
        for k in sig:
            a=out.setdefault(k,{'n':0,'hit':0,'false':0,'s1':0.0,'s5':0.0,'n5':0,'maxRise':0.0})
            a['n']+=1
            if r1<=-0.5: a['hit']+=1
            if r1>=1.0: a['false']+=1
            a['s1']+=r1
            if r5 is not None:
                a['s5']+=r5; a['n5']+=1
    return out

files=sorted(TDX.glob('*.json'))
files=[f for f in files if not f.name.startswith('IDX_') and '899' not in f.name[:8]]
print('files',len(files),flush=True)
t0=time.time(); allagg={}; base={'n':0,'s1':0.0,'s5':0.0,'n5':0,'hit':0,'false':0}; nst=0; err=0
for idx,f in enumerate(files,1):
    try:
        d=json.loads(f.read_text(encoding='utf-8'))
    except Exception as e:
        err+=1; continue
    daily=d.get('daily') or []
    if len(daily)<40: continue
    nst+=1
    # baseline (all days, same after-signal day-close horizon)
    for i in range(31,len(daily)-1):
        c=daily[i]['close']; nxt=daily[i+1]['close']
        if not c or not nxt: continue
        r1=(nxt/c-1)*100
        base['n']+=1; base['s1']+=r1
        if r1<=-0.5: base['hit']+=1
        if r1>=1.0: base['false']+=1
        if i+5<len(daily):
            base['s5']+=(daily[i+5]['close']/c-1)*100; base['n5']+=1
    r=calc(daily)
    for k,v in r.items():
        a=allagg.setdefault(k,{'n':0,'hit':0,'false':0,'s1':0.0,'s5':0.0,'n5':0})
        for kk in a: a[kk]+=v.get(kk,0)
    if idx%500==0:
        print('progress',idx,'elapsed',round(time.time()-t0,1),flush=True)
print('done stocks',nst,'errors',err,'elapsed',round(time.time()-t0,1),flush=True)
res={'data':'TDX 454d daily; close-to-next-close; cost 0.25%','stocks':nst,'files':len(files),'baseline':{},'rules':{}}
b=base
res['baseline']={'n':b['n'],'hitPct':round(b['hit']/b['n']*100,2),'falsePct':round(b['false']/b['n']*100,2),'avgR1':round(b['s1']/b['n'],3),'avgR5':round(b['s5']/b['n5'],3) if b['n5'] else None,'hitCI':wilson(b['hit'],b['n'])}
for k,v in allagg.items():
    res['rules'][k]={'n':v['n'],'hit':v['hit'],'hitPct':round(v['hit']/v['n']*100,2),'hitCI':wilson(v['hit'],v['n']),'falsePct':round(v['false']/v['n']*100,2),'avgR1':round(v['s1']/v['n'],3),'avgR5':round(v['s5']/v['n5'],3) if v['n5'] else None,'netR1':round(-v['s1']/v['n']-0.25,3)}
OUT.parent.mkdir(parents=True,exist_ok=True); OUT.write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(res,ensure_ascii=False,indent=2))
