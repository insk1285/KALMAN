"""Event-group paired PNL audit; no live signals and no inference of independent trades."""
import csv,json,statistics as st
from collections import defaultdict
import numpy as np
import grid_g125 as v
R=v.R
def rows(rule,period='full450'):
    p=R/f'grid_g125_events_{period}_strict_{rule}.csv'
    if not p.exists():return []
    return list(csv.DictReader(p.open()))
def group(a):
    d=defaultdict(float)
    for x in a:d[x['episode']]+=float(x['pnl'])
    return d
def run():
    names=['target60','target70','target80','target100','target120','target80_h120','target100_h120','target120_h120','mix68','mix610']
    baseline=group(rows('target60'));assert baseline
    out=[];rng=np.random.default_rng(125)
    for rule in names:
        d=group(rows(rule));ids=sorted(set(baseline)|set(d))
        val=np.array([d.get(k,0.) for k in ids]);ref=np.array([baseline.get(k,0.) for k in ids]);delta=val-ref
        sim=delta[rng.integers(0,len(ids),size=(5000,len(ids)))].sum(axis=1)
        top=sorted(d,key=d.get,reverse=True)[:3];total=sum(d.values())
        out.append(dict(rule=rule,events=len(d),positive=sum(z>0 for z in d.values()),total_pnl=total,top3_pnl=sum(d[k] for k in top),ex_top3=total-sum(d[k] for k in top),delta_vs_6=float(delta.sum()),positive_delta_episodes=int((delta>1e-8).sum()),negative_delta_episodes=int((delta<-1e-8).sum()),cluster_bootstrap_low=float(np.quantile(sim,.025)),cluster_bootstrap_high=float(np.quantile(sim,.975)),cluster_bootstrap_positive=float((sim>0).mean())))
        print('EPISODE',json.dumps(out[-1]),flush=True)
    v.base.g.write('grid_g129_episode_audit.csv',out)
    print('AUDIT_COMPLETE',len(out),flush=True)
if __name__=='__main__':run()

