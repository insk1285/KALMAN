"""Outcome audit: 24h/72h price persistence and cluster dependence. Not a live signal."""
import csv,math,statistics as st
from datetime import datetime,timedelta
from collections import defaultdict
from bisect import bisect_right
import grid_crash_context as c
import grid_cross_study as g
R=c.R;H=c.H
hist={}
for coin in c.CORE:
    a=c.raw(coin);hist[coin]={z[0]+H:z[4] for z in a}
rows=list(csv.DictReader(open(R/'grid_crash_event_context.csv')))
out=[]
for x in rows:
    if x['rule']!='fixed6':continue
    t=datetime.fromisoformat(x['entry']);p=float(x['entry_price']);h=hist[x['coin']]
    # Both outcomes measured only after the entry candle, without using its unknown intra-hour path.
    if t+24*H not in h or t+72*H not in h:continue
    r24=h[t+24*H]/p-1;r72=h[t+72*H]/p-1
    if r24<=-.05 and r72<=-.05:k='persistent_weakness'
    elif r24>=0 and r72>=0:k='recovered_24_72'
    else:k='mixed'
    out.append(dict(x,post24=r24,post72=r72,outcome=k))
g.write('grid_crash_persistence_eval.csv',out)
for period in ['full450','early270','full180']:
    a=[x for x in out if x['period']==period]
    print('PERSISTENCE',period,len(a),flush=True)
    for k in ['persistent_weakness','recovered_24_72','mixed']:
        z=[x for x in a if x['outcome']==k]
        if z:print('OUTCOME',k,len(z),'pnl',round(sum(float(x['pnl']) for x in z),2),'mean',round(st.mean(float(x['pnl']) for x in z),2),'hit24',round(st.mean(int(x['closed']) and float(x['hours'])<=24 for x in z),5),flush=True)
    for system in ['0','1']:
        # bool values saved by context are ints, not retrospective classification.
        z=[x for x in a if x['systemic']==system]
        if z:print('CONTEXT',system,len(z),'persist',round(st.mean(x['outcome']=='persistent_weakness' for x in z),5),'recovered',round(st.mean(x['outcome']=='recovered_24_72' for x in z),5),flush=True)
    full=[x for x in rows if x['period']==period and x['rule']=='fixed6'];groups=defaultdict(list)
    for x in full:groups[x['entry'][:10]].append(x)
    agg=sorted([(day,sum(float(x['pnl']) for x in z),len(z),len({x['coin'] for x in z})) for day,z in groups.items()],key=lambda x:x[1],reverse=True)
    total=sum(x[1] for x in agg)
    print('CLUSTERS',period,'days',len(agg),'hours',len({x['entry'] for x in full}),'top3',agg[:3],'worst3',agg[-3:],'pnl_ex_top3',round(total-sum(x[1] for x in agg[:3]),2),flush=True)
print('COMPLETE',len(out),flush=True)

