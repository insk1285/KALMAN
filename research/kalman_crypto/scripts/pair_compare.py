import csv,statistics as s,os
from collections import defaultdict
from pathlib import Path
d=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
with (d/'grid_recovery_results.csv').open() as f:r=list(csv.DictReader(f))
with (d/'grid_pair_existing_results.csv').open() as f:p=list(csv.DictReader(f))
fields=['period','coin','gap','init_pct','adds','age','drop','rcap','fee','strict','mode','gate']
def key(x):return tuple(x[k] for k in fields)
def base(x):return tuple('0' if k=='age' else '0' if k=='drop' else '0.2' if k=='rcap' else x[k] for k in fields)
# Normalize numbers because int/float csv representations can differ.
def nk(x,baseline=False):
    return tuple(x[k] if k in ('period','coin','mode','gate') else (0. if k in ('age','drop') and baseline else .2 if k=='rcap' and baseline else float(x[k])) for k in fields)
idx={nk(x):x for x in r}
blocks=['2024Q4','2025Q1','hist_A','hist_B','dev150','recent30_5m']
for name,rows in [('forced',r),('pair',p)]:
    a=[x for x in rows if float(x['age'])>0]
    ds=[float(x['ret'])-float(idx[nk(x,True)]['ret']) for x in a]
    print(name,'total',len(rows),'nonbase',len(a),'improve',sum(x>1e-8 for x in ds),'worsen',sum(x<-1e-8 for x in ds),'ties',sum(abs(x)<=1e-8 for x in ds),'delta',round(s.mean(ds),4),'pnl_error',max(abs(float(x['nav'])-7200000-float(x['realized'])-float(x['unrealized'])) for x in rows))
    for m in ['fixed','up']:
        for age,drop in [(7,.05),(7,.1),(14,.05),(14,.1)]:
            v=[x for x in a if x['period'] in blocks and x['mode']==m and float(x['gap'])==.01 and float(x['init_pct'])==0 and float(x['adds'])==5 and float(x['age'])==age and float(x['drop'])==drop and float(x['rcap'])==.2 and float(x['fee'])==.0005 and x['gate']=='none']
            z=[float(x['ret'])-float(idx[nk(x,True)]['ret']) for x in v]
            if z:print(name,m,age,drop,'nonoverlap',len(z),'improve',sum(x>1e-8 for x in z),'worsen',sum(x<-1e-8 for x in z),'delta',round(s.mean(z),4))
print('DONE')

