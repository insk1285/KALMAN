"""Fixed-entry horizon audit; price marks, not realizable fills."""
import csv,statistics as st
from datetime import datetime,timedelta
from collections import defaultdict
import grid_order_v4 as v
import grid_cross_study as g
R=v.R;H=timedelta(hours=1)
hist={c:{z[0]:z for z in g.read(R/f'{c}_{v.fn(c)}.csv')} for c in v.ALL}
out=[]
for period in ['full450','full180']:
    with (R/f'grid_g125_events_{period}_strict_target60.csv').open() as f:
        for z in csv.DictReader(f):
            t=datetime.fromisoformat(z['entry']);p=float(z['entry_price']);h=hist[z['coin']]
            if any(t+i*H not in h for i in range(1,73)):continue
            a=dict(period=period,coin=z['coin'],episode=z['episode'],entry=z['entry'],notional=int(z['units'])*6000)
            for n in [12,24,48,72]:
                px=h[t+n*H][1]*.9995
                a[f'net{n}']=px/p*.999/1.001-1
                a[f'pnl{n}']=a['notional']*(px/p*.999-1.001)
            out.append(a)
g.write('grid_g133_fixed_entry_horizons.csv',out)
for period in ['full450','full180']:
    a=[z for z in out if z['period']==period]
    print('HORIZON',period,len(a),'episodes',len({x['episode'] for x in a}),flush=True)
    for n in [12,24,48,72]:
        q=[x[f'net{n}'] for x in a];agg=defaultdict(float)
        for x in a:agg[x['episode']]+=x[f'pnl{n}']
        print('H',n,'mean',round(100*st.mean(q),4),'median',round(100*st.median(q),4),'positive',round(st.mean(x>0 for x in q),5),'pnl',round(sum(agg.values()),2),'positive_episodes',sum(x>0 for x in agg.values()),flush=True)
print('AUDIT_COMPLETE',len(out),flush=True)

