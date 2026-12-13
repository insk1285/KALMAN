"""Offline integrity of G147-G150 evidence."""
from pathlib import Path
import csv,json,hashlib,math
R=Path(__file__).resolve().parent
def read(p):return p.read_text(encoding='utf-8-sig')
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
for x in json.loads(read(R/'docs/g147_manifest.json')):
    assert hashlib.sha256(read(R/x['file']).encode()).hexdigest()==x['text_sha256']
q=json.loads(read(R/'evidence/grid_g147_capture_summary.json'));assert q['actual_orders']==0 and q['scored_hours_total']==0 and q['markets']==17
g=json.loads(read(R/'evidence/grid_g148_gap_evidence.json'));assert g['actual_orders']==0 and g['original_data_unchanged']
assert len(g['results'])==1 and g['results'][0]['classification']=='consistent_with_provider_no_trade_hour' and g['results'][0]['neighbor_checks_pass']==4
d=json.loads(read(R/'evidence/grid_g149_depth_summary.json'));assert d['actual_orders']==0 and d['account_unchanged'] and len(d['scenarios'])==9
assert d['valid_market_snapshots']+len(d['excluded_snapshots'])==d['markets']*d['snapshot_rounds']
for x in d['scenarios']:
    assert x['market_snapshots']==d['valid_market_snapshots'] and 0<=x['all_lots_filled']<=x['market_snapshots'] and 0<=x['aggregate_fill_pct']<=100+1e-8
a=rows(R/'evidence/grid_g150_funding_sensitivity.csv');refs={(x['period'],x['rule']):x for x in rows(R/'evidence/grid_g137_comparison_results.csv') if x['scenario']=='all'}
assert len(a)==len(refs)==10 and {(x['period'],x['rule']) for x in a}==set(refs)
for x in a:
    assert x['baseline_match']=='True' and abs(float(x['trading_profit'])-float(refs[x['period'],x['rule']]['profit_krw']))<1e-5
    assert 0<=float(x['minimum_historical_exchange_cash'])<=float(x['rounded_historical_exchange_cash'])<=float(x['common_historical_exchange_cash'])<=7200000
    assert float(x['common_historical_exchange_cash'])+float(x['external_cash_krw'])==7200000
    vals=[int(x['blocked_bars_at_'+str(n)]) for n in (1000000,2000000,3000000,4000000,5000000,6000000,7200000)]
    assert vals==sorted(vals,reverse=True) and vals[-1]==0
    days=450 if x['period']=='full450' else 180
    for rate in (2,3,4):
        y=math.expm1(math.log1p(rate/100)*days/365)
        assert abs(float(x[f'external_interest_{rate}pct'])-float(x['external_cash_krw'])*y)<1e-6
        assert abs(float(x[f'combined_excess_{rate}pct'])-(float(x['trading_profit'])-float(x['common_historical_exchange_cash'])*y))<1e-6
print('G147_EVIDENCE_PASS',len(a),'matched replays',d['valid_market_snapshots'],'valid books')

