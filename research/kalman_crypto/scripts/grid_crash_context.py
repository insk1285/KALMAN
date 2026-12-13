"""Causal hourly market context and historical shock diagnostics."""
import csv,json,math,statistics as st
from datetime import timedelta
from collections import defaultdict
from bisect import bisect_left
import numpy as np
import grid_order_v4 as v
import grid_cross_study as g
R=v.R;END=v.END;H=timedelta(hours=1);DAY=timedelta(days=1);CORE=v.ALL
def features(a):
    by={z[0]:z for z in a};out={}
    # Key is candle completion time. Require exact prior 3h/24h observations.
    for j,z in enumerate(a):
        t,op,hi,lo,p,vol=z
        if j<171 or t-3*H not in by or t-24*H not in by:continue
        past=a[j-170:j-2]
        if len(past)!=168 or t-past[0][0]>180*H:continue
        recent=a[j-2:j+1];window=a[j-23:j+1]
        if t-recent[0][0]!=2*H or t-window[0][0]>25*H:continue
        vr=(sum(q[4]*q[5] for q in recent)/3)/max(1.,sum(q[4]*q[5] for q in past)/168)
        out[t+H]=(math.log(p/by[t-3*H][4]),math.log(p/by[t-24*H][4]),vr,math.log(p/min(q[3] for q in window)))
    return out
def raw(c):
    f=v.fn(c) if c in CORE else 'crash_expand_60m'
    return g.read(R/f'{c}_{f}.csv')
def build(coins):
    hs={c:features(raw(c)) for c in set(coins)|set(CORE)}
    times=sorted({t for c in CORE for t in hs[c]});market={}
    for t in times:
        x=[hs[c][t] for c in CORE if t in hs[c]]
        if len(x)<14:continue
        b24=sum(z[1]<=-.05 for z in x)/len(x);b3=sum(z[0]<=-.02 for z in x)/len(x)
        market[t]=(b24,b3,st.median(z[1] for z in x),st.median(z[0] for z in x),len(x))
    return hs,market
def at(t,c,ctx):
    hs,m=ctx;h=t.replace(minute=0,second=0,microsecond=0);x=hs[c].get(h);y=m.get(h)
    if x is None or y is None:return None
    r3,r24,vr,bounce=x;b24,b3,m24,m3,n=y
    return dict(r3_ctx=r3,r24_ctx=r24,vr=vr,bounce=bounce,b24=b24,b3=b3,rel24=r24-m24,med24=m24,systemic=int(b24>=.6 or b3>=.6),market_n=n)
def tests():
    from datetime import datetime
    t=datetime(2025,1,1);a=[(t+j*H,100.,101.,99.,100.+j/100,100.) for j in range(190)]
    q=features(a);k=t+180*H
    a[180]=(a[180][0],100.,300.,10.,200.,10000.);q2=features(a)
    assert q[k]==q2[k] and q[k+H]!=q2[k+H]
    print('CAUSAL_CONTEXT_PASS',flush=True)
def report():
    tests();ctx=build(CORE);hs,market=ctx
    for p,start,end in [('full450',END-450*DAY,END),('early270',END-450*DAY,END-180*DAY),('full180',END-180*DAY,END)]:
        ts=[t for t in market if start<=t<end];n=sum(market[t][0]>=.6 or market[t][1]>=.6 for t in ts)
        arr=np.array([[hs[c].get(t,(float('nan'),)*4)[0] for c in CORE] for t in ts])
        cor=[]
        for mode,ix in [('all',np.ones(len(ts),bool)),('systemic',np.array([market[t][0]>=.6 or market[t][1]>=.6 for t in ts])),('other',np.array([not(market[t][0]>=.6 or market[t][1]>=.6) for t in ts]))]:
            a=arr[ix];a=a[~np.isnan(a).any(axis=1)]
            cc=np.corrcoef(a.T);v0=cc[np.triu_indices(len(CORE),1)];cor.append((mode,len(a),round(float(np.mean(v0)),5)))
        print('MARKET',p,len(ts),'systemic_hours',n,'fraction',round(n/len(ts),5),'cor3h',cor,flush=True)
    out=[]
    for p in ['full450','early270','full180']:
        for rule in ['fixed6','prob12']:
            f=R/f'grid_adaptive_v2_events_{p}_6_base_{rule}.csv'
            with f.open() as fp:rows=list(csv.DictReader(fp))
            for z in rows:
                from datetime import datetime
                x=at(datetime.fromisoformat(z['entry']),z['coin'],ctx)
                if x:out.append(dict(z,**x))
    g.write('grid_crash_event_context.csv',out)
    for p in ['full450','early270','full180']:
        a=[z for z in out if z['period']==p and z['rule']=='fixed6']
        print('EVENTS',p,len(a),flush=True)
        for mode in ['breadth','volume','drop','bounce','relative','joint']:
            d=defaultdict(list)
            for z in a:
                x=float(z['r24_ctx']);r=float(z['vr']);b=float(z['bounce'])
                if mode=='breadth':key='systemic' if z['systemic'] else 'other'
                elif mode=='volume':key='high2x' if r>=2 else 'normal'
                elif mode=='drop':key='over10' if x<=-.10 else '5to10' if x<=-.05 else 'under5'
                elif mode=='bounce':key='bounce2pct' if b>=.02 else 'near_low'
                elif mode=='relative':key='idio_drop3pct' if z['rel24']<=-.03 else 'other'
                else:key=('systemic' if z['systemic'] else 'other')+'_'+('highvol' if r>=2 else 'normal')
                d[key].append(z)
            for k,z in sorted(d.items()):
                eligible=[q for q in z if float(q['hours'])>=168 or int(q['closed'])]
                hits=sum(int(q['closed']) and float(q['hours'])<=168 for q in eligible)
                print('GROUP',p,mode,k,len(z),'valid7',len(eligible),'hit7',round(hits/max(1,len(eligible)),5),'pnl',round(sum(float(q['pnl']) for q in z),2),'mean',round(st.mean(float(q['pnl']) for q in z),2),'median_hours',round(st.median(float(q['hours']) for q in z),2),flush=True)
    print('AUDIT_COMPLETE',len(out),flush=True)
if __name__=='__main__':report()

