"""Probability model support audit. No fitting on evaluated outcomes."""
import csv,json,statistics as st,math
from pathlib import Path
import grid_order_v5 as v
import grid_order_v2 as o
R=v.R
with (R/'grid_order_v2_training_events.csv').open() as f:a=list(csv.DictReader(f))
def q(z,p):
    z=sorted(z);i=(len(z)-1)*p;k=int(i)
    return z[k]+(i-k)*(z[min(k+1,len(z)-1)]-z[k])
bounds={k:[q([float(x[k]) for x in a],p) for p in [.005,.995]] for k in o.FEATS}
m=v.bundle()['p']
print('TRAIN_N',len(a),'entry_dist_005_995',bounds['entry_dist'],'target_gap_005_995',bounds['target_gap'],flush=True)
out=[]
for u in ['known','external']:
    with (R/f'grid_order_v3_{u}_eval.csv').open() as f:r=list(csv.DictReader(f))
    for x in r:
        d=dict(x)
        d['outside']=sum(float(x[k])<b[0] or float(x[k])>b[1] for k,b in bounds.items())
        d['entry_outside']=int(not(bounds['entry_dist'][0]<=float(x['entry_dist'])<=bounds['entry_dist'][1]))
        out.append(d)
    for p in ['full450','full180']:
        for low,high in [(0,.95),(.95,.97),(.97,1.00001)]:
            z=[x for x in out if x['universe']==u and x['period']==p and low<=float(x['p168'])<high]
            if not z:continue
            print('SUPPORT',u,p,low,high,len(z),'hit',round(st.mean(float(x['y168']) for x in z),5),'outside_any',round(st.mean(x['outside']>0 for x in z),5),'entry_outside',round(st.mean(x['entry_outside'] for x in z),5),'median_entry_dist',round(st.median(float(x['entry_dist']) for x in z),5),flush=True)
            for name,subset in [('in',[x for x in z if x['outside']==0]),('out',[x for x in z if x['outside']>0])]:
                if subset:print('SUBSET',u,p,low,name,len(subset),round(st.mean(float(x['y168']) for x in subset),5),flush=True)
(R/'grid_order_v5_support_bounds.json').write_text(json.dumps(bounds,indent=2))
v.g.write('grid_order_v5_support_eval.csv',out)
print('COMPLETE',len(out),flush=True)

