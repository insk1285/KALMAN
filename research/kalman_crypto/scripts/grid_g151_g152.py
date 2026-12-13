"""G151/G152: bounded manual coverage and shock-labelled public depth observation.
No orders, no altered frozen decisions or writes to the account."""
import argparse,json,time,hashlib,math
from datetime import datetime,timezone,timedelta
from collections import Counter
import grid_g144_recovery as q
import grid_g149_depth as depth
R=q.R;H=q.H
def context_label(context,ts):
    row=context[1].get(ts)
    if row is None:return dict(label='unavailable',available_coins=0)
    b24,b3,m24,m3,n=row
    return dict(label='systemic_active' if max(b24,b3)>=.6 else 'not_systemic',available_coins=n,breadth24=b24,breadth3=b3,median_log_ret24=m24,median_log_ret3=m3)
def tests():
    t=datetime(2025,1,1)
    assert context_label(({},{}),t)['label']=='unavailable'
    assert context_label(({},{t:(.6,.1,-.05,-.01,17)}),t)['label']=='systemic_active'
    assert context_label(({},{t:(.59,.2,-.02,-.01,17)}),t)['label']=='not_systemic'
    print('G152_CONTEXT_TEST_PASS 3/3',flush=True)
def main():
    cfg,m=q.f.protocol()
    checkpoint=R/'g138_paper_bundle.json'
    # Read and verify with the same writer lock as the capture process.
    with q.writer_lock(R/'g138_paper_writer.lock'):
        a,src=q.f.load(checkpoint,cfg,m)
        before=hashlib.sha256(checkpoint.read_bytes()).hexdigest()
        capture=json.loads((R/'grid_g143_capture_summary.json').read_text())
        assert capture['protocol']==q.f.digest(cfg)
        assert all(b.bars==capture['scored_hours_total'] for b in a.values())
        start=q.f.naive(cfg['prospective_start_utc'])
        end=q.f.naive(capture['capture_end_exclusive_utc'])
        expected=len(q.f.expected(start,end))
        files={c:'g138_hourly' for c in cfg['coins']}
        ctx=q.f.gx.context_files(files,cfg['coins']);phase=q.f.ph.phase(ctx)
        account={}
        for k,b in a.items():
            eps=set()
            for e in b.ledger:
                if e['side']=='buy':
                    ep=phase[datetime.fromisoformat(e['entry'])][.6][1]
                    assert ep is not None;eps.add(ep)
            account[k]=dict(bars=b.bars,buys=b.summary()['buys'],closed_orders=sum(e['side']=='sell' for e in b.ledger),traded_episodes=len(eps),ret_pct=b.summary()['liq_ret'])
        gate=cfg['minimum_review_criteria']
        ready=expected>=24*gate['calendar_days'] and capture['scored_hours_total']==expected and all(x['traded_episodes']>=gate['traded_episodes'] and x['closed_orders']>=gate['closed_orders'] for x in account.values())
        report=dict(actual_orders=0,paper_only=True,protocol=q.f.digest(cfg),capture_asof_utc=capture['asof_utc'],prospective_start_utc=cfg['prospective_start_utc'],capture_end_exclusive_utc=capture['capture_end_exclusive_utc'],expected_completed_hours=expected,scored_hours=capture['scored_hours_total'],new_hourly_rows=capture['new_hourly_rows'],overlap_verified=capture['overlap_verified'],coverage_pct=100*capture['scored_hours_total']/expected if expected else None,accounts=account,review_ready=ready,note='No performance ranking before minimum preregistered review criteria. A zero denominator is not 100% coverage.')
        if expected:assert 0<=capture['scored_hours_total']<=expected
        q.f.paper.atomic(R/'grid_g151_coverage.json',report)
        print('G151',json.dumps(report),flush=True)
        api=q.f.Public();obs=[];excluded=Counter();labels=[]
        for j in range(5):
            now=datetime.now(timezone.utc);t=now.replace(minute=0,second=0,microsecond=0,tzinfo=None)
            label=context_label(ctx,t);labels.append(dict(round=j,context_time_utc=t.isoformat()+'Z',**label))
            t0=time.time()*1000;books=api.books();t1=time.time()*1000
            for market,z in books.items():
                stamp=int(z['timestamp'])
                if stamp<t0-5000 or stamp>t1+1000:
                    excluded['timestamp_window']+=1;continue
                if label['label']=='unavailable':excluded['missing_context']+=1;continue
                levels=[(float(u['bid_price']),float(u['bid_size'])) for u in z['orderbook_units']]
                for frac in (.01,.001):
                    for amount,lots in [('12k',[12000]),('144k_shared',[12000]*12)]:
                        w=depth.sweep(levels,lots,frac)
                        obs.append(dict(round=j,coin=market[4:],label=label['label'],scenario=amount,fraction=frac,**w))
            time.sleep(.4)
        assert hashlib.sha256(checkpoint.read_bytes()).hexdigest()==before
        ag=[]
        for label in ('systemic_active','not_systemic'):
            for amt in ('12k','144k_shared'):
                for frac in (.01,.001):
                    z=[x for x in obs if (x['label'],x['scenario'],x['fraction'])==(label,amt,frac)]
                    if not z:continue
                    slip=[x['slippage_bps'] for x in z if x['slippage_bps'] is not None]
                    ag.append(dict(label=label,scenario=amt,visible_depth_fraction=frac,observations=len(z),all_lots_filled=sum(x['full_lots']==x['lots'] for x in z),aggregate_fill_pct=100*sum(x['filled_krw_at_best'] for x in z)/sum(x['requested_krw'] for x in z),max_slippage_bps=max(slip) if slip else None))
        n=len({(x['round'],x['coin']) for x in obs});assert n+sum(excluded.values())==5*len(cfg['coins'])
        z=dict(actual_orders=0,account_unchanged=True,rounds=5,markets=len(cfg['coins']),valid_observations=n,excluded=dict(excluded),contexts=labels,systemic_observations=len({(x['round'],x['coin']) for x in obs if x['label']=='systemic_active'}),scenarios=ag,note='Snapshot-only. A 0.1% visible depth haircut is hypothetical, not observed shock liquidity. No systemic inference if no systemic snapshots.')
        q.f.paper.atomic(R/'grid_g152_context_depth.json',z)
        print('G152',json.dumps(z),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--test',action='store_true');p.add_argument('--capture',action='store_true');a=p.parse_args()
    tests()
    if a.capture:main()
    elif not a.test:p.error('Choose --test or --capture')
