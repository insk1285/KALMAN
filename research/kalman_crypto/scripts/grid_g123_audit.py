"""G123: conditional post-activation price excursions, non-causal outcome audit.
Uses only completed bars after first observed 3% target crossing; not a trading forecast."""
import csv,math,statistics as st
from datetime import datetime,timedelta
from bisect import bisect_right,bisect_left
from collections import defaultdict
import grid_g119 as v
import grid_order_v4 as files
import grid_cross_study as g
R=v.R;H=timedelta(hours=1)
hist={}
for c in files.ALL:
    a=g.read(R/f'{c}_{files.fn(c)}.csv');hist[c]=([z[0] for z in a],a)
out=[]
for period in ['full450','full180']:
    for x in csv.DictReader((R/f'grid_g113_events_{period}_strict_exit72.csv').open()):
        t=datetime.fromisoformat(x['entry']);p=float(x['entry_price']);ts,a=hist[x['coin']]
        i=bisect_right(ts,t);j=bisect_left(ts,t+72*H)
        if j>=len(a) or ts[j]!=t+72*H or j-i!=71:continue
        future=a[i:j];target=v.base.rp(p*1.03,v.base.old_at(t),True)
        hit=next((k for k,z in enumerate(future) if z[2]>=max(target*1.0015,target+v.base.tick(target,v.base.old_at(z[0]))-1e-8)),None)
        if hit is None or hit==len(future)-1:continue
        z=future[hit];later=future[hit+1:];ref=z[4]
        high=max(q[2] for q in later);low=min(q[3] for q in later)
        out.append(dict(period=period,coin=x['coin'],entry=x['entry'],activation=z[0].isoformat(),episode=x['episode'],hours_to_activation=(z[0]-t).total_seconds()/3600,activation_close=ref/p-1,after_peak=high/p-1,after_low=low/p-1,additional_peak=high/ref-1,additional_low=low/ref-1,reached4=int(high>=p*1.04),reached5=int(high>=p*1.05),reached6=int(high>=p*1.06),back_to_entry=int(low<=p),close_at_72=later[-1][4]/p-1))
g.write('grid_g123_conditional_excursion.csv',out)
for p in ['full450','full180']:
    a=[x for x in out if x['period']==p]
    print('POST3',p,len(a),'episodes',len({x['episode'] for x in a}),'later4_5_6',*[round(st.mean(x['reached'+str(k)] for x in a),5) for k in [4,5,6]],'back_to_entry',round(st.mean(x['back_to_entry'] for x in a),5),'additional_peak_median',round(st.median(x['additional_peak'] for x in a),5),'additional_low_median',round(st.median(x['additional_low'] for x in a),5),flush=True)
    for lo,hi in [(0,6),(6,24),(24,72)]:
        z=[x for x in a if lo<=x['hours_to_activation']<hi]
        if z:print('ACTIVATION_SPEED',p,lo,hi,len(z),'reached6',round(st.mean(x['reached6'] for x in z),5),'back',round(st.mean(x['back_to_entry'] for x in z),5),'additional_peak_median',round(st.median(x['additional_peak'] for x in z),5),flush=True)
print('AUDIT_COMPLETE',len(out),flush=True)

