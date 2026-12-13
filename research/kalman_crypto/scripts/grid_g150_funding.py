"""G150: historical funding feasibility under static external cash separation.
No new strategy parameters or simulated transfers; frozen original decisions replayed."""
import csv,math,statistics as st
from concurrent.futures import ProcessPoolExecutor
import grid_g138_forward as f
import grid_g131 as g
R=f.R
def required(trace,total):
    prior=total;need=0.;peak_reserve=0.;peak_deficit=0.;timeline=[]
    for x in trace:
        # Reservation is at bar start. Cash is after bar execution. Never count
        # same-bar proceeds toward the reservation.
        r=float(x['reserved_cash']);cash=float(x['cash'])
        n=max(0.,total-prior+r,total-cash)
        timeline.append(n);need=max(need,n);peak_reserve=max(peak_reserve,r)
        peak_deficit=max(peak_deficit,total-cash);prior=cash
    return need,peak_reserve,peak_deficit,timeline
def tests():
    a=[dict(reserved_cash=100,cash=950),dict(reserved_cash=150,cash=1050)]
    assert required(a,1000)==(200,150,50,[100,200])
    assert required([],1000)==(0.,0.,0.,[])
    print('G150_RESERVATION_TIMING_TEST_PASS',flush=True)
def work(task):
    period,rule=task;cfg,m=f.protocol()
    prep,coins=g.prepare_local(period);data,times,ctx,(phase,liq)=prep
    a=f.make(cfg,m)[rule]
    for t in times:a.step(t,{c:data[c][t] for c in coins if t in data[c]},ctx,phase,liq)
    z=a.summary();ref=next(x for x in csv.DictReader((R/'grid_g137_comparison_results.csv').open()) if x['period']==period and x['rule']==rule and x['scenario']=='all')
    assert abs(float(ref['liq_ret'])-z['liq_ret'])<1e-9 and int(ref['buys'])==z['buys'] and int(ref['cycles'])==z['cycles']
    minimum,peak_reservation,peak_deficit,timeline=required(a.trace,g.TOTAL)
    # Round up to 100k only to display historical funding needs, not a future allocation.
    rounded=math.ceil(minimum/100000)*100000
    assert rounded<=g.TOTAL
    out=dict(period=period,rule=rule,baseline_match=True,trading_profit=z['liq_nav']-g.TOTAL,bars=z['bars'],peak_held_cost=max(x['held_cost'] for x in a.trace),peak_reserved_cash=peak_reservation,peak_cash_deficit=peak_deficit,minimum_historical_exchange_cash=minimum,rounded_historical_exchange_cash=rounded,exchange_cash_fraction_pct=100*minimum/g.TOTAL)
    for alloc in (1000000,2000000,3000000,4000000,5000000,6000000,7200000):
        out['blocked_bars_at_'+str(alloc)]=sum(x>alloc+1e-6 for x in timeline)
    print('FUNDING',period,rule,'minimum',round(minimum),'peakreserve',round(peak_reservation),'peakdeficit',round(peak_deficit),flush=True)
    return out
def main():
    tests()
    tasks=[(p,r) for p in ['full450','full180'] for r in f.RULES]
    with ProcessPoolExecutor(max_workers=10) as ex:rows=list(ex.map(work,tasks))
    for period in ['full450','full180']:
        rr=[x for x in rows if x['period']==period];alloc=max(x['rounded_historical_exchange_cash'] for x in rr)
        days=450 if period=='full450' else 180
        for x in rr:
            x['common_historical_exchange_cash']=alloc
            x['external_cash_krw']=g.TOTAL-alloc
            for rate in (.02,.03,.04):
                gain=math.expm1(math.log1p(rate)*days/365)
                key=str(int(rate*100));ext=(g.TOTAL-alloc)*gain
                x['external_interest_'+key+'pct']=ext
                x['combined_excess_'+key+'pct']=x['trading_profit']+ext-g.TOTAL*gain
    p=R/'grid_g150_funding_sensitivity.csv'
    with p.open('w',encoding='utf8',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    print('G150_MATCHED_REPLAYS',len(rows),flush=True)
if __name__=='__main__':main()
