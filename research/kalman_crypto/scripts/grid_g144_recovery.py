"""G144: bounded paginated public candle recovery and OS writer lock.
The G137.1 frozen decision engine and protocol remain unchanged."""
import argparse,csv,json,math,os,sys,subprocess,tempfile
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime,timedelta,timezone
import grid_g138_forward as f
R=f.R;H=f.H
class Busy(RuntimeError):pass
@contextmanager
def writer_lock(path):
    path=Path(path)
    with path.open('a+b') as fp:
        fp.seek(0,2)
        if fp.tell()==0:fp.write(b'0');fp.flush()
        fp.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(fp.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(fp.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as e:raise Busy('Another writer holds this workspace lock') from e
        try:yield
        finally:
            fp.seek(0)
            if os.name=='nt':msvcrt.locking(fp.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(fp.fileno(),fcntl.LOCK_UN)
def same(a,b):
    return all(math.isclose(x,y,rel_tol=1e-8,abs_tol=1e-7) for x,y in zip(a[1:],b[1:]))
def decode(a,market,cursor):
    if not isinstance(a,list) or len(a)>200:raise ValueError('Invalid page length')
    z={}
    for x in a:
        if x['market']!=market or x['unit']!=60:raise ValueError('Wrong market or interval')
        t=datetime.fromisoformat(x['candle_date_time_utc'])
        if t.tzinfo is not None:t=t.astimezone(timezone.utc).replace(tzinfo=None)
        if t>=cursor or t.minute or t.second or t.microsecond or t in z:raise ValueError('Invalid exclusive cursor or duplicate candle')
        o,h,l,p,v=[float(x[k]) for k in ('opening_price','high_price','low_price','trade_price','candle_acc_trade_volume')]
        if not all(map(math.isfinite,(o,h,l,p,v))) or not (0<l<=min(o,p)<=max(o,p)<=h and v>0):raise ValueError('Invalid OHLCV')
        z[t]=(t,o,h,l,p,v)
    return z
def recover(api,market,prior,start,end,max_pages=20):
    if not prior:raise ValueError('Missing verified historical prefix')
    d={z[0]:z for z in prior}
    if len(d)!=len(prior) or max(d)>=end:raise ValueError('Duplicate or future local candle')
    need=[t for t in f.expected(start,end) if t not in d]
    floor=min([max(min(d),max(d)-24*H)]+need)
    cursor=end;pages=overlap=added=0
    while cursor>floor:
        if pages>=max_pages:raise ValueError('Page budget exhausted: no state advance')
        raw=api.get('candles/minutes/60',{'market':market,'count':200,'to':cursor.isoformat()+'Z'})
        page=decode(raw,market,cursor);pages+=1
        if not page:raise ValueError('Empty page before coverage boundary')
        for t,z in page.items():
            if t in d:
                if not same(z,d[t]):raise ValueError('Historical overlap conflict')
                overlap+=1
            elif start<=t<end:d[t]=z;added+=1
        nxt=min(page)
        if nxt>=cursor:raise ValueError('Pagination failed to advance')
        cursor=nxt
    missing=[t for t in f.expected(start,end) if t not in d]
    if missing:raise ValueError(f'{market}: {len(missing)} missing hours; no filling or scoring')
    if not overlap:raise ValueError('No overlap with existing verified candles')
    return d,dict(pages=pages,overlap=overlap,added=added)
def capture(max_pages=20):
    cfg,m=f.protocol();path=R/'g138_paper_bundle.json'
    with writer_lock(R/'g138_paper_writer.lock'):
        a,source=f.load(path,cfg,m)
        now=datetime.now(timezone.utc);end=now.replace(minute=0,second=0,microsecond=0,tzinfo=None)
        start=f.naive(cfg['historical_cutoff_utc'])
        files={c:'g138_hourly' for c in cfg['coins']};hist={};stats={};api=f.Public()
        for c in cfg['coins']:
            p=R/f'{c}_{files[c]}.csv';orig=p if p.exists() else R/f'{c}_{f.v.fn(c)}.csv'
            hist[c],stats[c]=recover(api,'KRW-'+c,f.cross.read(orig),start,end,max_pages)
        f.complete(hist,f.expected(start,end),cfg['coins'])
        # All assets validated before publishing any candle files. Re-running after
        # interruption is safe because each file is atomically replaced and rechecked.
        for c,d in hist.items():
            p=R/f'{c}_{files[c]}.csv';tmp=p.with_suffix('.tmp')
            with tmp.open('w',encoding='utf8',newline='') as fp:
                w=csv.writer(fp,lineterminator='\n');w.writerow(['time','open','high','low','close','volume']);w.writerows([t.isoformat(),*d[t][1:]] for t in sorted(d))
                fp.flush();os.fsync(fp.fileno())
            tmp.replace(p)
        n=f.advance(cfg,m,a,path,files,end)
        b,_=f.load(path,cfg,m);assert all(b[k].summary()==a[k].summary() for k in a)
        result=dict(paper_only=True,actual_orders=0,protocol=f.digest(cfg),asof_utc=now.isoformat(),capture_end_exclusive_utc=end.isoformat()+'Z',prospective_start_utc=cfg['prospective_start_utc'],markets=len(stats),pages=sum(x['pages'] for x in stats.values()),overlap_verified=sum(x['overlap'] for x in stats.values()),new_hourly_rows=sum(x['added'] for x in stats.values()),scored_common_hours_added=n,scored_hours_total=next(iter(b.values())).bars,restored_from=source,accounts={k:{x:s.summary()[x] for x in ('bars','liq_ret','mdd','buys','cycles','ledger_n')} for k,s in b.items()},note='Manual bounded capture, no automatic run, no actual orders. Missing/no-trade hours halt all accounts. No strategy change.')
        f.paper.atomic(R/'grid_g143_capture_summary.json',result);print('G143_CAPTURE',json.dumps(result),flush=True)
        return result
def tests():
    t=datetime(2025,1,1);allrows=[(t+i*H,100.,102.,98.,101.,10.) for i in range(461)]
    class Mock:
        def __init__(self,rs):self.rs=rs;self.calls=0
        def get(self,path,params):
            assert path=='candles/minutes/60' and params['count']==200
            self.calls+=1;cursor=datetime.fromisoformat(params['to'].rstrip('Z'))
            return [dict(market=params['market'],unit=60,candle_date_time_utc=z[0].isoformat(),opening_price=z[1],high_price=z[2],low_price=z[3],trade_price=z[4],candle_acc_trade_volume=z[5]) for z in reversed([z for z in self.rs if z[0]<cursor][-200:])]
    # 451 missing hours require three API pages, including overlap with 10 old candles.
    api=Mock(allrows);d,z=recover(api,'KRW-TEST',allrows[:10],t+10*H,t+461*H)
    assert len(d)==461 and z==dict(pages=3,overlap=10,added=451),z
    # Interior gap in otherwise-complete local file must be filled too.
    old=allrows[:35]+allrows[36:];d,z=recover(Mock(allrows),'KRW-TEST',old,t+10*H,t+461*H)
    assert len(d)==461 and z['added']==1 and z['pages']==3
    bad=list(allrows);bad[9]=(bad[9][0],100.,103.,98.,101.,10.)
    for label,api,limit in [('gap',Mock(allrows[:50]+allrows[51:]),20),('conflict',Mock(bad),20),('limit',Mock(allrows),2)]:
        try:recover(api,'KRW-TEST',allrows[:10],t+10*H,t+461*H,limit)
        except ValueError:pass
        else:raise AssertionError(label+' accepted')
    with tempfile.TemporaryDirectory(dir=R) as td:
        p=Path(td)/'writer.lock'
        with writer_lock(p):
            a=subprocess.run([sys.executable,__file__,'--lock-probe',str(p)],capture_output=True,timeout=15)
            assert a.returncode==17,(a.returncode,a.stderr)
        a=subprocess.run([sys.executable,__file__,'--lock-probe',str(p)],capture_output=True,timeout=15)
        assert a.returncode==0,(a.returncode,a.stderr)
        # Abrupt termination of our own test child must release the OS lock.
        a=subprocess.run([sys.executable,__file__,'--lock-crash-probe',str(p)],capture_output=True,timeout=15)
        assert a.returncode==19,(a.returncode,a.stderr)
        with writer_lock(p):pass
    print('G144_TEST_PASS pagination_451h,interior_gap,missing_rejected,conflict_rejected,budget_rejected,process_lock,released,crash_release',flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--test',action='store_true');p.add_argument('--capture',action='store_true');p.add_argument('--max-pages',type=int,default=20);p.add_argument('--lock-probe',type=Path);p.add_argument('--lock-crash-probe',type=Path);a=p.parse_args()
    if a.lock_crash_probe:
        with writer_lock(a.lock_crash_probe):os._exit(19)
    elif a.lock_probe:
        try:
            with writer_lock(a.lock_probe):pass
        except Busy:sys.exit(17)
    elif a.test:tests()
    elif a.capture:
        if not 1<=a.max_pages<=20:raise ValueError('Max pages must be 1-20')
        capture(a.max_pages)
    else:p.error('Specify --test or --capture')
