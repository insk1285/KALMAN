import os,csv,statistics as st,json
from pathlib import Path
from collections import defaultdict
d=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
p=d/'grid_recovery_results.csv'
with p.open() as f:r=list(csv.DictReader(f))
fields=['gap','init_pct','adds','age','drop','rcap','fee','strict','mode','gate']
num=[k for k in fields if k not in ('mode','gate')]+['ret','liq_ret','mdd','nav','realized','unrealized','grid_profit','fees','cycles','rescue_started','rescue_closed','rescue_pending','rescue_pnl','rescue_unreal','rescue_cash_peak','rescue_wait_days','batches','avg_inventory','max_inventory','resets','hold']
for x in r:
    for k in num:x[k]=float(x[k])
def key(x):return tuple(x[k] for k in fields)
g=defaultdict(list);idx={}
for x in r:g[x['period'],key(x)].append(x);idx[x['period'],x['coin'],key(x)]=x
def base(k):return k[:3]+(0.,0.,.2)+k[6:]
def stats(v):
    a=lambda k:round(st.mean(x[k] for x in v),4)
    started=sum(x['rescue_started'] for x in v);closed=sum(x['rescue_closed'] for x in v)
    ds=[x['ret']-idx[x['period'],x['coin'],base(key(x))]['ret'] for x in v]
    return dict(ret=a('ret'),delta=round(st.mean(ds),4),wins=sum(t>1e-8 for t in ds),n=len(v),mdd=a('mdd'),realized=round(a('realized')),unrealized=round(a('unrealized')),grid=round(a('grid_profit')),fees=round(a('fees')),cycles=round(a('cycles')),rescue_started=int(started),rescue_closed=int(closed),rescue_rate=round(closed/started*100,1) if started else None,rescue_pending=int(started-closed),rescue_pnl=round(a('rescue_pnl')),rescue_unreal=round(a('rescue_unreal')),rescue_cash_peak=round(a('rescue_cash_peak')),recovery_days=round(sum(x['rescue_wait_days']*x['rescue_closed'] for x in v)/closed,2) if closed else None,avg_inventory=a('avg_inventory'),batches=a('batches'),positive=sum(x['ret']>0 for x in v))
ps=['2024Q4','2025Q1','hist_A','hist_B','dev150','full180','recent30_5m','full450']
def k(age=0,drop=0,cap=.2,mode='fixed',gap=.01,init=0,adds=5,fee=.0005,strict=.0002,gate='none'):
    return(gap,init,adds,age,drop,cap,fee,strict,mode,gate)
print('N',len(r),'groups',len(g),'sizes',sorted(set(map(len,g.values()))),'pnl_error',max(abs(x['nav']-7200000-x['realized']-x['unrealized']) for x in r),'rescue_identity',all(x['rescue_started']==x['rescue_closed']+x['rescue_pending'] for x in r))
for p in ps:
    print('PERIOD',p)
    for age,drop in [(0,0),(7,.05),(7,.1),(14,.05),(14,.1),(30,.05),(30,.1)]:
        print('CORE',age,drop,json.dumps(stats(g[p,k(age,drop)])))
print('TRAILING + RECOVERY')
for p in ['2024Q4','2025Q1','full180','recent30_5m','full450']:
    for age,drop in [(0,0),(7,.05),(7,.1),(14,.05),(14,.1)]:
        print(p,age,drop,json.dumps(stats(g[p,k(age,drop,mode='up')])))
print('CAP/FEE SENSITIVITY, 7D 5 and 10')
for p in ['full180','full450','recent30_5m']:
    for drop in [.05,.1]:
        for cap in [.1,.2,.3]:
            print(p,drop,cap,json.dumps(stats(g[p,k(7,drop,cap)])))
        print('STRESS',p,drop,json.dumps(stats(g[p,k(7,drop,fee=.001,strict=.0005)])))
print('INIT 10%, GAP .5%/1%')
for p in ['full180','full450','recent30_5m','2024Q4','2025Q1']:
    for gap in [.005,.01]:
        for age,drop in [(0,0),(7,.05),(7,.1)]:
            print(p,gap,age,drop,json.dumps(stats(g[p,k(age,drop,init=10,gap=gap)])))
blocks=['2024Q4','2025Q1','hist_A','hist_B','dev150','recent30_5m']
print('PAIRED ROBUSTNESS, base fee, across non-overlapping evaluation windows')
for mode in ['fixed','up']:
    for age,drop in [(7,.05),(7,.1),(14,.05),(14,.1),(30,.05),(30,.1)]:
        v=[x for x in r if x['period'] in blocks and x['mode']==mode and x['age']==age and x['drop']==drop and x['rcap']==.2 and x['fee']==.0005 and x['gate']=='none']
        print(mode,age,drop,json.dumps(stats(v)))
print('COIN DETAILS CORE 7d 5/10')
for p in ['full450','recent30_5m']:
    for age,drop in [(0,0),(7,.05),(7,.1)]:
        for x in g[p,k(age,drop)]:
            print(p,age,drop,x['coin'],round(x['ret'],3),round(x['mdd'],3),int(x['rescue_started']),int(x['rescue_closed']),round(x['rescue_unreal']),round(x['rescue_cash_peak']))
print('COMPLETE')

