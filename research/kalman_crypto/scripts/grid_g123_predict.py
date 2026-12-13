"""Frozen post-3% continuation classifier. Train on development events only.
Predict later touch of +6% before original 72h deadline, not actual execution."""
import csv,json,math,statistics as st
from datetime import datetime,timedelta
from bisect import bisect_left,bisect_right
from collections import defaultdict
import numpy as np
import grid_g119 as v
import grid_order_v4 as f
import grid_order_v2 as o
import grid_cross_study as g
R=v.R;H=timedelta(hours=1)
def vec(z):return [math.log1p(float(z['hours_to_activation'])),float(z['activation_close'])]
def auc(y,p):
    pos=[z for a,z in zip(y,p) if a];neg=[z for a,z in zip(y,p) if not a]
    if not pos or not neg:return None
    return sum(1. if a>b else .5 if a==b else 0. for a in pos for b in neg)/(len(pos)*len(neg))
def train():
    groups=defaultdict(list)
    for x in csv.DictReader((R/'grid_order_v2_training_events.csv').open()):
        if abs(float(x['gap'])-.02)<1e-9:groups[x['coin'],x['period']].append(x)
    rows=[]
    for (coin,period),items in groups.items():
        a=g.read(R/f'{coin}_{period}.csv');ts=[z[0] for z in a]
        for z in items:
            t=datetime.fromisoformat(z['t']);p=float(z['entry']);i=bisect_right(ts,t);j=bisect_left(ts,t+72*H)
            if j>=len(a) or ts[j]!=t+72*H or j-i!=71 or ts[j]>=datetime(2025,7,1):continue
            future=a[i:j];target=v.base.rp(p*1.03,v.base.old_at(t),True)
            k=next((k for k,z in enumerate(future) if z[2]>=max(target*1.0015,target+v.base.tick(target,v.base.old_at(z[0]))-1e-8)),None)
            if k is None or k==len(future)-1:continue
            z=future[k];later=future[k+1:]
            rows.append(dict(hours_to_activation=(z[0]-t).total_seconds()/3600,activation_close=z[4]/p-1,reached6=int(max(q[2] for q in later)>=p*1.06)))
    X=np.array([vec(z) for z in rows]);y=np.array([z['reached6'] for z in rows],float);mu=X.mean(0);sd=np.maximum(X.std(0),1e-8)
    Z=np.column_stack([np.ones(len(X)),(X-mu)/sd]);w=np.zeros(3);reg=np.diag([0.,len(X)*.05,len(X)*.05])
    for _ in range(35):
        p=1/(1+np.exp(-np.clip(Z@w,-30,30)));h=p*(1-p)
        d=np.linalg.solve((Z.T*h)@Z+reg+np.eye(3)*1e-8,Z.T@(y-p)-reg@w);w+=d
        if np.linalg.norm(d)<1e-8:break
    model=dict(n=len(y),base=float(y.mean()),weights=(w[1:]/sd).tolist(),bias=float(w[0]-mu@(w[1:]/sd)),features=['log1p_hours_to_activation','activation_close'],label='after first completed 3% crossing, later high >=6% of entry before 72h',note='No independent prospective test; original development simulated fills; price touch only')
    (R/'grid_g123_continuation_model.json').write_text(json.dumps(model,indent=2));print('TRAIN',model['n'],model['base'],flush=True)
    return model
def run():
    m=train();a=list(csv.DictReader((R/'grid_g123_conditional_excursion.csv').open()))
    for z in a:
        q=m['bias']+sum(i*j for i,j in zip(m['weights'],vec(z)));z['pred6']=1/(1+math.exp(-max(-30.,min(30.,q))))
    g.write('grid_g123_continuation_eval.csv',a)
    for p in ['full450','full180']:
        z=[x for x in a if x['period']==p];y=[int(x['reached6']) for x in z];q=[x['pred6'] for x in z]
        print('EVAL',p,len(z),'actual',round(st.mean(y),6),'pred',round(st.mean(q),6),'auc',round(auc(y,q),6),'brier',round(st.mean((i-j)**2 for i,j in zip(y,q)),6),'constant_brier',round(st.mean((i-m['base'])**2 for i in y),6),'accuracy',round(st.mean(int((i>.5)==(j>.5)) for i,j in zip(y,q)),6),'constant_acc',round(st.mean(int((i>.5)==(m['base']>.5)) for i in y),6),flush=True)
if __name__=='__main__':run()

