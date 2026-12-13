import csv,statistics as s,os
from pathlib import Path
from collections import defaultdict
d=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
with (d/'grid_profit_cleanup_results.csv').open() as f:r=list(csv.DictReader(f))
ix={(x['coin'],x['period'],x['rule']):x for x in r}
blocks=['2024Q4','2025Q1','hist_A','hist_B','dev150','recent30_5m']
print('CLEANUP','N',len(r),'unique',len(ix),'pnl',max(abs(float(x['nav'])-7200000-float(x['realized'])-float(x['unrealized'])) for x in r))
for rule in sorted({x['rule'] for x in r}):
    v=[x for x in r if x['rule']==rule and x['period'] in blocks]
    ds=[float(x['ret'])-float(ix[x['coin'],x['period'],'grid_0.0_7_0.05']['ret']) for x in v]
    print(rule,'vs original',sum(z>1e-8 for z in ds),sum(z<-1e-8 for z in ds),sum(abs(z)<=1e-8 for z in ds),round(s.mean(ds),5),'absolute mean',round(s.mean(float(x['ret']) for x in v),4),'positive',sum(float(x['ret'])>0 for x in v))

