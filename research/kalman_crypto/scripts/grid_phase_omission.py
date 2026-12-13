"""Retrospective leave-event-out sensitivity; no fitting or real orders."""
import csv,json
from collections import defaultdict
from datetime import datetime
from concurrent.futures import ProcessPoolExecutor
import grid_crash_phase as ph
import grid_phase_replay as r
R=r.R
original=ph.allow
def selected():
    d=defaultdict(float)
    with (R/'grid_crash_phase_audit.csv').open() as f:
        for z in csv.DictReader(f):
            if z['period']=='full450' and z['profile']=='strict':
                d[z['episode']]+=float(z['pnl'])
    rank=sorted(d,key=d.get,reverse=True)
    return {'omit_top1':[rank[0]],'omit_top3':rank[:3],'omit_loss':[rank[-1]]}
def worker(rule):
    omit=set(selected()[rule])
    def allow(name,t,c,p,l):
        if not original('breadth60',t,c,p,l):return False
        return p[t][.6][1].isoformat() not in omit
    ph.allow=allow
    return r.worker(('full450',6,'strict',[rule]))[0]
if __name__=='__main__':
    ids=selected()
    (R/'grid_phase_omission_protocol.json').write_text(json.dumps(dict(omitted=ids,note='Episodes selected retrospectively from prior profit contributions. No causal deployable rule. Only new entries omitted; all existing exits retained.'),indent=2))
    print('OMIT_IDS',json.dumps(ids),flush=True)
    with ProcessPoolExecutor(max_workers=3) as ex:out=list(ex.map(worker,ids))
    r.g.write('grid_phase_omission_results.csv',out)
    print('COMPLETE_OMISSION',len(out),'PNL',max(z['pnl_error'] for z in out),'EVENT',max(z['event_error'] for z in out),flush=True)

