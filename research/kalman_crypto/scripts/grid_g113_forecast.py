"""G113: train target-specific 72h return models on original development events only."""
import csv,json,math
from collections import defaultdict
from bisect import bisect_right,bisect_left
from datetime import datetime,timedelta
import numpy as np
import grid_order_v4 as v
import grid_order_v2 as o
import grid_cross_study as g
import grid_g96 as b
R=v.R;H=timedelta(hours=1);GAPS=[.02,.025,.03]
def fit():
    rows=list(csv.DictReader((R/'grid_order_v2_training_events.csv').open()))
    groups=defaultdict(list)
    for x in rows:
        if abs(float(x['gap'])-.02)<1e-8:groups[x['coin'],x['period']].append(x)
    X=[];Ys=[];Ps=[]
    for (c,period),z in groups.items():
        a=g.read(R/f'{c}_{period}.csv');ts=[q[0] for q in a]
        for x in z:
            t=datetime.fromisoformat(x['t']);p=float(x['entry']);i=bisect_right(ts,t);j=bisect_left(ts,t+72*H)
            if j>=len(a) or ts[j]!=t+72*H or j-i<70 or ts[j]>=datetime(2025,7,1):continue
            y=[];pnl=[]
            for gap in GAPS:
                s=b.rp(p*(1+gap),o.pool.old_at(t),True)
                hit=any(q[2]>=max(s*1.0015,s+b.tick(s,o.pool.old_at(q[0]))-1e-8) for q in a[i:j])
                px=s if hit else a[j][1]*.9995
                y.append(int(hit));pnl.append(6000/p*px*.999-6000*1.001)
            X.append([float(x[k]) for k in o.FEATS]);Ys.append(y);Ps.append(pnl)
    X=np.array(X);Y=np.array(Ys);P=np.array(Ps);mu=X.mean(0);sd=np.maximum(X.std(0),1e-8);Z=(X-mu)/sd;Z1=np.column_stack([np.ones(len(X)),Z])
    models=[]
    for j,gap in enumerate(GAPS):
        y=Y[:,j];p=P[:,j];w=np.zeros(Z1.shape[1]);reg=np.diag([0.]+[len(X)*.03]*(Z1.shape[1]-1))
        for _ in range(30):
            pred=1/(1+np.exp(-np.clip(Z1@w,-30,30)));h=pred*(1-pred)
            delta=np.linalg.solve((Z1.T*h)@Z1+reg+np.eye(len(w))*1e-8,Z1.T@(y-pred)-reg@w);w+=delta
            if np.linalg.norm(delta)<1e-8:break
        ew=np.linalg.solve(Z.T@Z+len(X)*.1*np.eye(Z.shape[1]),Z.T@(p-p.mean()))
        models.append(dict(gap=gap,hit=dict(weights=(w[1:]/sd).tolist(),bias=float(w[0]-mu@(w[1:]/sd))),ev=dict(weights=(ew/sd).tolist(),bias=float(p.mean()-mu@(ew/sd))),hit_rate=float(y.mean()),mean_pnl=float(p.mean())))
    out=dict(n=len(X),models=models,features=o.FEATS,protocol='Original 2% development fills only, future bars strictly before 72h forced open, original 2% admission unchanged; hypothetical price touch not fill. No fitting on subsequent evaluated periods.')
    (R/'grid_g113_target_model.json').write_text(json.dumps(out,indent=2))
    print('TARGET_TRAIN',len(X),[(z['gap'],round(z['hit_rate'],5),round(z['mean_pnl'],2)) for z in models],flush=True)
if __name__=='__main__':fit()

