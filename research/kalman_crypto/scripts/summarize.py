import os,csv,json,statistics as st
from pathlib import Path
from collections import defaultdict
d=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
with (d/'grid_results.csv').open() as f:
    r=list(csv.DictReader(f))
num=['gap','adds','cap','fee','ret','mdd','realized','unrealized','grid_profit','fees','roundtrips','buys','sells','max_inventory','budget','deployed','batches','hold','matched_dca','nav']
for x in r:
    for k in num:x[k]=float(x[k])
print('ROWS',len(r),'PERIODS',sorted({(x['coin'],x['period']) for x in r}))
def key(x):return (x['mode'],x['gap'],int(x['adds']),x['trigger'],x['cap'],x['fee'])
def brief(rows):
    a=lambda k:round(st.mean(x[k] for x in rows),2)
    return dict(n=len(rows),ret=a('ret'),med=round(st.median(x['ret'] for x in rows),2),mdd=a('mdd'),worst=round(min(x['ret'] for x in rows),2),best=round(max(x['ret'] for x in rows),2),realized=round(a('realized')),unrealized=round(a('unrealized')),gridp=round(a('grid_profit')),fees=round(a('fees')),cycles=round(a('roundtrips')),batches=a('batches'),invested=round(a('deployed')),maxinv=a('max_inventory'),hold=a('hold'),dca=a('matched_dca'),excess=round(st.mean(x['ret']-x['matched_dca'] for x in rows),2),wins=sum(x['ret']>x['matched_dca'] for x in rows),positive=sum(x['ret']>0 for x in rows))
groups=defaultdict(list)
for x in r:groups[(x['period'],key(x))].append(x)
periods=['180d_60m','dev150_60m','recent30_60m','recent30_5m']
for p in periods:
    print('PERIOD',p)
    for k in [('fixed',.003,5,'drop',.8,.0005),('fixed',.005,5,'drop',.8,.0005),('fixed',.008,5,'drop',.8,.0005),('fixed',.01,5,'drop',.8,.0005),('fixed',.015,5,'drop',.8,.0005),('fixed',.02,5,'drop',.8,.0005),('recenter',.005,5,'drop',.8,.0005),('atr',.005,5,'drop',.8,.0005),('kalman',.005,5,'drop',.8,.0005),('fixed',.005,0,'drop',.8,.0005),('fixed',.005,3,'drop',.8,.0005),('fixed',.005,5,'rebound',.8,.0005),('fixed',.005,5,'drop',.6,.0005),('fixed',.005,5,'drop',.8,.001)]:
        v=groups.get((p,k),[])
        if v:print(json.dumps([k,brief(v)]))
print('COINDETAIL')
for x in r:
    if x['period'] in ('180d_60m','recent30_5m') and key(x) in [('fixed',.005,5,'drop',.8,.0005),('fixed',.01,5,'drop',.8,.0005),('kalman',.005,5,'drop',.8,.0005)]:
        print(json.dumps({k:x[k] for k in ['coin','period','mode','gap','ret','mdd','realized','unrealized','grid_profit','fees','roundtrips','batches','deployed','nav','hold','matched_dca']}))
print('RANK_DEV')
for a in [0,3,5]:
    ks=[k for (p,k),v in groups.items() if p=='dev150_60m' and k[2]==a and k[-1]==.0005]
    ks=sorted(ks,key=lambda k:brief(groups[('dev150_60m',k)])['med'],reverse=True)
    for k in ks[:3]:
        print(json.dumps([k,{p:brief(groups[(p,k)]) for p in periods if (p,k) in groups}]))

