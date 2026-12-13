import os,csv,statistics as s
from pathlib import Path
from collections import defaultdict
d=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
with (d/'grid_results.csv').open() as f:r=list(csv.DictReader(f))
for x in r:
    for k in ('ret','mdd','fee','budget','nav','adds','realized','unrealized','matched_dca','gap','cap'):x[k]=float(x[k])
for p in sorted(set(x['period'] for x in r)):
    v=[x for x in r if x['period']==p]
    print(p,len(v),'positive',sum(x['ret']>0 for x in v),'beat_dca',sum(x['ret']>x['matched_dca'] for x in v),'range',round(min(x['ret'] for x in v),2),round(max(x['ret'] for x in v),2))
    g=defaultdict(list)
    for x in v:
        if x['adds']==5 and x['fee']==.0005:g[x['mode'],x['gap'],x['trigger'],x['cap']].append(x)
    top=sorted(g.items(),key=lambda a:s.mean(x['ret'] for x in a[1]),reverse=True)[:3]
    print('TOP5ADD',[(k,round(s.mean(x['ret'] for x in v),3),round(s.mean(x['mdd'] for x in v),3)) for k,v in top])
    for a in (0,3,5):
        z=[x for x in v if x['mode']=='fixed' and x['gap']==.005 and x['trigger']=='drop' and x['cap']==.8 and x['fee']==.0005 and x['adds']==a]
        profit=s.mean(x['nav']-x['budget'] for x in z)
        print('SAME720',a,round(profit),round(profit/7200000*100,3))
print('OK')

