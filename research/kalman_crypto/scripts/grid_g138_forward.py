"""Manual frozen forward paper runner. No live exchange orders, no scheduling.
All five accounts consume the same completed hourly bars. Tick/quote diagnostics
never write this ledger. A common-bar gap blocks all accounts."""
import argparse,csv,json,hashlib,math,shutil,tempfile,statistics as st
from pathlib import Path
from datetime import datetime,timedelta,timezone
import grid_g130_paper as paper
import grid_g96 as g
import grid_order_v4 as v
import grid_g96_context as gx
import grid_crash_phase as ph
import grid_cross_study as cross
from grid_g105_g106 import Public
R=g.R;H=timedelta(hours=1)
RULES={'target60':.06,'target80':.08,'target120':.12,'target150':.15,'hold72':.12}
def digest(z):return hashlib.sha256(json.dumps(z,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def code_hash(p):return hashlib.sha256(p.read_text(encoding='utf-8-sig').encode()).hexdigest()
def aware(t):return datetime.fromisoformat(t).astimezone(timezone.utc)
def naive(t):return aware(t).replace(tzinfo=None)
def protocol():
    c=json.loads((R/'grid_g137_protocol.json').read_text(encoding='utf8'))
    assert list(RULES)==c['rules'] and c['coins']==v.ALL
    for file,sha in c['dependency_text_sha256'].items():
        if code_hash(R/file)!=sha:raise ValueError('Frozen code differs: '+file)
    m=json.loads((R/'grid_order_v4_frozen.json').read_text(encoding='utf8'))
    if digest(m)!=c['model_canonical_sha256']:raise ValueError('Frozen model differs')
    return c,dict(weights=m['p']['weights'][2],bias=m['p']['bias'][2])
class FrozenBook(g.Book):
    def bar(self,t,h,l,vol,chosen,fee,strict,part,op,prior,rule):
        before=set(self.held)
        # For time-only, suppress target exits. Buys and time exits do not use h.
        result=super().bar(t,0. if rule=='hold72' else h,l,vol,chosen,fee,strict,part,op,prior,'exit72')
        for i in set(self.held)-before:
            b,s,q,d,n,bt=self.held[i]
            self.held[i]=(b,g.rp(b*(1+RULES[rule]),self.old,True),q,d,n,bt)
        return result
paper.TargetBook=FrozenBook
def make(cfg,m):return {r:paper.Paper(cfg['coins'],m,rule=r) for r in cfg['rules']}
def pack(accounts,cfg):
    d={}
    with tempfile.TemporaryDirectory(dir=R) as td:
        for k,a in accounts.items():
            if a.last is None:d[k]=None;continue
            f=Path(td)/f'{k}.json';a.save(f);d[k]=json.loads(f.read_text(encoding='utf8'))
    z=dict(protocol=digest(cfg),accounts=d)
    return dict(payload=z,checksum=digest(z))
def unpack(w,cfg,m):
    z=w['payload']
    if digest(z)!=w['checksum'] or z['protocol']!=digest(cfg) or set(z['accounts'])!=set(cfg['rules']):raise ValueError('Invalid frozen account bundle')
    a=make(cfg,m)
    with tempfile.TemporaryDirectory(dir=R) as td:
        for k,x in z['accounts'].items():
            if x is None:continue
            f=Path(td)/f'{k}.json';paper.atomic(f,x);a[k]=paper.Paper.load(f,m)
            assert a[k].rule==k and a[k].coins==cfg['coins']
    if len({b.last for b in a.values()})!=1:raise ValueError('Accounts at different times')
    return a
def load(path,cfg,m):
    backup=path.with_suffix('.backup.json')
    if not path.exists() and not backup.exists():return make(cfg,m),'empty'
    try:return unpack(json.loads(path.read_text(encoding='utf8')),cfg,m),'primary'
    except (ValueError,KeyError,OSError,AssertionError,TypeError):
        a=unpack(json.loads(backup.read_text(encoding='utf8')),cfg,m)
        paper.atomic(path,pack(a,cfg));return a,'backup'
def save(path,accounts,cfg,m):
    # A single atomic bundle is committed only after all five accounts succeed.
    if path.exists():
        old=json.loads(path.read_text(encoding='utf8'));a=unpack(old,cfg,m)
        assert all(a[k].last is None or accounts[k].last>=a[k].last for k in accounts)
        paper.atomic(path.with_suffix('.backup.json'),old)
    paper.atomic(path,pack(accounts,cfg))
def expected(start,end):
    ts=[]
    while start<end:ts.append(start);start+=H
    return ts
def complete(data,times,coins):
    for t in times:
        for c in coins:
            if t not in data[c]:raise ValueError(f'Common candle gap: {c} {t.isoformat()}')
def merge_capture(cfg,asof):
    files={c:'g138_hourly' for c in cfg['coins']};hist={};api=Public();overlap=added=0
    for c in cfg['coins']:
        path=R/f'{c}_{files[c]}.csv'
        orig=path if path.exists() else R/f'{c}_{v.fn(c)}.csv'
        prior=cross.read(orig);d={z[0]:z for z in prior}
        for row in api.hours('KRW-'+c,asof):
            t=naive(row[0]);z=(t,*map(float,row[1:]))
            if t in d:
                if not all(math.isclose(x,y,rel_tol=1e-8,abs_tol=1e-7) for x,y in zip(z[1:],d[t][1:])):raise ValueError(f'Overlapping candle changed: {c} {t}')
                overlap+=1
            elif t>prior[-1][0]:d[t]=z;added+=1
        hist[c]=d
    # Ensure no newly appended hourly gap across the historical cutoff or scoring horizon.
    end=asof.replace(minute=0,second=0,microsecond=0,tzinfo=None)
    start=naive(cfg['historical_cutoff_utc'])
    complete(hist,expected(start,end),cfg['coins'])
    for c in cfg['coins']:
        p=R/f'{c}_{files[c]}.csv';tmp=p.with_suffix('.tmp')
        with tmp.open('w',newline='',encoding='utf8') as f:
            w=csv.writer(f);w.writerow(['time','open','high','low','close','volume']);w.writerows([t.isoformat(),*hist[c][t][1:]] for t in sorted(hist[c]))
        tmp.replace(p)
    return files,end,overlap,added
def advance(cfg,m,accounts,path,files,end):
    start=naive(cfg['prospective_start_utc']);last=next(iter(accounts.values())).last
    if last is not None:start=max(start,last+H)
    times=expected(start,end)
    if not times:
        if not path.exists():save(path,accounts,cfg,m)
        return 0
    data={c:{z[0]:z for z in v.o.prep(c,(files[c],start,end,False,'frozen_forward',60,files[c]))} for c in cfg['coins']}
    complete(data,times,cfg['coins'])
    context=gx.context_files(files,cfg['coins']);phase=ph.phase(context)
    for t in times:
        if t not in phase:raise ValueError('Missing causal phase context: '+t.isoformat())
        rows={c:data[c][t] for c in cfg['coins']}
        for a in accounts.values():a.step(t,rows,context,phase,{})
        save(path,accounts,cfg,m)
    return len(times)
def tests():
    cfg,m=protocol();a=make(cfg,m)
    t=datetime(2026,1,1);coins=cfg['coins']
    try:complete({c:{} for c in coins},[t],coins)
    except ValueError:pass
    else:raise AssertionError('Gap accepted')
    # Empty identical accounts, then save actual active synthetic holdings to exercise restoration.
    rows={c:(t,100000.,101000.,99000.,100000.,1000.,None) for c in coins}
    for b in a.values():b.step(t,rows,({},{}),{}, {})
    with tempfile.TemporaryDirectory(dir=R) as td:
        p=Path(td)/'bundle.json';save(p,a,cfg,m)
        for b in a.values():
            try:b.step(t,rows,({},{}),{}, {})
            except ValueError:pass
            else:raise AssertionError('Duplicate accepted')
        t2=t+H;rows2={c:(t2,100000.,101000.,99000.,100000.,1000.,None) for c in coins}
        for b in a.values():b.step(t2,rows2,({},{}),{}, {})
        save(p,a,cfg,m);loaded,source=load(p,cfg,m);assert source=='primary'
        assert all(loaded[k].summary()==a[k].summary() for k in a)
        p.write_text('{}',encoding='utf8');loaded,source=load(p,cfg,m)
        assert source=='backup' and all(b.last==t for b in loaded.values())
        for b in loaded.values():b.step(t2,rows2,({},{}),{}, {})
        assert all(loaded[k].summary()==a[k].summary() for k in a)
    # Test the target suppression and matched proportional accounting.
    for rule in RULES:
        b=FrozenBook(100000.,t);i=max(b.idle);p,s=b.idle[i]
        b.bar(t,p*1.5,p*.98,1e6,{i:2},.001,.0015,.0001,p,p,rule)
        assert b.units==2 and b.cycles==0
        target=b.held[i][1]
        b.bar(t+H,target*1.01,p*.95,1e6,{},.001,.0015,.0001,p,p,rule)
        if rule=='hold72':
            assert b.units==2
            b.bar(t+72*H,target*1.01,p*.95,1e6,{},.001,.0015,.0001,p,p,rule)
        assert b.units==0
    print('G141_BUNDLE_GAP_DUPLICATE_BACKUP_PASS',flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument('--test',action='store_true');p.add_argument('--capture',action='store_true')
    x=p.parse_args()
    if x.test:tests();return
    if not x.capture:raise ValueError('Specify --capture for a bounded manual public read')
    cfg,m=protocol();path=R/'g138_paper_bundle.json';accounts,source=load(path,cfg,m)
    now=datetime.now(timezone.utc)
    files,end,overlap,added=merge_capture(cfg,now)
    n=advance(cfg,m,accounts,path,files,end)
    a,_=load(path,cfg,m);assert all(a[k].summary()==accounts[k].summary() for k in a)
    report=dict(paper_only=True,actual_orders=0,protocol=digest(cfg),asof_utc=now.isoformat(),capture_end_exclusive_utc=end.isoformat()+'Z',prospective_start_utc=cfg['prospective_start_utc'],overlap_verified=overlap,new_hourly_rows=added,scored_common_hours_added=n,scored_hours_total=next(iter(a.values())).bars,restored_from=source,accounts={k:{f:b.summary()[f] for f in ('bars','liq_ret','mdd','buys','cycles','ledger_n')} for k,b in a.items()},decision='insufficient prospective sample',note='No live orders; no stream or background operation. Same common completed bars for all strategies. No raw data or state published.')
    paper.atomic(R/'grid_g138_capture_summary.json',report);print('G138_CAPTURE',json.dumps(report),flush=True)
if __name__=='__main__':main()

