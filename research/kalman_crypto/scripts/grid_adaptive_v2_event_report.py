import csv,statistics as s
from pathlib import Path
from collections import defaultdict
for f in sorted(Path('.').glob('grid_adaptive_v2_events_*_6_base_fixed6.csv')):
    a=list(csv.DictReader(f.open()));print('FILE',f.name,len(a))
    for mode in ['prob','regime','notional']:
        d=defaultdict(list)
        for x in a:
            p=float(x['prob']);k=('97-98' if p<.98 else '98-99' if p<.99 else '99+') if mode=='prob' else x[mode]
            d[k].append(x)
        for k,z in sorted(d.items()):
            valid=[x for x in z if int(x['closed']) or float(x['hours'])>=168]
            hit=sum(int(x['closed']) and float(x['hours'])<=168 for x in valid)
            print(mode,k,'n',len(z),'eligible7',len(valid),'hit7',round(100*hit/len(valid),2) if valid else None,'closed',sum(int(x['closed']) for x in z),'net',round(sum(float(x['pnl']) for x in z),2),'avg_pnl',round(s.mean(float(x['pnl']) for x in z),2),'median_hours',round(s.median(float(x['hours']) for x in z),2),'open',sum(not int(x['closed']) for x in z))

