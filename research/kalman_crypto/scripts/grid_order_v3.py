"""Order filter study v3. Historical simulation only; no credentials or orders."""
import csv,json,math,heapq,random,statistics as st
from pathlib import Path
from datetime import datetime,timedelta
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import grid_order_v2 as v
import grid_cross_study as g
R=v.R;B=v.B;SIZE=v.SIZE;END=v.END;DAY=timedelta(days=1)
EXT=['ADA','AVAX','LINK','XLM']
# Frozen protocol before external asset results. No fitting on test events.
RULES=[
('base1',.01,'none','plain',24,0),
('base15',.015,'none','plain',24,0),
('base2',.02,'none','plain',24,0),
('base2_12',.02,'none','plain',12,0),
('base2_8',.02,'none','plain',8,0),
('p85',.02,'p85','plain',24,0),
('p90',.02,'p90','plain',24,0),
('p907',.02,'p907','plain',24,0),
('p95',.02,'p95','plain',24,0),
('p907_random1',.02,'random','plain',24,1),
('p907_random2',.02,'random','plain',24,2),
('p907_random3',.02,'random','plain',24,3),
('regime',.02,'regime','plain',24,0),
('cal90',.02,'cal90','plain',24,0),
('pair_p907',.02,'p907','pair',24,0),
('joint',.02,'joint','plain',24,0),
]
def write(fn,rows):
    if rows:g.write(fn,rows)
def train_models():
    with (R/'grid_order_v2_training_events.csv').open() as f:rows=list(csv.DictReader(f))
    for z in rows:
        for k in v.FEATS+['y24','y72','y168','delay']:z[k]=float(z[k])
    m=json.loads((R/'grid_order_v2_frozen.json').read_text())
    early=[z for z in rows if z['t']<'2024-12-25']
    cal=[z for z in rows if z['t']>='2025-01-01']
    assert max(z['t'] for z in early)<'2024-12-25' and len(cal)>0
    m0=v.fit(early)
    X=np.array([[z[k] for k in v.FEATS] for z in cal]);W=np.array(m0['weights']);logit=X@W.T+np.array(m0['bias'])
    y=np.array([z['y168'] for z in cal]);x=logit[:,2];Z=np.column_stack([np.ones(len(x)),x]);w=np.array([0.,1.])
    for _ in range(30):
        p=1/(1+np.exp(-np.clip(Z@w,-30,30)));vv=p*(1-p)
        step=np.linalg.solve((Z.T*vv)@Z+np.eye(2)*1e-4,Z.T@(y-p));w+=step
        if np.linalg.norm(step)<1e-8:break
    assert w[1]>0
    cal_m=dict(m0)
    cal_m['weights']=[list(a) for a in m0['weights']]
    cal_m['bias']=list(m0['bias'])
    cal_m['weights'][2]=(np.array(cal_m['weights'][2])*w[1]).tolist()
    cal_m['bias'][2]=float(w[0]+w[1]*cal_m['bias'][2])
    cal_m['base']=list(m0['base']);cal_m['base'][2]=float(np.mean(y))
    bundle=dict(full=m,calibrated=cal_m,early_n=len(early),cal_n=len(cal),train_n=len(rows),platt=w.tolist(),protocol={'rules':RULES,'external_coins':EXT,'periods':['full450','full180'],'note':'External assets excluded from training. Later periods exploratory for prior coins; 180d nested in 450d. Random controls match candidate order count in own state, not realized risk.'})
    (R/'grid_order_v3_frozen.json').write_text(json.dumps(bundle,indent=2))
    print('FROZEN',len(rows),'EARLY',len(early),'CAL',len(cal),'PLATT',w.tolist(),flush=True)
    return bundle
def logit(p):return math.log(p/(1-p))
def logit7(m,f,p,s,cost):
    W=m['weights'][2];logp,a=f
    return m['bias'][2]+sum(x*y for x,y in zip(W[:9],a))+W[9]*(logp-math.log(p))+W[10]*math.log(s/p)+W[11]*cost/B
def threshold(gate,f,m):
    if gate=='regime':return logit(.95 if f[1][3]<-.04 else .90 if f[1][3]<.04 else .85)
    if gate in ('p907','random','joint'):return logit(m['cuts']['p7_q50'])
    return logit({'p85':.85,'p90':.90,'p95':.95,'cal90':.90}[gate])
class FastBook(v.Book):
    def __init__(self,p,t,rule,bundle,fee,strict):
        self.name, gap,gate,mode,cap,seed=rule
        self.rule=rule;self.bundle=bundle;self.rand=random.Random(seed);self.slot_cap=cap
        self.model_fast=bundle['calibrated'] if gate=='cal90' else bundle['full']
        self.last_joint=t;self.joint_changes=0
        # Parent takes care of accounting, pairing and tick policies.
        super().__init__(p,t,gap,mode,self.model_fast,gate,fee,strict)
    def ladder(self,ids,p):
        # CrossBook caps 24 slots; lower-cap controls use the same entry geometry.
        super().ladder(sorted(ids,reverse=True)[:self.slot_cap],p)
    def process(self,t,o,h,l,c,prev,vv,f,strict,participation):
        self.f=f;self.t=t;self.bar_start_cost=self.cost
        self.reset(t,prev)
        if self.gate=='joint' and f is not None and t-self.last_joint>=DAY and self.idle:
            cut=threshold('joint',f,self.model_fast);selected=.01
            # Widest gap that meets the learned probability threshold at the closest bid.
            for gap in [.02,.015,.01]:
                p=prev/(1+gap);s=p*(1+gap)
                if logit7(self.model_fast,f,p,s,self.cost)>=cut:selected=gap;break
            if selected!=self.gap:
                self.gap=selected;self.cfg=(selected,)+self.cfg[1:];self.original=(selected,)+self.original[1:]
                ids=list(self.idle);self.idle={};self.buy=[];self.ladder(ids,prev);self.anchor=prev;self.reset_t=t;self.joint_changes+=1
            self.last_joint=t
        removed={}
        if self.gate!='none' and self.idle:
            keys=list(self.idle)
            if f is None:allowed=set()
            else:
                m=self.model_fast;W=m['weights'][2];lp,a=f
                common=m['bias'][2]+sum(x*y for x,y in zip(W[:9],a))+W[11]*self.cost/B+W[9]*lp
                cut=threshold(self.gate,f,m)
                allowed={i for i in keys if common-W[9]*math.log(self.idle[i][0])+W[10]*math.log(self.idle[i][1]/self.idle[i][0])>=cut}
                if self.gate=='random':allowed=set(self.rand.sample(keys,len(allowed)))
            self.eligible+=len(keys)
            for i in keys:
                if i not in allowed:removed[i]=self.idle.pop(i)
            self.blocked+=len(removed)
            if removed:
                self.buy=[(-z[0],i,z[2]) for i,z in self.idle.items()];heapq.heapify(self.buy)
        self.lock_reset=True
        try:self.bar(t,o,h,l,c,prev,int(vv*l*participation/SIZE),(True,))
        finally:self.lock_reset=False
        for i,z in removed.items():
            assert i not in self.held and i not in self.idle
            self.idle[i]=z;heapq.heappush(self.buy,(-z[0],i,z[2]))
def simulate(rows,rule,bundle,record=False,fee=.0005,strict=.0002,participation=.001):
    b=FastBook(rows[0][1],rows[0][0],rule,bundle,fee,strict);b.record=record
    peak=B;mdd=0.;invsum=0.;maxcost=0.;prev=rows[0][1]
    for j,(t,o,h,l,c,vv,f) in enumerate(rows):
        if j:b.process(t,o,h,l,c,prev,vv,f,strict,participation)
        nav=b.cash+b.qty*c;peak=max(peak,nav);mdd=min(mdd,nav/peak-1);invsum+=b.qty*c/nav;maxcost=max(maxcost,b.cost);prev=c
    unreal=b.qty*c-b.cost;err=abs(nav-B-b.real-unreal);assert err<1e-5
    liq=b.cash+b.qty*c*.9995*(1-fee)
    r=dict(rule=rule[0],gap=rule[1],gate=rule[2],mode=rule[3],slots=rule[4],seed=rule[5],fee=fee,strict=strict,nav=nav,liq_ret=100*(liq/B-1),mdd=100*mdd,realized=b.real,unrealized=unreal,grid=b.grid,fees=b.fees,cycles=b.cycles,buys=b.buys,inventory=100*invsum/len(rows),peak_cost=maxcost,ending_cost=b.cost,aged_lots=sum((rows[-1][0]-z[5]).total_seconds()>=7*86400 for z in b.held.values()),paired=b.started,recovered=b.closed,blocked_pct=100*b.blocked/max(1,b.eligible),joint_changes=b.joint_changes,pnl_error=err)
    return r,v.label(b.obs,rows,strict) if record else []
def worker(c):
    bundle=json.loads((R/'grid_order_v3_frozen.json').read_text());external=c in EXT
    fn='order_external_60m' if external else '60m_465d'
    p=(fn,END-450*DAY,END,False,'full450',60,fn);a=v.prep(c,p)
    out=[];events=[]
    for period,rows in [('full450',a),('full180',[z for z in a if z[0]>=END-180*DAY])]:
        for rule in RULES:
            r,o=simulate(rows,rule,bundle,record=rule[0] in ('base1','base15','base2'))
            out.append(dict(coin=c,universe='external' if external else 'known',period=period,**r))
            for z in o:
                f=[z[k] for k in v.FEATS]
                p1=v.probabilities(bundle['full'],f);p2=v.probabilities(bundle['calibrated'],f)
                events.append(dict(coin=c,universe='external' if external else 'known',period=period,gap=rule[1],**z,**{f'p{h}':float(p) for h,p in zip(v.H,p1)},cal7=float(p2[2])))
        for rid in ['base2','p907','joint']:
            rule=next(z for z in RULES if z[0]==rid)
            r,_=simulate(rows,rule,bundle,fee=.001,strict=.0005)
            out.append(dict(coin=c,universe='external' if external else 'known',period=period,**r))
        print('DONE',c,period,len(out),flush=True)
        write(f'grid_order_v3_{c}_partial.csv',out);write(f'grid_order_v3_{c}_events.csv',events)
    return out,events
def report(r,o,b):
    for u in sorted({z['universe'] for z in r}):
        for period in ['full450','full180']:
            obs=[x for x in o if x['universe']==u and x['period']==period]
            if not obs:continue
            print('OBS',u,period,len(obs),'observed7',round(st.mean(x['y168'] for x in obs),5),'mean_capped_hours',round(st.mean(x['delay'] for x in obs),3),flush=True)
            for h,base in zip(v.H,b['full']['base']):
                y=[z[f'y{h}'] for z in obs];p=[z[f'p{h}'] for z in obs]
                a=v.auc(y,p)
                print('CAL',u,period,h,'auc',round(a,5) if a is not None else None,'brier',round(st.mean((i-j)**2 for i,j in zip(y,p)),5),'constant',round(st.mean((i-base)**2 for i in y),5),'predicted',round(st.mean(p),5),flush=True)
            y=[z['y168'] for z in obs];p=[z['cal7'] for z in obs]
            print('CALIBRATED',u,period,'auc',round(v.auc(y,p),5) if v.auc(y,p) is not None else None,'brier',round(st.mean((i-j)**2 for i,j in zip(y,p)),5),'pred',round(st.mean(p),5),flush=True)
            for lo,hi in [(0,.85),(.85,.90),(.90,.95),(.95,1.000001)]:
                a=[z for z in obs if lo<=z['p168']<hi]
                if a:print('BIN',u,period,lo,hi,len(a),round(st.mean(z['p168'] for z in a),5),round(st.mean(z['y168'] for z in a),5),round(st.mean(z['delay'] for z in a),2),flush=True)
            for fee in [.0005,.001]:
                for rule in RULES:
                    z=[x for x in r if x['universe']==u and x['period']==period and x['rule']==rule[0] and x['fee']==fee]
                    if not z:continue
                    a=lambda k:round(st.mean(x[k] for x in z),5)
                    print('RUN',u,period,fee,rule[0],len(z),a('liq_ret'),a('mdd'),a('cycles'),a('inventory'),a('ending_cost'),a('aged_lots'),a('blocked_pct'),sum(x['liq_ret']>0 for x in z),flush=True)
if __name__=='__main__':
    import sys
    bundle=train_models()
    external='--external' in sys.argv
    coins=EXT if external else v.COINS
    with ProcessPoolExecutor(max_workers=4) as ex:blocks=list(ex.map(worker,coins))
    r=[z for a,o in blocks for z in a];o=[z for a,e in blocks for z in e]
    suffix='external' if external else 'known'
    write(f'grid_order_v3_{suffix}_results.csv',r);write(f'grid_order_v3_{suffix}_eval.csv',o)
    print('COMPLETE',suffix,len(r),'EVENTS',len(o),'PNL_ERR',max(x['pnl_error'] for x in r),flush=True)
    report(r,o,bundle)

