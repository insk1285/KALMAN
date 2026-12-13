"""G114: price excursion audit after observed baseline entries.
No outcome is used in the simulated entry decisions."""
import csv,math,statistics as st
from datetime import datetime,timedelta
from collections import defaultdict
from bisect import bisect_right,bisect_left
import grid_g113 as v
import grid_cross_study as g
import grid_order_v4 as files
R=v.R;H=timedelta(hours=1);hist={}
for c in files.ALL:
    a=g.read(R/f'{c}_{files.fn(c)}.csv');hist[c]=([x[0] for x in a],a)
out=[]
for period in ['full450','full180']:
    rows=list(csv.DictReader((R/f'grid_g113_events_{period}_strict_exit72.csv').open()))
    for z in rows:
        t=datetime.fromisoformat(z['entry']);p=float(z['entry_price']);ts,a=hist[z['coin']]
        i=bisect_right(ts,t);j=bisect_left(ts,t+72*H)
        if j>=len(a) or ts[j]!=t+72*H or j-i!=71:continue
        future=a[i:j]
        peak=max(x[2] for x in future);low=min(x[3] for x in future)
        hits={}
        for gap in [.02,.025,.03]:
            s=v.base.rp(p*(1+gap),v.base.old_at(t),True)
            hit=next((x for x in future if x[2]>=max(s*1.0015,s+v.base.tick(s,v.base.old_at(x[0]))-1e-8)),None)
            hits['hit'+str(round(gap*1000))]=int(hit is not None)
            hits['time'+str(round(gap*1000))]=(hit[0]-t).total_seconds()/3600 if hit else 72.
        out.append(dict(z,mfe=100*(peak/p-1),mae=100*(low/p-1),**hits))
g.write('grid_g114_excursion_events.csv',out)
for period in ['full450','full180']:
    a=[z for z in out if z['period']==period]
    print('AUDIT',period,len(a),'mfe_median',round(st.median(x['mfe'] for x in a),4),'mae_median',round(st.median(x['mae'] for x in a),4),'hits',[round(st.mean(x['hit'+str(k)] for x in a),5) for k in [20,25,30]],flush=True)
    for mode in ['distance','volatility','prob']:
        groups=defaultdict(list)
        for z in a:
            p=float(z['entry_distance']);v0=float(z['rv24']);prob=float(z['prob'])
            key=('near_or_above' if p<=.005 else '0.5to2' if p<=.02 else 'over2') if mode=='distance' else ('low' if v0<.04 else 'middle' if v0<.07 else 'high') if mode=='volatility' else ('97to98' if prob<.98 else '98plus')
            groups[key].append(z)
        for k,z in sorted(groups.items()):
            print('GROUP',period,mode,k,len(z),'mfe',round(st.median(x['mfe'] for x in z),3),'hit2',round(st.mean(x['hit20'] for x in z),5),'hit3',round(st.mean(x['hit30'] for x in z),5),'time3',round(st.median(x['time30'] for x in z),2),'pnl',round(st.mean(float(x['pnl']) for x in z),2),flush=True)
print('COMPLETE',len(out),flush=True)

