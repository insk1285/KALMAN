"""Append bounded public completed candles to a COPY of the historical paper state.
No new exchange orders or account APIs. Refuse inconsistent overlapping candles."""
import csv,json,math
from datetime import datetime,timedelta,timezone
from pathlib import Path
import grid_paper as paper
import grid_order_v4 as v
import grid_g96_context as gx
import grid_crash_phase as ph
import grid_cross_study as g
R=v.R;H=timedelta(hours=1)
def main():
    capture=json.loads((R/'grid_g105_closed_hours.json').read_text(encoding='utf8'))
    m=json.loads((R/'grid_order_v4_frozen.json').read_text())['p'];model=dict(weights=m['weights'][2],bias=m['bias'][2])
    a=paper.Paper.load(R/'grid_paper_checkpoint.json',model);initial=a.summary();start=a.last+H
    files={c:'paper_public_merge_60m' for c in a.coins};merged={};overlap=0;new_count=0
    # Only exact overlapping timestamps with matching OHLCV are accepted.
    for c in a.coins:
        old=g.read(R/f'{c}_{v.fn(c)}.csv');d={z[0]:z for z in old}
        incoming=[(datetime.fromisoformat(x[0]).astimezone(timezone.utc).replace(tzinfo=None),*map(float,x[1:])) for x in capture['candles']['KRW-'+c]]
        for z in incoming:
            if z[0] in d:
                assert all(math.isclose(x,y,rel_tol=1e-8,abs_tol=1e-7) for x,y in zip(z[1:],d[z[0]][1:])),('overlap disagreement',c,z[0])
                overlap+=1
            else:
                if z[0]<start:continue
                d[z[0]]=z;new_count+=1
        merged[c]=[d[t] for t in sorted(d)]
    end=min(z[-1][0]+H for z in merged.values())
    times=[];t=start
    while t<end:times.append(t);t+=H
    assert times,'no newly completed common candle'
    # Strict all-asset coverage in the new interval. Do not forward-fill missing data.
    for c,rows in merged.items():
        ts={z[0] for z in rows};assert all(t in ts for t in times),('missing completed candle',c)
        path=R/f'{c}_{files[c]}.csv';tmp=path.with_suffix('.tmp')
        with tmp.open('w',newline='') as f:
            w=csv.writer(f);w.writerow(['time','open','high','low','close','volume']);w.writerows([z[0].isoformat(),*z[1:]] for z in rows)
        tmp.replace(path)
    ctx=gx.context_files(files,a.coins);phase=ph.phase(ctx);liqs={}
    data={}
    for c in a.coins:
        z=v.o.prep(c,(files[c],start,end,False,'paper_public',60,files[c]))
        data[c]={q[0]:q for q in z};assert all(t in data[c] for t in times)
    for t in times:
        assert t in phase,'stale or missing market context'
        a.step(t,{c:data[c][t] for c in a.coins},ctx,phase,liqs)
    path=R/'grid_paper_public_checkpoint.json';a.save(path);b=paper.Paper.load(path,model);assert b.summary()==a.summary()
    final=a.summary();assert abs(sum(e['cash_delta'] for e in a.ledger)+paper.TOTAL-final['cash'])<1e-4
    report=dict(paper_only=True,source='read-only captured public completed-hour data',overlap_verified=overlap,new_bars_all_assets=new_count,common_timepoints=len(times),start=start.isoformat(),end_exclusive=end.isoformat(),initial=initial,final=final,new_ledger_events=final['ledger_n']-initial['ledger_n'],checkpoint_reload=True,actual_orders=0)
    paper.atomic(R/'grid_paper_public_resume_summary.json',report)
    print('PAPER_PUBLIC_RESUME_PASS',json.dumps(report),flush=True)
if __name__=='__main__':main()

