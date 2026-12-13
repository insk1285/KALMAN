import csv,os,statistics as st
from pathlib import Path
from collections import defaultdict
d=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
files=['grid_regime_v2_seen_results.csv','grid_regime_v2_unseen_results.csv','grid_regime_v2_portfolio_results.csv','grid_profit_cleanup_results.csv','grid_pair_v2_all_results.csv','grid_recovery_results.csv','grid_multi_coin_results.csv']
for fn in files:
    with (d/fn).open() as f:r=list(csv.DictReader(f))
    for x in r:x['ret']=float(x['ret']);x['mdd']=float(x['mdd'])
    print('FILE',fn,len(r),'positive',sum(x['ret']>0 for x in r))
    for period in sorted({x['period'] for x in r}):
        v=[x for x in r if x['period']==period]
        best=max(v,key=lambda x:x['ret'])
        print(period,'positive',sum(x['ret']>0 for x in v),'/',len(v),'best', {k:best[k] for k in ['coin','rule','plan','mode','gap','age','drop','init_pct','adds','fee','ret','mdd','nav'] if k in best})
    if fn=='grid_regime_v2_unseen_results.csv':
        for fee in ['0.0005','0.001']:
            for rule in ['fixed160_b6_none','up160_b6_none','both48_b6_none']:
                v=[x for x in r if x['fee']==fee and x['rule']==rule]
                print('OOS_DETAIL',rule,fee,'N',len(v),'POS',sum(x['ret']>0 for x in v),'MEAN',round(st.mean(x['ret'] for x in v),5),'WORST',min(x['ret'] for x in v),'MAX',max(x['ret'] for x in v))
                for p in sorted({x['period'] for x in v}):
                    z=[x for x in v if x['period']==p]
                    print('OOS_PERIOD',p,round(st.mean(x['ret'] for x in z),5),[(x['coin'],round(x['ret'],4)) for x in z])
    if fn=='grid_regime_v2_seen_results.csv':
        for rule in ['fixed160_b6_none','up160_b6_none','both48_b6_none','both24_b1_rebound','both24_b6_kalman']:
            v=[x for x in r if x['rule']==rule and x['period']=='full450']
            print('450_DETAIL',rule,[(x['coin'],round(x['ret'],4),round(x['mdd'],4)) for x in v])

