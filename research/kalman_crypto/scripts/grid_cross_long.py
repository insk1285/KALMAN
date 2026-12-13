"""Matched-sample comparison: 14d predictors vs 3d short volatility + 56d trend."""
import csv,math,statistics as st,json
from datetime import datetime,timedelta
from bisect import bisect_left
from collections import defaultdict
import numpy as np
import grid_cross_study as g
import grid_cross_report as cr
import grid_cross_predict as pr
R=g.R
LONG=['short_rv','short_cross','long_drift','long_er','long_dd','long_slope','long_rv','long_revisit']
FILES=['unseen_2024_60m','60m_2024Q4_2025Q1','unseen_2025Q2_60m','cross_holdout_60m','60m_465d']
def load_history(c):
    d={};overlap=0
    for name in FILES:
        for x in g.read(R/f'{c}_{name}.csv'):
            if x[0] in d:
                assert all(math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-7) for a,b in zip(x[1:],d[x[0]][1:])),(c,x[0])
                overlap+=1
            d[x[0]]=x
    a=[d[t] for t in sorted(d)]
    print('MERGE',c,len(a),'overlap_verified',overlap,flush=True)
    return a,[x[0] for x in a]
def get_features(a,ts,t):
    hi=bisect_left(ts,t)
    short=a[bisect_left(ts,t-timedelta(days=3)):hi]
    long=a[bisect_left(ts,t-timedelta(days=56)):hi]
    if len(short)<72*.98 or len(long)<1344*.98:return None
    f=g.feature(short,3);q=g.feature(long,56)
    y=np.array([math.log(x[4]) for x in long]);x=np.arange(len(y),dtype=float);dx=x-x.mean()
    slope=float(dx@(y-y.mean())/(dx@dx))*24
    return dict(short_rv=f['rv'],short_cross=math.log1p(f['cross1']),long_drift=q['drift'],long_er=q['er'],long_dd=math.exp(y[-1]-y.max())-1,long_slope=slope,long_rv=q['rv'],long_revisit=q['revisit1'])
def vec(z,extended):
    return pr.vector(pr.prior(z))+([z[k] for k in LONG] if extended else [])
def fit(rows,extended,target,alpha=.1):
    X=np.array([vec(x,extended) for x in rows]);y=np.array([target(x) for x in rows]);mu=X.mean(axis=0);sd=np.maximum(X.std(axis=0),1e-8);Z=(X-mu)/sd
    coef=np.linalg.solve(Z.T@Z+len(Z)*alpha*np.eye(Z.shape[1]),Z.T@(y-y.mean()))
    return dict(mu=mu.tolist(),sd=sd.tolist(),coef=coef.tolist(),intercept=float(y.mean()))
def pred(m,z,extended):
    return float(m['intercept']+sum((x-a)/b*c for x,a,b,c in zip(vec(z,extended),m['mu'],m['sd'],m['coef'])))
def main():
    hist={c:load_history(c) for c in g.COINS};rows=[]
    for x in pr.data():
        f=get_features(*hist[x['coin']],datetime.fromisoformat(x['start']))
        if f:rows.append(dict(x,**f))
    dev=[x for x in rows if x['split']=='dev']
    print('MATCHED_COUNTS',dict((p,sum(x['split']==p for x in rows)) for p in ['dev','retro','holdout']),flush=True)
    M={}
    for ext in [False,True]:
        M[str(ext)]={'cross':fit(dev,ext,lambda x:math.log1p(x['during_cross1'])),'down':fit(dev,ext,lambda x:float(x['during_drift']<-.03)),'net':fit(dev,ext,lambda x:x['liq_ret'])}
    (R/'grid_cross_long_frozen.json').write_text(json.dumps(dict(models=M,features_short=pr.FEATURES,features_extended=LONG,train_n=len(dev),train_end=max(x['end'] for x in dev),alpha=.1),indent=2))
    out=[]
    for x in rows:
        row=dict(coin=x['coin'],split=x['split'],start=x['start'],actual_cross=x['during_cross1'],actual_down=int(x['during_drift']<-.03),actual_net=x['liq_ret'],long_drift=x['long_drift'],short_rv=x['short_rv'])
        for ext in [False,True]:
            name='extended' if ext else 'base'
            m=M[str(ext)];row[name+'_cross']=max(0.,math.expm1(min(12.,pred(m['cross'],x,ext))));row[name+'_down']=min(1.,max(0.,pred(m['down'],x,ext)));row[name+'_net']=pred(m['net'],x,ext)
        out.append(row)
    g.write('grid_cross_long_results.csv',out)
    pdown=st.mean(x['during_drift']<-.03 for x in dev)
    for split in ['dev','retro','holdout']:
        v=[x for x in out if x['split']==split]
        print('EVAL',split,len(v),'const_brier',round(st.mean((pdown-x['actual_down'])**2 for x in v),5),flush=True)
        for name in ['base','extended']:
            print(name,'cross_mae',round(st.mean(abs(x[name+'_cross']-x['actual_cross']) for x in v),5),'cross_corr',cr.corr(v,name+'_cross','actual_cross'),'down_brier',round(st.mean((x[name+'_down']-x['actual_down'])**2 for x in v),5),'down_corr',cr.corr(v,name+'_down','actual_down'),'net_corr',cr.corr(v,name+'_net','actual_net'),flush=True)
        d=defaultdict(list)
        for x in v:d[x['start']].append(x)
        zz=[a for a in d.values() if len(a)==5]
        for n in ['base','extended']:
            vals=[sum(x['actual_net'] for x in sorted(a,key=lambda x:x[n+'_net'],reverse=True)[:4])/6 for a in zz]
            print('ALLOC',split,n,len(vals),round(st.mean(vals),5) if vals else None,flush=True)
    print('COMPLETE',len(out),flush=True)
if __name__=='__main__':main()

