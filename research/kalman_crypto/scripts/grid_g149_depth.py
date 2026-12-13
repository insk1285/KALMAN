"""G149 public depth stress diagnostic. Isolated hypothetical lots; no exchange orders."""
import json,math,time,hashlib
from datetime import datetime,timezone
from collections import defaultdict
import grid_g144_recovery as q
R=q.R
def sweep(levels,notionals,fraction,slip_limit=.005,fee=.001):
    # All lots in one scenario share depth. Different scenarios are independent.
    # Quantity is based on first bid, not future data. Depth haircut is hypothetical.
    assert levels and 0<fraction<=1 and 0<=slip_limit<1
    best=levels[0][0];assert best>0
    assert all(p>0 and v>=0 and math.isfinite(p) and math.isfinite(v) for p,v in levels)
    assert all(levels[i][0]>levels[i+1][0] for i in range(len(levels)-1))
    available=[[p,v*fraction] for p,v in levels];fills=[];requested=0.;totalq=0.;totalgross=0.;full=0;partial=0;none=0
    for n in notionals:
        assert n>=5000
        qty=n/best;remaining=qty;gross=0.;requested+=qty
        for level in available:
            px,v=level
            if px<best*(1-slip_limit) or remaining<=1e-14:break
            take=min(v,remaining);level[1]-=take;remaining-=take;gross+=px*take
        filled=qty-remaining;totalq+=filled;totalgross+=gross
        if remaining<=max(1e-12,qty*1e-9):full+=1
        elif filled>1e-12:partial+=1
        else:none+=1
    assert full+partial+none==len(notionals)
    assert totalq<=requested+1e-9
    assert totalq<=sum(v*fraction for p,v in levels if p>=best*(1-slip_limit))+1e-8
    slip=10000*(1-totalgross/(totalq*best)) if totalq else None
    return dict(lots=len(notionals),full_lots=full,partial_lots=partial,unfilled_lots=none,requested_krw=sum(notionals),filled_krw_at_best=totalq*best,fill_fraction=totalq/requested,slippage_bps=slip,net_proceeds=totalgross*(1-fee))
def tests():
    z=sweep([(100.,100.),(99.8,100.)],[6000,6000,6000],.5)
    assert z['full_lots']==1 and z['partial_lots']==1 and z['unfilled_lots']==1
    assert abs(z['filled_krw_at_best']-10000)<1e-8
    assert abs(z['net_proceeds']-(50*100+50*99.8)*.999)<1e-8
    z=sweep([(100.,1.),(99.,10000.)],[6000],1.)
    assert z['partial_lots']==1 and abs(z['filled_krw_at_best']-100)<1e-8
    print('G149_SHARED_DEPTH_TEST_PASS',flush=True)
def capture():
    cfg,m=q.f.protocol();api=q.f.Public();rows=[];excluded=[];start=datetime.now(timezone.utc)
    # No writes to the frozen account. The fingerprint is checked before/after.
    checkpoint=R/'g138_paper_bundle.json';before=hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    for snap in range(3):
        t0=time.time()*1000;books=api.books();t1=time.time()*1000
        for market,z in books.items():
            # REST timestamp is request-time metadata, not order queue freshness.
            stamp=int(z['timestamp'])
            if stamp<t0-5000 or stamp>t1+1000:
                excluded.append(dict(snapshot=snap,coin=market[4:],reason='request_timestamp_outside_window'));continue
            levels=[(float(u['bid_price']),float(u['bid_size'])) for u in z['orderbook_units']]
            if not levels or levels[0][0]<=0:raise ValueError('invalid bid depth')
            for name,lots in [('6k',[6000]),('12k',[12000]),('144k_shared',[12000]*12)]:
                for fraction in (1.,.1,.01):
                    v=sweep(levels,lots,fraction)
                    rows.append(dict(snapshot=snap,coin=market[4:],scenario=name,visible_depth_fraction=fraction,**v))
        time.sleep(.5)
    assert hashlib.sha256(checkpoint.read_bytes()).hexdigest()==before
    agg=[]
    for name in ('6k','12k','144k_shared'):
        for fraction in (1.,.1,.01):
            a=[x for x in rows if x['scenario']==name and x['visible_depth_fraction']==fraction]
            if not a:continue
            valid=[x['slippage_bps'] for x in a if x['slippage_bps'] is not None]
            agg.append(dict(scenario=name,visible_depth_fraction=fraction,market_snapshots=len(a),all_lots_filled=sum(x['full_lots']==x['lots'] for x in a),full_lots=sum(x['full_lots'] for x in a),partial_lots=sum(x['partial_lots'] for x in a),unfilled_lots=sum(x['unfilled_lots'] for x in a),aggregate_fill_pct=100*sum(x['filled_krw_at_best'] for x in a)/sum(x['requested_krw'] for x in a),max_slippage_bps=max(valid) if valid else None))
    report=dict(paper_only=True,actual_orders=0,asof_utc=start.isoformat(),snapshot_rounds=3,markets=len(cfg['coins']),valid_market_snapshots=len({(x['snapshot'],x['coin']) for x in rows}),excluded_snapshots=excluded,scenarios=agg,account_unchanged=True,assumptions='Independent sell sweeps per scenario; shared visible bid depth among lots; 50bp price floor; 0.1% fee; 100/10/1% available depth scenarios; no queue priority, future price or guarantee of fills. Partial fills can be below the minimum as submitted orders exceed 5000 KRW. Snapshot time is not liquidity persistence.')
    q.f.paper.atomic(R/'grid_g149_depth_summary.json',report)
    print('G149_DEPTH',json.dumps(report),flush=True)
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--test',action='store_true');p.add_argument('--capture',action='store_true');a=p.parse_args()
    tests()
    if a.capture:capture()
    elif not a.test:p.error('Specify --test or --capture')
