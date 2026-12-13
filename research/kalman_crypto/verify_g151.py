"""Offline evidence validation for G151–G154."""
from pathlib import Path
from collections import defaultdict
import csv,json,hashlib,math
R=Path(__file__).resolve().parent
def read(p):return p.read_text(encoding='utf-8-sig')
def rows(n):
    with (R/'evidence'/n).open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))
for x in json.loads(read(R/'docs/g151_manifest.json')):
    assert hashlib.sha256(read(R/x['file']).encode()).hexdigest()==x['text_sha256']
p=json.loads(read(R/'evidence/grid_g151_coverage.json'));q=json.loads(read(R/'evidence/grid_g152_context_depth.json'))
assert p['actual_orders']==q['actual_orders']==0 and q['account_unchanged']
assert p['scored_hours']==p['expected_completed_hours']==0 and p['coverage_pct'] is None and not p['review_ready']
assert q['valid_observations']+sum(q['excluded'].values())==q['markets']*q['rounds'] and q['systemic_observations']==0
assert all(0<=x['all_lots_filled']<=x['observations'] and 0<=x['aggregate_fill_pct']<=100+1e-8 for x in q['scenarios'])
a=rows('grid_g153_buffer_results.csv');b=rows('grid_g154_episode_results.csv');c=rows('grid_g154_paired_sensitivity.csv')
assert len(a)==24 and len(b)==168 and len(c)==18
ref={(x['period'],x['rule']):x for x in rows('grid_g137_comparison_results.csv') if x['scenario']=='all'}
key=lambda x:(x['period'],x['rule'],x['scenario'])
assert len({key(x) for x in a})==24
ev=defaultdict(float)
for x in b:ev[key(x)]+=float(x['pnl_krw'])
for x in a:
    f=float(x['exchange_cash_krw']);profit=float(x['profit_krw']);r=ref[x['period'],x['rule']]
    assert abs(profit-ev[key(x)])<1e-4
    assert abs(float(x['ret_total_pct'])-100*profit/7200000)<1e-8
    assert abs(float(x['ret_exchange_pct'])-100*profit/f)<1e-8
    assert float(x['mdd_exchange_pct'])<=float(x['mdd_total_pct'])+1e-9
    if x['scenario']!='zero_600k':
        assert x['same_ledger_as_baseline']=='True' and int(x['cash_blocked_bars'])==0 and abs(profit-float(r['profit_krw']))<1e-4
    else:
        assert x['same_ledger_as_baseline']=='False' and int(x['cash_blocked_bars'])>0 and profit<float(r['profit_krw'])
    days=450 if x['period']=='full450' else 180
    for n in (2,3,4):
        assert abs(float(x[f'combined_excess_{n}pct_krw'])-(profit-f*math.expm1(math.log1p(n/100)*days/365)))<1e-6
lookup={key(x):x for x in a}
for x in c:
    z=lookup[key(x)]
    assert int(x['improved'])+int(x['worsened'])+int(x['unchanged'])==int(x['paired_episodes'])
    assert abs(float(x['delta_krw'])-float(z['delta_vs_baseline_krw']))<1e-4
    assert float(x['leave_one_contribution_out_min'])<=float(x['leave_one_contribution_out_max'])
print('G151_EVIDENCE_PASS 24 replays; 18 paired comparisons; 76 valid snapshots')

