"""Frozen tail-loss model and gap sensitivity. Historical research only."""
import csv,json,math,statistics as st,sys
from datetime import datetime,timedelta
from bisect import bisect_right,bisect_left
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import grid_order_v4 as v
import grid_order_v3 as v3
import grid_order_v2 as o
import grid_cross_study as g
R=v.R;B=v.B;SIZE=v.SIZE;END=v.END;DAY=timedelta(days=1);ALL=v.ALL
# Rule tuple kept compatible with v4. Tail gate and priority are configured by rule ID.
RULES=[('p97_g08',.008,.97,-1e9),('p97_g10',.01,.97,-1e9),('p97_g15',.015,.97,-1e9),('p97_g20',.02,.97,-1e9),
       ('p95_tail03',.02,.95,-1e9),('p95_tail05',.02,.95,-1e9),('p97_tail03',.02,.97,-1e9)]
PRIORITY=('p97_priority',.02,.97,-1e9)
PROFILES=[('base',.0005,.0002,.001),('strict',.001,.0015,.0001)]
ORIGINAL=v.Book
def train():
    with (R/'grid_order_v2_training_events.csv').open() as f:a=list(csv.DictReader(f))
    grouped=defaultdict(list)
    for x in a:grouped[x['coin'],x['period']].append(x)
    rows=[]
    for (coin,period),items in grouped.items():
        data=g.read(R/f'{coin}_{period}.csv');ts=[z[0] for z in data]
        for x in items:
            t=datetime.fromisoformat(x['t']);p=float(x['entry']);s=float(x['target'])
            i=bisect_right(ts,t);j=bisect_left(ts,t+7*DAY)
            if j<=i or t+7*DAY-ts[j-1]-timedelta(hours=1)>timedelta(hours=3):continue
            assert ts[j-1]<datetime(2025,7,1)
            hit=any(z[2]>=s*1.0002 and z[2]>=s+o.pool.tick(s,o.pool.old_at(z[0]))-1e-8 for z in data[i:j])
            exitp=s if hit else data[j-1][4]*.9995
            pnl=SIZE/p*exitp*.9995-SIZE*1.0005
            rows.append(dict(x,pnl=pnl,tail=int(pnl<=-180.)))
    X=np.asarray([[float(z[k]) for k in o.FEATS] for z in rows]);y=np.asarray([z['tail'] for z in rows],float)
    mu=X.mean(axis=0);sd=np.maximum(X.std(axis=0),1e-8);Z=np.column_stack([np.ones(len(X)),(X-mu)/sd]);w=np.zeros(Z.shape[1]);reg=np.diag([0.]+[len(Z)*.02]*(Z.shape[1]-1))
    for _ in range(40):
        q=1/(1+np.exp(-np.clip(Z@w,-30,30)));h=q*(1-q)
        delta=np.linalg.solve((Z.T*h)@Z+reg+np.eye(len(w))*1e-8,Z.T@(y-q)-reg@w);w+=delta
        if np.linalg.norm(delta)<1e-8:break
    tail=dict(weights=(w[1:]/sd).tolist(),bias=float(w[0]-mu@(w[1:]/sd)),n=len(y),base=float(y.mean()),loss_threshold=-180.,fit_end=max(z['t'] for z in rows))
    bundle=json.loads((R/'grid_order_v4_frozen.json').read_text());bundle['tail']=tail
    bundle['protocol_v5']=dict(rules=RULES,priority=PRIORITY,profiles=PROFILES,training_end='2025-07-01',notes='Retrospective sensitivity; 0.8% is outside original training gap range; tail probabilities not calibrated.')
    (R/'grid_order_v5_frozen.json').write_text(json.dumps(bundle,indent=2))
    print('FROZEN_TAIL',len(y),'tail_events',int(y.sum()),'rate',round(float(y.mean()),6),'train_end',tail['fit_end'],flush=True)
    return bundle
class Book(ORIGINAL):
    def eligible_orders(self,t,prev,f):
        a=super().eligible_orders(t,prev,f)
        if not a or f is None:return a
        name=self.rule[0]
        if 'tail' in name:
            c=v.coeff(self.bundle['tail'],f,self.cost)
            cut=v3.logit(.03 if name.endswith('03') else .05)
            a=[z for z in a if v.raw(c,*self.idle[z[0]][:2])<=cut]
        if name=='p97_priority':
            c=v.coeff(self.pm,f,self.cost)
            # Prefer higher model score, then smaller distance, independent of future bar.
            a=[(i,-v.raw(c,*self.idle[i][:2]),-dist) for i,dist,ev in a]
        return a
def bundle():return json.loads((R/'grid_order_v5_frozen.json').read_text())
def worker(c):
    v.Book=Book
    b=bundle();a=v.prepare(c);out=[]
    for period,rows in [('full450',a),('full180',[z for z in a if z[0]>=END-180*DAY])]:
        for rule in RULES:
            for profile,fee,strict,part in PROFILES:
                if profile=='strict' and 'tail' in rule[0]:continue
                r=v.single(c,rows,rule,b,fee,strict,part)
                out.append(dict(period=period,profile=profile,**r))
        print('SINGLE',c,period,len(out),flush=True)
        g.write(f'grid_order_v5_{c}_partial.csv',out)
    return out
def port_worker(task):
    v.Book=Book
    period,n,rule,profile=task;b=bundle();data={c:v.prepare(c) for c in ALL}
    if period=='full180':data={c:[z for z in a if z[0]>=END-180*DAY] for c,a in data.items()}
    _,fee,strict,part=next(z for z in PROFILES if z[0]==profile)
    r=v.portfolio(data,period,n,ALL,rule,b,fee,strict,part);r['profile']=profile
    g.write(f'grid_order_v5_port_{period}_{n}_{rule[0]}_{profile}.csv',[r])
    print('PORT',period,n,rule[0],profile,round(r['liq_ret'],6),round(r['mdd'],6),r['cycles'],round(r['inventory'],6),round(r['ending_cost']),round(r['unfunded_pct'],3),flush=True)
    return r
def eval_tail():
    b=bundle();m=b['tail'];rows=[]
    for u in ['known','external']:
        with (R/f'grid_order_v3_{u}_eval.csv').open() as f:events=list(csv.DictReader(f))
        hist={}
        for c in sorted({z['coin'] for z in events}):
            a=g.read(R/f'{c}_{v.fn(c)}.csv');hist[c]=([q[0] for q in a],a)
        for x in events:
            ts,a=hist[x['coin']];t=datetime.fromisoformat(x['t']);p=float(x['entry']);s=float(x['target'])
            i=bisect_right(ts,t);j=bisect_left(ts,t+7*DAY)
            if j<=i or t+7*DAY-ts[j-1]-timedelta(hours=1)>timedelta(hours=3):continue
            hit=any(z[2]>=s*1.0002 and z[2]>=s+o.pool.tick(s,o.pool.old_at(z[0]))-1e-8 for z in a[i:j])
            exitp=s if hit else a[j-1][4]*.9995;pnl=SIZE/p*exitp*.9995-SIZE*1.0005
            z=m['bias']+sum(float(x[k])*w for k,w in zip(o.FEATS,m['weights']));pred=1/(1+math.exp(-max(-30.,min(30.,z))))
            rows.append(dict(universe=u,coin=x['coin'],period=x['period'],t=x['t'],gap=x['gap'],pred_tail=pred,tail=int(pnl<=-180),pnl=pnl,p7=float(x['p168'])))
    g.write('grid_order_v5_tail_eval.csv',rows)
    print('TAIL_EVAL',len(rows),flush=True)
    for u in ['known','external']:
        for p in ['full450','full180']:
            z=[x for x in rows if x['universe']==u and x['period']==p];y=[x['tail'] for x in z];q=[x['pred_tail'] for x in z];a=o.auc(y,q)
            print('TAIL',u,p,len(z),'observed',round(st.mean(y),5),'pred',round(st.mean(q),5),'auc',round(a,5) if a is not None else None,'brier',round(st.mean((i-j)**2 for i,j in zip(y,q)),5),'constant',round(st.mean((i-m['base'])**2 for i in y),5),flush=True)
    return rows
if __name__=='__main__':
    if '--freeze' in sys.argv:train();eval_tail()
    elif '--portfolio' in sys.argv:
        tasks=[]
        for p in ['full450','full180']:
            for n in [4,6]:
                tasks.append((p,n,RULES[3],'strict'))
        # Same n=4, 17 coins, compare smaller intervals and priority at 450d.
        tasks.extend(('full450',4,r,'base') for r in [RULES[0],RULES[1],RULES[2],PRIORITY])
        tasks.extend(('full450',4,r,'strict') for r in [RULES[1],RULES[2],PRIORITY])
        with ProcessPoolExecutor(max_workers=5) as e:r=list(e.map(port_worker,tasks))
        g.write('grid_order_v5_portfolio_results.csv',r)
        print('PORT_COMPLETE',len(r),'PNL',max(x['pnl_error'] for x in r),flush=True)
    else:
        with ProcessPoolExecutor(max_workers=6) as e:r=[x for a in e.map(worker,ALL) for x in a]
        g.write('grid_order_v5_single_results.csv',r);print('SINGLE_COMPLETE',len(r),'PNL',max(x['pnl_error'] for x in r),flush=True)
        for period in ['full450','full180']:
            for group,coins in [('prior9',v.KNOWN),('new8',v.NEW),('all17',ALL)]:
                for rule in RULES:
                    for profile,_,__,___ in PROFILES:
                        z=[x for x in r if x['coin'] in coins and x['period']==period and x['rule']==rule[0] and x['profile']==profile]
                        if z:print('RESULT',period,group,rule[0],profile,len(z),*[round(st.mean(x[k] for x in z),6) for k in ['liq_ret','mdd','cycles','inventory','ending_cost']],sum(x['liq_ret']>0 for x in z),flush=True)

