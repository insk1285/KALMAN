"""72h paper account, verified backup recovery and bounded public-candle resume.
Preserve all old paper files. Public data only, no live order features."""
import csv,json,math,shutil
from datetime import datetime,timedelta,timezone
import grid_paper as p
import grid_g96 as g
import grid_g96_context as gx
import grid_order_v4 as v
import grid_crash_phase as ph
import grid_cross_study as cross
from grid_g105_g106 import Public
R=p.R;H=timedelta(hours=1)
PRIMARY=R/'grid_g112_paper72_primary.json';BACKUP=R/'grid_g112_paper72_backup.json'
def save(a):
    # Move previous verified snapshot to backup, then atomically persist new state.
    if PRIMARY.exists():
        old=p.Paper.load(PRIMARY,a.model)
        assert old.last<=a.last
        tmp=BACKUP.with_suffix('.tmp')
        shutil.copyfile(PRIMARY,tmp);tmp.replace(BACKUP)
    a.save(PRIMARY)
def restore(model):
    try:return p.Paper.load(PRIMARY,model),'primary'
    except (ValueError,OSError,KeyError,TypeError):
        a=p.Paper.load(BACKUP,model)
        tmp=PRIMARY.with_suffix('.tmp');shutil.copyfile(BACKUP,tmp);tmp.replace(PRIMARY)
        return a,'verified_backup'
def model():
    m=json.loads((R/'grid_order_v4_frozen.json').read_text())['p']
    return dict(weights=m['weights'][2],bias=m['bias'][2])
def step(a,data,t,ctx,phase,liq):
    rows={c:data[c][t] for c in a.coins if t in data[c]}
    a.step(t,rows,ctx,phase,liq)
def init():
    data,times,ctx,(phase,liq)=g.prepare('full180');m=model()
    a=p.Paper(g.COINS,m,rule='exit72')
    # Use new dedicated file names. Do not replace any existing state on accidental rerun.
    if PRIMARY.exists() or BACKUP.exists():raise RuntimeError('existing G112 state; refusing destructive bootstrap')
    checkpoint=None;expected=None
    for j,t in enumerate(times):
        step(a,data,t,ctx,phase,liq)
        if checkpoint is None and a.ledger and sum(b.units for b in a.books.values())>0:
            save(a);checkpoint=j;continue
        if checkpoint is not None and j==checkpoint+1:
            save(a);expected=a.summary();continue
        if checkpoint is not None and j==checkpoint+2:
            # Corrupt a dedicated test file, not the operational primary/backup.
            a.save(R/'grid_g112_recovery_reference.json')
            target=a.summary()
            bad=R/'grid_g112_recovery_fault.json';bad.write_text('{"payload":{}}',encoding='utf8')
            try:p.Paper.load(bad,m)
            except (ValueError,KeyError):pass
            else:raise AssertionError('corrupted snapshot accepted')
            b=p.Paper.load(BACKUP,m)
            assert b.last==times[checkpoint]
            for k in [checkpoint+1,checkpoint+2]:step(b,data,times[k],ctx,phase,liq)
            assert b.summary()==target and b.ledger==a.ledger
            a=b;print('BACKUP_REPLAY_PASS',j+1,len(a.ledger),sum(b.units for b in a.books.values()),flush=True)
    assert checkpoint is not None
    save(a);a,source=restore(m)
    ref=next(z for z in csv.DictReader((R/'grid_g101_core_results.csv').open()) if z['period']=='full180' and z['rule']=='exit72')
    z=a.summary();assert abs(z['liq_ret']-float(ref['liq_ret']))<1e-9 and z['cycles']==int(ref['cycles'])
    print('PAPER72_MATCH',json.dumps(z),flush=True)
    return a
def resume(a):
    api=Public();asof=datetime.now(timezone.utc);incoming={c:api.hours('KRW-'+c,asof) for c in a.coins}
    files={c:'g112_public_merge_60m' for c in a.coins};merged={};overlap=0;new=0;start=a.last+H
    for c in a.coins:
        prior=R/f'{c}_{files[c]}.csv'
        old=cross.read(prior if prior.exists() else R/f'{c}_{v.fn(c)}.csv');d={z[0]:z for z in old}
        for row in incoming[c]:
            t=datetime.fromisoformat(row[0]).astimezone(timezone.utc).replace(tzinfo=None);z=(t,*map(float,row[1:]))
            if t in d:
                assert all(math.isclose(x,y,rel_tol=1e-8,abs_tol=1e-7) for x,y in zip(z[1:],d[t][1:])),('overlap conflict',c,t)
                overlap+=1
            elif t>=start:d[t]=z;new+=1
        merged[c]=[d[t] for t in sorted(d)]
    end=min(rows[-1][0]+H for rows in merged.values());times=[];t=start
    while t<end:times.append(t);t+=H
    old=a.summary()
    if times:
        for c,rows in merged.items():
            ts={z[0] for z in rows};assert all(t in ts for t in times),('incomplete common data',c)
            dest=R/f'{c}_{files[c]}.csv';tmp=dest.with_suffix('.tmp')
            with tmp.open('w',newline='') as f:
                w=csv.writer(f);w.writerow(['time','open','high','low','close','volume']);w.writerows([z[0].isoformat(),*z[1:]] for z in rows)
            tmp.replace(dest)
        ctx=gx.context_files(files,a.coins);phase=ph.phase(ctx);data={}
        for c in a.coins:
            data[c]={z[0]:z for z in v.o.prep(c,(files[c],start,end,False,'paper72',60,files[c]))}
            assert all(t in data[c] for t in times)
        for t in times:
            assert t in phase
            step(a,data,t,ctx,phase,{})
            save(a)
    b,source=restore(a.model);assert b.summary()==a.summary() and b.ledger==a.ledger
    final=b.summary();assert abs(sum(x['cash_delta'] for x in b.ledger)+p.TOTAL-final['cash'])<1e-4
    fields=['time','coin','slot','side','units','price','qty','cash_delta','pnl','reason','entry','prob']
    with (R/'grid_g112_paper72_ledger.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(b.ledger)
    cross.write('grid_g112_paper72_equity.csv',b.trace)
    report=dict(paper_only=True,as_of=asof.isoformat(),overlap_verified=overlap,new_asset_rows=new,common_hours=len(times),previous=old,final=final,new_ledger_events=final['ledger_n']-old['ledger_n'],primary_reload=True,backup_replay_test=True,actual_orders=0)
    p.atomic(R/'grid_g112_summary.json',report);print('PAPER72_PUBLIC_RESUME',json.dumps(report),flush=True)
if __name__=='__main__':
    a=init() if not PRIMARY.exists() else restore(model())[0]
    resume(a)

