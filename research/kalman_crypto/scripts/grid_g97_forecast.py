"""One causal observation per 60% shock episode; fit early, evaluate later.
This is retrospective temporal validation, not a new future holdout."""
import math,statistics as st
from datetime import timedelta
from collections import defaultdict
import numpy as np
import grid_g96_context as x
import grid_crash_context as ctx
import grid_crash_phase as ph
import grid_order_v4 as v
import grid_order_v2 as o
import grid_cross_study as g
R=v.R;H=timedelta(hours=1);D=timedelta(days=1)
def events():
    hs,m=ctx.build(ctx.CORE);p=ph.phase((hs,m))
    raw={c:{q[0]+H:q[4] for q in ctx.raw(c)} for c in ctx.CORE}
    seen=set();out=[]
    start=v.END-450*D;split=v.END-180*D
    for t,z in sorted(p.items()):
        active,ep,age,since=z[.6]
        if not active or age<6 or ep in seen or not start<=t or t+72*H>v.END:continue
        seen.add(ep)
        q=[hs[c][t] for c in ctx.CORE if t in hs[c]]
        if len(q)<14:continue
        r=[]
        for h in [24,72]:
            a=[raw[c][t+h*H]/raw[c][t]-1 for c in ctx.CORE if t in raw[c] and t+h*H in raw[c]]
            if len(a)<14:break
            r.append(st.median(a))
        if len(r)!=2:continue
        label='train' if t+72*H<split else 'test' if t>=split else 'purged'
        out.append(dict(episode=ep.isoformat(),t=t.isoformat(),split=label,age=age,breadth=z['breadth'],med3=m[t][3],med24=m[t][2],btc_rel=z['btc_rel'],volratio=st.median(q0[2] for q0 in q),bounce=st.median(q0[3] for q0 in q),r24=r[0],r72=r[1],positive24=int(r[0]>0),positive72=int(r[1]>0)))
    return out
def run():
    a=events();train=[z for z in a if z['split']=='train'];test=[z for z in a if z['split']=='test']
    print('SPLIT',len(train),len(test),sum(z['split']=='purged' for z in a),flush=True)
    fields=['breadth','med3','med24','btc_rel','volratio','bounce']
    X=np.array([[z[k] for k in fields] for z in train]);mu=X.mean(0);sd=np.maximum(X.std(0),1e-8);Z=(X-mu)/sd
    for h in [24,72]:
        y=np.array([z[f'r{h}'] for z in train])
        # Fixed ridge shrinkage; no tuning on later data.
        w=np.linalg.solve(Z.T@Z+len(y)*.5*np.eye(Z.shape[1]),Z.T@(y-y.mean()))
        for z in a:z[f'pred{h}']=float(y.mean()+((np.array([z[k] for k in fields])-mu)/sd)@w)
        for name,rows in [('train',train),('test',test)]:
            if not rows:continue
            actual=[z[f'r{h}'] for z in rows];pred=[z[f'pred{h}'] for z in rows]
            cor=float(np.corrcoef(actual,pred)[0,1]) if len(rows)>1 and np.std(pred)>0 and np.std(actual)>0 else None
            print('MODEL',h,name,len(rows),'actual_mean',round(st.mean(actual),6),'mae',round(st.mean(abs(i-j) for i,j in zip(actual,pred)),6),'constant_mae',round(st.mean(abs(i-y.mean()) for i in actual),6),'sign_acc',round(st.mean((i>0)==(j>0) for i,j in zip(actual,pred)),6),'constant_sign',round(st.mean(int((i>0)==(y.mean()>0)) for i in actual),6),'corr',round(cor,6) if cor is not None else None,flush=True)
    g.write('grid_g97_episode_forecast.csv',a)
    print('COMPLETE_FORECAST',len(a),flush=True)
if __name__=='__main__':run()


