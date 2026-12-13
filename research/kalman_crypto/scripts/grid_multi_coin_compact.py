import csv,statistics as st
from pathlib import Path
from collections import defaultdict
import os
d=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
with (d/'grid_multi_coin_results.csv').open() as f:r=list(csv.DictReader(f))
for x in r:
    for k in ['nav','ret','mdd','realized','unrealized','grid','fees','cycles','batches','avg_inventory','clean_count','clean_loss','paired','recovered','allocated_batches']:x[k]=float(x[k])
print('N',len(r),'UNIQUE',len({(x['period'],x['rule'],x['plan']) for x in r}),'PNL_ERR',max(abs(x['nav']-7200000-x['realized']-x['unrealized']) for x in r))
groups=defaultdict(list)
for x in r:
    plan=x['plan'];key='single_'+plan.split('_',2)[2] if plan.startswith('single_') else plan
    groups[x['period'],x['rule'],key].append(x)
plans=['single_1','single_drop4','single_drop6','single_start4','single_start6','single_staged4','single_staged6','diverse4_start','diverse5_start','diverse6_start','diverse4_staged','diverse5_staged','diverse6_staged']
ps=['2024Q4','2025Q1','hist_A','hist_B','dev150','full180','recent30_5m','full450']
rules=['grid_0.0_7_0.05','pair_0.0_7_0.05','pair_0.5_7_0.05']
def avg(p,r,k,f):return st.mean(x[f] for x in groups[p,r,k])
for rule in rules:
    print('RULE',rule)
    print('columns ret:',ps,'MDD:', ['full180','recent30_5m','full450'],'450 details grid,real,unreal,batches,inv,clean_count,clean_loss,cycles')
    for plan in plans:
        print(plan,[round(avg(p,rule,plan,'ret'),3) for p in ps],[round(avg(p,rule,plan,'mdd'),3) for p in ['full180','recent30_5m','full450']],[round(avg('full450',rule,plan,k),2) for k in ['grid','realized','unrealized','batches','avg_inventory','clean_count','clean_loss','cycles']])
    print('MATCHED DIVERSIFICATION')
    for plan,single in [('diverse4_start','single_start4'),('diverse6_start','single_start6'),('diverse4_staged','single_staged4'),('diverse6_staged','single_staged6')]:
        blocks=['2024Q4','2025Q1','hist_A','hist_B','dev150','recent30_5m']
        ds=[avg(p,rule,plan,'ret')-avg(p,rule,single,'ret') for p in blocks]
        risk=[avg(p,rule,plan,'mdd')-avg(p,rule,single,'mdd') for p in blocks]
        print(plan,'win',sum(x>1e-9 for x in ds),'avg_delta',round(st.mean(ds),4),'MDD_improve',sum(x>1e-9 for x in risk),'avg_MDD_delta',round(st.mean(risk),4),'full450_delta',round(avg('full450',rule,plan,'ret')-avg('full450',rule,single,'ret'),4))
print('END')

