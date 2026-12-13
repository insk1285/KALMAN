"""Diagnostic of observed historical event payoffs by market and model score. No live orders."""
import csv,math,statistics as st
from bisect import bisect_left,bisect_right
from datetime import datetime,timedelta
from collections import defaultdict
import grid_adaptive as a
import grid_order_v4 as v
import grid_order_v2 as o
import grid_cross_study as g
R=v.R;out=[]
for u in ['known','external']:
    events=list(csv.DictReader(open(R/f'grid_order_v3_{u}_eval.csv')))
    hist={}
    for c in {x['coin'] for x in events}:
        z=g.read(R/f'{c}_{v.fn(c)}.csv');hist[c]=([q[0] for q in z],z)
    for x in events:
        if x['period']!='full450' or float(x['p168'])<.97:continue
        t=datetime.fromisoformat(x['t']);p=float(x['entry']);s=float(x['target']);ts,z=hist[x['coin']]
        i=bisect_right(ts,t);j=bisect_left(ts,t+timedelta(days=7))
        if j<=i or t+timedelta(days=7)-ts[j-1]-timedelta(hours=1)>timedelta(hours=3):continue
        hit=any(q[2]>=s*1.0002 and q[2]>=s+o.pool.tick(s,o.pool.old_at(q[0]))-1e-8 for q in z[i:j])
        exitp=s if hit else z[j-1][4]*.9995
        profit=6000/p*exitp*.9995-6000*1.0005
        f=(0.,tuple(float(x[k]) for k in o.FEATS[:9]));reg=a.regime(f)
        prob=float(x['p168']);out.append(dict(coin=x['coin'],universe=u,gap=float(x['gap']),t=x['t'],prob=prob,regime=reg,hit=int(hit),pnl=profit))
g.write('grid_adaptive_event_audit.csv',out)
print('N',len(out),flush=True)
for key in ['all','gap2']:
    z=[x for x in out if key=='all' or x['gap']==.02]
    print('SCOPE',key,len(z),flush=True)
    for mode in ['prob','regime']:
        groups=defaultdict(list)
        for x in z:
            p=x['prob'];k=x['regime'] if mode=='regime' else ('97-98' if p<.98 else '98-99' if p<.99 else '99+')
            groups[k].append(x)
        for k,b in sorted(groups.items()):
            print(mode,k,len(b),round(st.mean(x['hit'] for x in b),5),round(st.mean(x['pnl'] for x in b),3),round(min(x['pnl'] for x in b),3),flush=True)
print('DONE',flush=True)

