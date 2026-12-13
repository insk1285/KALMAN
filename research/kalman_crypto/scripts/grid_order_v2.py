"""Order-level target-cross prediction and causal replay, no live orders."""
import csv,math,json,heapq,statistics as st,itertools,sys
from datetime import datetime,timedelta
from bisect import bisect_right,bisect_left
from concurrent.futures import ProcessPoolExecutor
from collections import defaultdict
import numpy as np
import grid_cross_study as g
import grid_pool as pool
R=g.R;B=g.B;END=g.END;DAY=timedelta(days=1);SIZE=6000.;COINS=g.COINS
GAPS=[.01,.015,.02]
FEATS=['r3','r24','r72','r168','rv24','rv72','er72','dd72','dev72','entry_dist','target_gap','cost_fraction']
H=[24,72,168]
DEV=[(x[0],x[1],x[2],x[3],x[4],60,x[0]) for x in g.SOURCES if x[4]=='dev']
TEST=[('cross_holdout_60m',datetime(2025,7,1),datetime(2025,9,1),True,'julaug',60,'cross_holdout_60m'),('60m_465d',END-450*DAY,END,False,'full450',60,'60m_465d'),('60m_465d',END-180*DAY,END,False,'full180',60,'60m_465d'),('cross_21d_1m',END-21*DAY,END,False,'recent21m',1,'60m_465d')]
def prep(c,p):
    fn,start,end,old,label,unit,hfn=p
    a=g.read(R/f'{c}_{fn}.csv');h=a if fn==hfn else g.read(R/f'{c}_{hfn}.csv')
    logs=np.log(np.array([x[4] for x in h]));d=np.diff(logs,prepend=logs[0]);times=[x[0]+timedelta(hours=1) for x in h];ff=[]
    for i in range(len(h)):
        if i<168:ff.append(None);continue
        w=logs[i-71:i+1];ret=logs[i]-logs[i-72];den=np.abs(d[i-71:i+1]).sum()
        ff.append((float(logs[i]),tuple(float(x) for x in [logs[i]-logs[i-3],logs[i]-logs[i-24],ret,logs[i]-logs[i-168],np.sqrt(np.sum(d[i-23:i+1]**2)),np.sqrt(np.sum(d[i-71:i+1]**2)/3),abs(ret)/max(den,1e-12),logs[i]-max(w),logs[i]-np.mean(w)])))
    out=[]
    for t,o,hi,l,cl,v in a:
        if not start<=t<end:continue
        j=bisect_right(times,t)-1
        f=ff[j] if j>=0 and t-times[j]<=timedelta(hours=3) else None
        out.append((t,o,hi,l,cl,v,f))
    return out
def vector(f,p,s,cost):
    logp,a=f;return a+(logp-math.log(p),math.log(s/p),cost/B)
def probabilities(model,x):
    # Vectorized coefficient already transformed back to original units.
    z=np.asarray(x)@np.asarray(model['weights']).T+np.asarray(model['bias'])
    return 1/(1+np.exp(-np.clip(z,-30,30)))
class Book(g.CrossBook):
    def __init__(self,p,t,gap,mode,model,gate,fee,strict,cap=24):
        self.model=model;self.gate=gate;self.obs=[];self.lock_reset=False;self.capture=False;self.f=None;self.t=t;self.gap_base=gap;self.blocked=0;self.eligible=0;self.aged_switches=0;self.cap=cap;self.record=False
        super().__init__(p,t,gap,'reset',mode,pool.old_at(t),fee,strict)
    def reset(self,t,prev):
        if self.lock_reset:return
        was=self.old;self.old=pool.old_at(t)
        if self.gate=='adaptive_age':
            aged=sum(z[1] for z in self.held.values() if t-z[5]>=7*DAY)
            target=.02 if aged>=6*SIZE else self.gap_base
            if target!=self.gap and (t-self.reset_t).total_seconds()>=86400:
                self.gap=target;self.cfg=(target,)+self.cfg[1:];self.original=(target,)+self.original[1:];ids=list(self.idle);self.idle={};self.buy=[];self.ladder(ids,prev);self.anchor=prev;self.reset_t=t;self.aged_switches+=1
        if was!=self.old:
            ids=list(self.idle);self.idle={};self.buy=[];self.ladder(ids,prev);self.anchor=prev;self.reset_t=t
        else:super().reset(t,prev)
    def take(self,i,p,s,b,t,seed=False):
        if self.record and self.f is not None and not seed:self.obs.append((t,p,s,vector(self.f,p,s,self.bar_start_cost)))
        return super().take(i,p,s,b,t,seed)
    def check(self,X):
        if self.gate=='trend':return np.asarray(X)[:,3]>=-.05
        probs=probabilities(self.model,X)
        # Enforce nested event probabilities before deriving the restricted wait score.
        probs=np.maximum.accumulate(probs,axis=1)
        score=(24+48*(1-probs[:,0])+96*(1-probs[:,1])) # coarse expected truncated delay score, not exact time
        q=self.model['cuts']
        if self.gate=='p72_q25':return probs[:,1]>=q['p72_q25']
        if self.gate=='p7_q25':return probs[:,2]>=q['p7_q25']
        if self.gate=='p7_q50':return probs[:,2]>=q['p7_q50']
        if self.gate=='wait_q75':return score<=q['wait_q75']
        raise ValueError(self.gate)
    def process(self,t,o,h,l,c,prev,v,f,strict,participation):
        self.f=f;self.t=t;self.bar_start_cost=self.cost;self.reset(t,prev)
        removed={}
        if self.gate not in ('none','adaptive_age') and self.idle:
            keys=list(self.idle)
            if f is None:ok=np.zeros(len(keys),dtype=bool)
            else:ok=self.check([vector(f,*self.idle[i][:2],self.cost) for i in keys])
            self.eligible+=len(keys)
            for i,yes in zip(keys,ok):
                if not yes:removed[i]=self.idle.pop(i)
            self.blocked+=len(removed)
            self.buy=[(-z[0],i,z[2]) for i,z in self.idle.items()];heapq.heapify(self.buy)
        self.lock_reset=True
        try:self.bar(t,o,h,l,c,prev,int(v*l*participation/SIZE),(True,))
        finally:self.lock_reset=False
        for i,z in removed.items():
            assert i not in self.idle and i not in self.held
            self.idle[i]=z;heapq.heappush(self.buy,(-z[0],i,z[2]))
def label(obs,rows,strict):
    ts=[z[0] for z in rows];out=[]
    # Time of fill inside a bar is unknown; start measuring only at the next bar.
    for t,p,s,f in obs:
        if t+168*DAY/24>ts[-1]:continue
        i=bisect_right(ts,t);j=bisect_right(ts,t+7*DAY);delay=168.;hit=False
        for z in rows[i:j]:
            if z[2]>=s*(1+strict) and z[2]>=s+pool.tick(s,pool.old_at(z[0]))-1e-8:
                delay=(z[0]-t).total_seconds()/3600;hit=True;break
        out.append(dict(t=t.isoformat(),entry=p,target=s,delay=delay,hit=int(hit),**{f'y{k}':int(hit and delay<=k) for k in H},**dict(zip(FEATS,f))))
    return out
def run(rows,gap,mode,model,gate,record=False,fee=.0005,strict=.0002,participation=.001):
    b=Book(rows[0][1],rows[0][0],gap,mode,model,gate,fee,strict);b.record=record
    peak=B;mdd=0.;invsum=0.;prev=rows[0][1];maxcost=0.
    for j,(t,o,h,l,c,v,f) in enumerate(rows):
        if j:b.process(t,o,h,l,c,prev,v,f,strict,participation)
        nav=b.cash+b.qty*c;peak=max(peak,nav);mdd=min(mdd,nav/peak-1);invsum+=b.qty*c/nav;maxcost=max(maxcost,b.cost);prev=c
    unreal=b.qty*c-b.cost;err=abs(nav-B-b.real-unreal);assert err<1e-5
    liq=b.cash+b.qty*c*.9995*(1-fee)
    r=dict(gap=gap,mode=mode,gate=gate,fee=fee,strict=strict,participation=participation,nav=nav,ret=100*(nav/B-1),liq_ret=100*(liq/B-1),mdd=100*mdd,realized=b.real,unrealized=unreal,grid=b.grid,fees=b.fees,cycles=b.cycles,buys=b.buys,turnover=b.buys*SIZE/B,inventory=100*invsum/len(rows),peak_cost=maxcost,ending_cost=b.cost,aged_lots=sum((rows[-1][0]-z[5]).total_seconds()>=7*86400 for z in b.held.values()),paired=b.started,recovered=b.closed,blocked_pct=100*b.blocked/max(1,b.eligible),aged_switches=b.aged_switches,pnl_error=err)
    return r,label(b.obs,rows,strict) if record else []
def fit(rows):
    X=np.array([[z[k] for k in FEATS] for z in rows]);mu=X.mean(axis=0);sd=np.maximum(X.std(axis=0),1e-8);Z=(X-mu)/sd;Z=np.column_stack([np.ones(len(Z)),Z])
    weights=[];bias=[]
    for horizon in H:
        y=np.array([z[f'y{horizon}'] for z in rows]);w=np.zeros(Z.shape[1]);reg=np.diag([0.]+[len(Z)*.02]*(Z.shape[1]-1))
        for _ in range(25):
            p=1/(1+np.exp(-np.clip(Z@w,-30,30)));v=p*(1-p)
            step=np.linalg.solve((Z.T*v)@Z+reg+np.eye(len(w))*1e-8,Z.T@(y-p)-reg@w);w+=step
            if np.linalg.norm(step)<1e-7:break
        weights.append((w[1:]/sd).tolist());bias.append(float(w[0]-mu@(w[1:]/sd)))
    model=dict(features=FEATS,horizons=H,weights=weights,bias=bias,base=[float(np.mean([z[f'y{h}'] for z in rows])) for h in H],n=len(rows),train_end=max(z['t'] for z in rows))
    P=np.maximum.accumulate(probabilities(model,X),axis=1);W=24+48*(1-P[:,0])+96*(1-P[:,1])
    model['cuts']=dict(p72_q25=float(np.quantile(P[:,1],.25)),p7_q25=float(np.quantile(P[:,2],.25)),p7_q50=float(np.quantile(P[:,2],.5)),wait_q75=float(np.quantile(W,.75)))
    return model
def training(c):
    out=[]
    for p in DEV:
        rows=prep(c,p)
        for gap in GAPS:
            _,obs=run(rows,gap,'plain',None,'none',True)
            out.extend(dict(coin=c,period=p[0],gap=gap,**z) for z in obs)
    print('TRAIN',c,len(out),flush=True);return out
def testworker(c):
    m=json.loads((R/'grid_order_v2_frozen.json').read_text())
    result=[];observations=[]
    for p in TEST:
        rows=prep(c,p);labelname=p[4]
        for gap in GAPS:
            for gate in ['none','trend','p72_q25','p7_q25','p7_q50','wait_q75']:
                r,obs=run(rows,gap,'plain',m,gate,gate=='none')
                result.append(dict(coin=c,period=labelname,**r))
                for z in obs:
                    P=probabilities(m,[z[k] for k in FEATS])
                    observations.append(dict(coin=c,period=labelname,gap=gap,**z,**{f'p{h}':float(v) for h,v in zip(H,P)}))
            # Pairing and age-sensitive gap are separate candidate interventions.
            for gate in ['none','p7_q25','adaptive_age']:
                if gate=='adaptive_age' and gap==.02:continue
                r,_=run(rows,gap,'pair',m,gate)
                result.append(dict(coin=c,period=labelname,**r))
        print('EVAL',c,labelname,len(result),flush=True)
        g.write(f'grid_order_v2_{c}_partial.csv',result)
    return result,observations
def auc(y,p):
    a=sorted(zip(p,y));n=sum(y);m=len(y)-n
    if not n or not m:return None
    rank=0.;i=0
    while i<len(a):
        j=i+1
        while j<len(a) and a[j][0]==a[i][0]:j+=1
        rank+=sum(z[1] for z in a[i:j])*(i+j+1)/2;i=j
    return (rank-n*(n+1)/2)/(n*m)
def report(r,o,m):
    for p in [x[4] for x in TEST]:
        obs=[x for x in o if x['period']==p]
        print('OBS',p,len(obs),flush=True)
        for h,base in zip(H,m['base']):
            y=[x[f'y{h}'] for x in obs];s=[x[f'p{h}'] for x in obs]
            a=auc(y,s)
            print('PRED',p,h,round(st.mean(y),5),'auc',round(a,5) if a is not None else None,'brier',round(st.mean((q-z)**2 for q,z in zip(s,y)),5),'constant',round(st.mean((base-z)**2 for z in y),5),flush=True)
        for gap in GAPS:
            for mode,gate in [('plain',x) for x in ['none','trend','p72_q25','p7_q25','p7_q50','wait_q75']]+[('pair',x) for x in ['none','p7_q25','adaptive_age']]:
                z=[x for x in r if x['period']==p and x['gap']==gap and x['mode']==mode and x['gate']==gate]
                if not z:continue
                avg=lambda k:round(st.mean(x[k] for x in z),5)
                print('RUN',p,gap,mode,gate,'ret',avg('liq_ret'),'mdd',avg('mdd'),'cycles',avg('cycles'),'aged',avg('aged_lots'),'cost',round(avg('ending_cost')),'blocked',avg('blocked_pct'),'positive',sum(x['liq_ret']>0 for x in z),'switches',avg('aged_switches'),flush=True)
if __name__=='__main__':
    t=datetime(2026,1,1)
    b=Book(100000,t,.01,'plain',None,'none',.0005,.0002)
    b.process(t+timedelta(hours=1),100000,110000,97000,100000,100000,100000,None,.0002,.001)
    assert b.buys>0 and b.sells==0
    print('TESTS_PASS',flush=True)
    with ProcessPoolExecutor(max_workers=5) as ex:train=[x for a in ex.map(training,COINS) for x in a]
    m=fit(train);g.write('grid_order_v2_training_events.csv',train)
    (R/'grid_order_v2_frozen.json').write_text(json.dumps(m,indent=2))
    print('FROZEN',len(train),m['train_end'],m['base'],m['cuts'],flush=True)
    with ProcessPoolExecutor(max_workers=5) as ex:blocks=list(ex.map(testworker,COINS))
    r=[x for a,b in blocks for x in a];o=[x for a,b in blocks for x in b]
    g.write('grid_order_v2_results.csv',r);g.write('grid_order_v2_eval_events.csv',o)
    print('COMPLETE',len(r),'OBS',len(o),'PNL_ERROR',max(x['pnl_error'] for x in r),flush=True)
    report(r,o,m)


