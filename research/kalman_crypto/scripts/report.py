import os,csv,statistics as st
from pathlib import Path
from collections import defaultdict
d=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
with (d/'grid_results.csv').open() as f:r=list(csv.DictReader(f))
for x in r:
    for k in ['gap','adds','cap','fee','ret','mdd','realized','unrealized','grid_profit','fees','roundtrips','batches','budget','deployed','nav','hold','matched_dca','max_inventory']:
        x[k]=float(x[k])
g=defaultdict(list)
for x in r:g[x['period'],x['mode'],x['gap'],int(x['adds']),x['trigger'],x['cap'],x['fee']].append(x)
def m(v,k):return st.mean(x[k] for x in v)
def stats(v):return [round(m(v,k),2) for k in ['ret','mdd','realized','unrealized','grid_profit','fees','roundtrips','batches','hold','matched_dca','max_inventory']]+[sum(x['ret']>0 for x in v),sum(x['ret']>x['matched_dca'] for x in v)]
print('N',len(r),'unique',len(g),'group sizes',sorted(set(map(len,g.values()))))
print('COLUMNS: ret,mdd,realized,unrealized,grid_profit,fees,roundtrips,batches,hold,dca,max_inventory,positive,beat_dca')
for p in ['180d_60m','dev150_60m','recent30_60m','recent30_5m']:
    print('PERIOD',p)
    keys=[('fixed',gap,5,'drop',.8,.0005) for gap in [.003,.005,.008,.01,.015,.02]]+[(mode,.005,5,'drop',.8,.0005) for mode in ['recenter','atr','kalman']]+[('fixed',.005,a,'drop',.8,.0005) for a in [0,3]]+[('fixed',.005,5,'rebound',.8,.0005),('fixed',.005,5,'drop',.6,.0005),('fixed',.005,5,'drop',.8,.001),('fixed',.01,5,'drop',.8,.001),('fixed',.01,0,'drop',.8,.0005),('fixed',.01,3,'drop',.8,.0005)]
    for k in keys:print(k,stats(g[(p,*k)]))
print('COIN: period, coin, ret, mdd, realized, unrealized, grid_profit, fees, roundtrips, batches, hold, dca')
for x in r:
    if x['period'] in ('180d_60m','recent30_5m') and (x['mode'],x['gap'],x['adds'],x['trigger'],x['cap'],x['fee'])==('fixed',.01,5,'drop',.8,.0005):
        print(x['period'],x['coin'],*[round(x[k],2) for k in ['ret','mdd','realized','unrealized','grid_profit','fees','roundtrips','batches','hold','matched_dca']])
print('DEV selected by median total return per budget')
for a in [0,3,5]:
    ks=[k[1:] for k in g if k[0]=='dev150_60m' and k[3]==a and k[-1]==.0005]
    k=max(ks,key=lambda k:st.median(x['ret'] for x in g['dev150_60m',*k]))
    print(k,'dev median',round(st.median(x['ret'] for x in g['dev150_60m',*k]),2),'dev',stats(g['dev150_60m',*k]),'recent',stats(g['recent30_5m',*k]))
print('ACCOUNT PNL IDENTITY',max(abs(x['nav']-x['budget']-x['realized']-x['unrealized']) for x in r))

