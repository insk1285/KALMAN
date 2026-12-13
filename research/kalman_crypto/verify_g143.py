"""G143-G146 evidence integrity, offline."""
import csv,json,hashlib,math
from pathlib import Path
R=Path(__file__).resolve().parent
def read(p):return p.read_text(encoding='utf-8-sig')
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
for x in json.loads(read(R/'docs/g143_manifest.json')):
    assert hashlib.sha256(read(R/x['file']).encode()).hexdigest()==x['text_sha256']
a=rows(R/'evidence/grid_g145_timeout_audit.csv');b=rows(R/'evidence/grid_g146_cash_sensitivity.csv')
ref={(x['period'],x['rule']):x for x in rows(R/'evidence/grid_g137_comparison_results.csv') if x['scenario']=='all'}
assert len(a)==len(b)==len(ref)==10
assert {(x['period'],x['rule']) for x in a}=={(x['period'],x['rule']) for x in b}==set(ref)
for x in a:
    assert x['baseline_match']=='True' and x['over72_orders']==ref[x['period'],x['rule']]['over72_orders']
    assert int(x['over72_orders'])==int(x['over72_closed'])+int(x['over72_still_held'])
    assert int(x['delayed_attempts'])==sum(int(x[k+'_attempts']) for k in ('below_minimum','standalone_volume','shared_volume'))
for x in b:
    assert x['baseline_match']=='True' and abs(float(x['profit_krw'])-float(ref[x['period'],x['rule']]['profit_krw']))<1e-5
    for n in (2,3,4):
        assert math.isclose(float(x[f'combined_excess_{n}pct_krw']),float(x['profit_krw'])+float(x[f'idle_interest_{n}pct_krw'])-float(x[f'cash_only_{n}pct_krw']),abs_tol=1e-7)
        assert float(x[f'reservation_haircut_excess_{n}pct_krw'])<=float(x[f'combined_excess_{n}pct_krw'])+1e-6
q=json.loads(read(R/'evidence/grid_g143_capture_summary.json'));assert q['scored_hours_total']==0 and q['actual_orders']==0 and q['markets']==17
p=json.loads(read(R/'evidence/grid_g144_public_recovery_test.json'));assert p['actual_orders']==0 and len(p['results'])==2 and sum(x['matched_hours'] for x in p['results'])==902
print('G143_EVIDENCE_PASS 10 timeout/capital matches, 902 recovery candles, no prospective scored hours')

