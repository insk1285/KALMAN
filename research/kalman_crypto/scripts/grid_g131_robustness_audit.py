import csv,json,statistics as st
from collections import defaultdict
from pathlib import Path
from datetime import datetime
R=Path(__file__).parent
for rule in ['target120','target150','target200','hold72','hold120']:
    a=list(csv.DictReader((R/f'grid_g131_events_full450_strict_{rule}.csv').open()))
    d=defaultdict(float)
    for z in a:d[z['episode']]+=float(z['pnl'])
    vals=sorted(d.values(),reverse=True);total=sum(vals)
    hours=[float(z['hours']) for z in a]
    print('ROBUSTNESS',rule,'orders',len(a),'episodes',len(vals),'positive',sum(x>0 for x in vals),'total',round(total,2),'top3_pct',round(sum(vals[:3])/total*100,2),'ex_top3',round(sum(vals[3:]),2),'median_hours',round(st.median(hours),2),'over72h',sum(h>72 for h in hours),flush=True)

