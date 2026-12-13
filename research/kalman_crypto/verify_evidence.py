from pathlib import Path
import csv,hashlib,json,math
R=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    m=json.loads((R/'docs/evidence_manifest.json').read_text(encoding='utf8'))
    for x in m:
        p=R/x['file'];assert sha(p)==x['sha256'],p
        with p.open(encoding='utf-8-sig',newline='') as f:assert sum(1 for _ in csv.DictReader(f))==x['rows'],p
    runs=[]
    for mode,n in [('core',20),('additional',18),('minute',6),('omit',2)]:
        with (R/f'evidence/grid_g131_{mode}_results.csv').open(encoding='utf8',newline='') as f:a=list(csv.DictReader(f))
        assert len(a)==n
        for z in a:
            for k in ('pnl_error','event_error'):
                v=float(z[k]);assert math.isfinite(v) and 0<=v<1e-4,(mode,z['rule'],k,v)
            assert abs(float(z['profit'])-7200000*float(z['liq_ret'])/100)<1e-5
        runs+=a
    a=max((z for z in runs if z['period']=='full450' and not z['rule'].startswith('omit')),key=lambda z:float(z['liq_ret']))
    assert a['rule']=='hold72'
    print('EVIDENCE_PASS',len(m),'FILES',len(runs),'LATEST_RUNS',a['rule'],a['liq_ret'])
if __name__=='__main__':main()
