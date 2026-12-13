import os,csv,statistics as st,json
from collections import defaultdict
from pathlib import Path
d=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
with (d/'grid_v2_results.csv').open() as f:r=list(csv.DictReader(f))
num=['gap','init_pct','adds','cap','stop_days','stop_loss','fee','strict','budget','nav','ret','liq_ret','mdd','realized','unrealized','grid_profit','fees','roundtrips','stop_lots','stop_pnl','batches','deployed','avg_inventory','max_inventory','gate_open_pct','hold','dca']
for x in r:
    for k in num:x[k]=float(x[k])
fields=['gap','init_pct','gate','adds','trigger','cap','stop_days','stop_loss','fee','strict']
g=defaultdict(list)
for x in r:g[x['period'],tuple(x[k] for k in fields)].append(x)
ps=['hist_A_135d','hist_B_135d','dev150','full180','recent30_60m','recent30_5m']
def stats(v):
    return {k:round(st.mean(x[k] for x in v),3 if k in ('ret','liq_ret','mdd','avg_inventory','max_inventory','hold','dca','batches','gate_open_pct') else 0) for k in ['ret','liq_ret','mdd','realized','unrealized','grid_profit','fees','roundtrips','stop_lots','stop_pnl','batches','avg_inventory','max_inventory','gate_open_pct','hold','dca']}|{'positive':sum(x['ret']>0 for x in v),'beat_dca':sum(x['ret']>x['dca'] for x in v),'worst':round(min(x['ret'] for x in v),3)}
def k(gap=.01,init=30,gate='none',adds=5,trigger='drop',cap=.8,sd=0,sl=.05,fee=.0005,strict=.0002):
    return(gap,init,gate,adds,trigger,cap,sd,sl,fee,strict)
def brief(key):
    return {p:[stats(g[p,key])[z] for z in ['ret','mdd','grid_profit','avg_inventory','positive']] for p in ps}
print('N',len(r),'groups',len(g),'group_sizes',sorted(set(map(len,g.values()))),'pnl_error',max(abs(x['nav']-x['budget']-x['realized']-x['unrealized']) for x in r))
print('ALL PERIODS')
for p in ps:
    v=[x for x in r if x['period']==p]
    print(p,'N',len(v),'positive',sum(x['ret']>0 for x in v),'BH avg',round(st.mean(x['hold'] for x in v),3),'ret range',round(min(x['ret'] for x in v),3),round(max(x['ret'] for x in v),3),'configs with avg>0',sum(stats(z)['ret']>0 for (pp,kk),z in g.items() if p==pp))
print('COLUMNS FOR BRIEF ret,mdd,grid_profit,avg_inventory,positive')
print('INITIAL VS GATES 1pct, adds5, drop')
for init in [0,10,20,30]:
    for gate in ['none','ema','kalman']:
        kk=k(init=init,gate=gate)
        print(init,gate,json.dumps(brief(kk)))
print('ADDITIONAL BATCHES .5 and 1pct, initial 10pct and 30pct, no/EMA')
for gap,init,gate in [(.005,30,'none'),(.01,30,'none'),(.01,10,'none'),(.01,10,'ema'),(.01,0,'ema')]:
    for adds in [0,3,5]:
        kk=k(gap,init,gate,adds)
        print(kk[:4],json.dumps(brief(kk)))
print('TRIGGERS init10, EMA and Kalman, 1pct')
for gate in ['ema','kalman']:
    for t in ['drop','gated_drop','rebound','deep']:
        kk=k(init=10,gate=gate,trigger=t)
        print(gate,t,json.dumps(brief(kk)))
print('CAP 1pct init10 EMA')
for cap in [.2,.4,.6,.8]:
    print(cap,json.dumps(brief(k(init=10,gate='ema',cap=cap))))
print('STOP 1pct init10 EMA')
for sd in [0,7,30]:
    kk=k(init=10,gate='ema',sd=sd)
    print(sd,json.dumps(brief(kk)),json.dumps({p:stats(g[p,kk])['stop_pnl'] for p in ps}))
keys=[kk for (p,kk) in g if p=='dev150' and kk[-2]==.0005]
# Lock selection solely on previously examined development window; earlier windows are historical checks.
classes={'all':keys,'none_gate':[kk for kk in keys if kk[2]=='none'],'ema':[kk for kk in keys if kk[2]=='ema'],'kalman':[kk for kk in keys if kk[2]=='kalman'],'initial30':[kk for kk in keys if kk[1]==30],'no_add':[kk for kk in keys if kk[3]==0],'max5':[kk for kk in keys if kk[3]==5]}
print('DEV BEST BY MEAN')
for name,ks in classes.items():
    kk=max(ks,key=lambda kk:st.mean(x['ret'] for x in g['dev150',kk]))
    print(name,kk,json.dumps(brief(kk)))
    if name in ['all','max5']:print('DETAIL',name,json.dumps({p:stats(g[p,kk]) for p in ps}))
# Retrospective stability, not selection proof. Use non-overlapping four chronological periods.
blocks=['hist_A_135d','hist_B_135d','dev150','recent30_5m']
print('ROBUST RETROSPECTIVE min avg top')
for kk in sorted(keys,key=lambda kk:min(stats(g[p,kk])['ret'] for p in blocks),reverse=True)[:5]:
    print(kk,json.dumps(brief(kk)))
print('FEE STRESS 1pct initial 0,10 EMA / Kalman')
for init in [0,10]:
    for gate in ['ema','kalman']:
        print(init,gate,json.dumps(brief(k(init=init,gate=gate))),json.dumps(brief(k(init=init,gate=gate,fee=.001,strict=.0005))))
print('COMPLETE')

