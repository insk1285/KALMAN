"""G148: public candle gap evidence across three granularities. No state writes."""
import csv,json,math,time
from datetime import datetime,timedelta,timezone
import grid_g144_recovery as q
R=q.R;H=q.H
class Read:
    def __init__(self):self.api=q.f.Public()
    def page(self,market,unit,end):
        assert unit in (1,5,60)
        for j in range(4):
            time.sleep(max(0,self.api.last+.22-time.monotonic()));self.api.last=time.monotonic()
            r=self.api.s.get(f'https://api.upbit.com/v1/candles/minutes/{unit}',params={'market':market,'count':200,'to':end.isoformat()+'Z'},timeout=12)
            if r.status_code in (429,500,502,503,504):time.sleep(j+1);continue
            r.raise_for_status();a=r.json()
            assert isinstance(a,list) and len(a)<=200
            out={}
            for x in a:
                t=datetime.fromisoformat(x['candle_date_time_utc'])
                assert x['unit']==unit and x['market']==market and t<end and not t.second and t.minute%unit==0 and t not in out
                z=tuple(float(x[k]) for k in ('opening_price','high_price','low_price','trade_price','candle_acc_trade_volume'))
                assert all(map(math.isfinite,z)) and 0<z[2]<=min(z[0],z[3])<=max(z[0],z[3])<=z[1] and z[4]>0
                out[t]=z
            return out
        raise RuntimeError('Public API unavailable')
def verdict(counts,coverage,consistent):
    if not coverage or not consistent:return 'inconclusive_coverage_or_conflict'
    if counts[60]>0:return 'hour_exists_on_provider'
    if counts[1] or counts[5]:return 'hour_missing_but_finer_trades_observed'
    return 'consistent_with_provider_no_trade_hour'
def diagnose(api,c,t):
    # Both neighboring hours included. 180 possible 1m candles, below 200 limit.
    # A response must extend to/before the beginning; absence alone is not evidence.
    end=t+2*H;start=t-H;data={u:api.page('KRW-'+c,u,end) for u in (1,5,60)}
    counts={u:sum(t<=k<t+H for k in a) for u,a in data.items()}
    coverage=all(a and min(a)<=start for a in data.values())
    controls=[]
    for h in (t-H,t+H):
        coarse=data[60].get(h)
        if not coarse:controls.append(False);continue
        for u in (1,5):
            a=[v for k,v in sorted(data[u].items()) if h<=k<h+H]
            if not a:controls.append(False);continue
            z=(a[0][0],max(x[1] for x in a),min(x[2] for x in a),a[-1][3],sum(x[4] for x in a))
            controls.append(all(math.isclose(i,j,rel_tol=1e-7,abs_tol=1e-7) for i,j in zip(z,coarse)))
    consistent=bool(controls) and all(controls)
    return dict(coin=c,gap_start_utc=t.isoformat()+'Z',counts={str(u):v for u,v in counts.items()},coverage=coverage,neighbor_aggregation_checks=len(controls),neighbor_checks_pass=sum(controls),classification=verdict(counts,coverage,consistent),note='Provider-consistent evidence, not independent proof of no trades; do not change frozen G137.1 or fill missing candles.')
def tests():
    assert verdict({60:0,1:0,5:0},True,True)=='consistent_with_provider_no_trade_hour'
    assert verdict({60:0,1:1,5:1},True,True)=='hour_missing_but_finer_trades_observed'
    assert verdict({60:1,1:60,5:12},True,True)=='hour_exists_on_provider'
    assert verdict({60:0,1:0,5:0},False,True)=='inconclusive_coverage_or_conflict'
    assert verdict({60:0,1:0,5:0},True,False)=='inconclusive_coverage_or_conflict'
    print('G148_CLASSIFICATION_TEST_PASS 5/5',flush=True)
if __name__=='__main__':
    tests()
    a=q.f.cross.read(R/'DOT_g138_hourly.csv');end=a[-1][0]+H;start=end-451*H
    existing={z[0] for z in a};gaps=[t for t in q.f.expected(start,end) if t not in existing]
    assert gaps
    results=[diagnose(Read(),'DOT',t) for t in gaps[:5]]
    report=dict(actual_orders=0,original_data_unchanged=True,results=results)
    q.f.paper.atomic(R/'grid_g148_gap_evidence.json',report)
    print('G148_GAP',json.dumps(report),flush=True)
