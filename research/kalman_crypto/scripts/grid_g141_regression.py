"""Regression of frozen future-paper engine against historical comparators."""
import csv,json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import grid_g138_forward as f
import grid_g131 as g
R=g.R
def work(rule):
    cfg,m=f.protocol()
    prep,coins=g.prepare_local('full180');data,times,ctx,(phase,liq)=prep
    a=f.make(cfg,m)[rule];restored=False
    for t in times:
        a.step(t,{c:data[c][t] for c in coins if t in data[c]},ctx,phase,liq)
        if not restored and a.ledger and a.summary()['held_units']>0:
            p=R/f'local_{rule}_regression_checkpoint.json';a.save(p)
            old=a.summary();a=f.paper.Paper.load(p,m);assert a.summary()==old
            restored=True
    z=a.summary()
    with (R/'grid_g137_comparison_results.csv').open(newline='',encoding='utf8') as fp:
        ref=next(x for x in csv.DictReader(fp) if x['period']=='full180' and x['scenario']=='all' and x['rule']==rule)
    assert restored and abs(z['liq_ret']-float(ref['liq_ret']))<1e-9 and z['cycles']==int(ref['cycles']) and z['buys']==int(ref['buys']),(rule,z,ref)
    a0=dict(rule=rule,active_restart=restored,matched_historical_replay=True,bars=z['bars'],buys=z['buys'],cycles=z['cycles'],ret_pct=z['liq_ret'],mdd_pct=z['mdd'])
    print('FROZEN_REGRESSION',json.dumps(a0),flush=True)
    return a0
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=5) as ex:z=list(ex.map(work,list(f.RULES)))
    f.paper.atomic(R/'grid_g141_regression.json',z)
    print('FROZEN_REGRESSION_PASS',len(z),flush=True)

