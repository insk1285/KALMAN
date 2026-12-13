"""Check new evidence without any network access."""
import csv,json,hashlib,math
from pathlib import Path
R=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
for x in load(R/'docs/g137_manifest.json'):
    assert hashlib.sha256((R/x['file']).read_text(encoding='utf-8-sig').encode()).hexdigest()==x['text_sha256'],x['file']
with (R/'evidence/grid_g137_comparison_results.csv').open(encoding='utf8',newline='') as f:a=list(csv.DictReader(f))
assert len(a)==24 and len({(x['period'],x['scenario'],x['rule']) for x in a})==24
for x in a:
    assert all(math.isfinite(float(x[k])) and 0<=float(x[k])<1e-4 for k in ('pnl_error','event_error'))
    assert abs(float(x['profit_krw'])-7200000*float(x['liq_ret'])/100)<1e-5
    assert int(x['excluded_events'])=={'omit_top1':1,'omit_top3':3}.get(x['scenario'],0)
assert sum(x['scenario']=='all' for x in a)==10
assert len(load(R/'evidence/grid_g141_regression.json'))==5
assert all(x['active_restart'] and x['matched_historical_replay'] for x in load(R/'evidence/grid_g141_regression.json'))
q=load(R/'evidence/grid_g138_capture_summary.json')
assert q['scored_hours_total']==0 and q['actual_orders']==0 and len(q['accounts'])==5
print('G137_EVIDENCE_PASS 24/24; 5/5 paper regression; no future scored bars')

