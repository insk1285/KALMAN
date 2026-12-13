"""G145/146: matched historical engineering replay, timeout diagnostics, cash-yield sensitivity.
No parameter search, no prospective data use, no live orders."""
import csv,json,math,statistics as st
from collections import Counter,defaultdict
from datetime import datetime,timedelta
from concurrent.futures import ProcessPoolExecutor
import grid_g138_forward as f
import grid_g131 as g
R=f.R;H=f.H
def save(name,rows):
    p=R/name;tmp=p.with_suffix('.tmp')
    with tmp.open('w',encoding='utf8',newline='') as out:
        w=csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    tmp.replace(p)
def interest(trace,start,end,rate,reservation_haircut=False):
    # Nontraded interest sidecar; no extra buying power. Cash after prior candle close
    # persists until next close, including missing historical bars. This is a scenario.
    t0=start;cash=g.TOTAL;reserved=0.;accrued=0.
    for x in trace:
        t=datetime.fromisoformat(x['time'])+H
        assert t0<=t<=end
        dt=(t-t0).total_seconds()/86400
        principal=max(0.,cash-(reserved if reservation_haircut else 0.))
        accrued+=(principal+accrued)*math.expm1(math.log1p(rate)*dt/365)
        t0=t;cash=x['cash'];reserved=x['reserved_cash']
    dt=(end-t0).total_seconds()/86400
    accrued+=(max(0.,cash-(reserved if reservation_haircut else 0.))+accrued)*math.expm1(math.log1p(rate)*dt/365)
    return accrued
def work(task):
    period,rule=task
    cfg,m=f.protocol();prep,coins=g.prepare_local(period);data,times,ctx,(phase,liq)=prep
    a=f.make(cfg,m)[rule]
    old=f.FrozenBook.bar;ids={};lots={};attempts=Counter();all_lots=set();missing_due=0
    def bar(book,t,h,l,vol,chosen,fee,strict,part,op,prior,r):
        c=ids[id(book)];before=book.held.copy();limit=int(vol*l*part/g.S);total=limit;forced=set()
        for i,z in sorted(before.items(),key=lambda x:(x[1][5],x[0])):
            bid,ask,q,d,n,bt=z;age=(t-bt).total_seconds()/3600
            if age<72:continue
            key=(c,i,bt)
            e=lots.setdefault(key,dict(first=t,last=t,reason=Counter(),attempts=0,closed=None,exit_reason=None))
            e['last']=t;e['attempts']+=1
            gross=q*op*.9995;need=math.ceil(gross/g.S-1e-10)
            if gross<5000:reason='below_minimum'
            elif need>total:reason='standalone_volume'
            elif need>limit:reason='shared_volume'
            else:reason='time_exit';limit-=need;forced.add(i)
            attempts[reason]+=1;e['reason'][reason]+=1
        result=old(book,t,h,l,vol,chosen,fee,strict,part,op,prior,r)
        assert forced=={i for i,z in book.exit_log.items() if z[1]=='time'}
        for i,z in before.items():
            key=(c,i,z[5])
            if i in book.exit_log and key in lots:
                e=lots[key];e['closed']=t;e['exit_reason']=book.exit_log[i][1]
        for i,z in book.held.items():
            if z[5]==t:all_lots.add((c,i,t))
        return result
    f.FrozenBook.bar=bar
    try:
        for t in times:
            ids.update((id(b),c) for c,b in a.books.items())
            a.step(t,{c:data[c][t] for c in coins if t in data[c]},ctx,phase,liq)
    finally:f.FrozenBook.bar=old
    z=a.summary()
    with (R/'grid_g137_comparison_results.csv').open(newline='',encoding='utf8') as fp:
        ref=next(x for x in csv.DictReader(fp) if x['period']==period and x['scenario']=='all' and x['rule']==rule)
    assert abs(z['liq_ret']-float(ref['liq_ret']))<1e-9 and z['buys']==int(ref['buys']) and z['cycles']==int(ref['cycles']),(period,rule,z,ref)
    assert len(all_lots)==z['buys']
    # Entry-keyed matching: final still-held lots and every historical completed order.
    closed={(e['coin'],int(e['slot']),datetime.fromisoformat(e['entry'])):datetime.fromisoformat(e['time']) for e in a.ledger if e['side']=='sell'}
    remain={(c,i,z0[5]) for c,b in a.books.items() for i,z0 in b.held.items()}
    assert set(closed)|remain==all_lots and not(set(closed)&remain)
    aged=[k for k in all_lots if (closed.get(k,a.last)-k[2]).total_seconds()/3600>72]
    assert len(aged)==int(ref['over72_orders']),(len(aged),ref['over72_orders'])
    for c,i,bt in aged:
        if bt+72*H not in data[c]:missing_due+=1
    types=['below_minimum','standalone_volume','shared_volume']
    result=dict(period=period,rule=rule,buys=z['buys'],due_orders=len(lots),over72_orders=len(aged),over72_closed=sum(k in closed for k in aged),over72_still_held=sum(k in remain for k in aged),missing_due_candle=missing_due,successful_time_attempts=attempts['time_exit'],delayed_attempts=sum(attempts[k] for k in types),target_after_failed_time=sum(e['exit_reason']=='target' for e in lots.values()),median_age_over72=st.median((closed.get(k,a.last)-k[2]).total_seconds()/3600 for k in aged) if aged else 0,max_age_hours=max(((closed.get(k,a.last)-k[2]).total_seconds()/3600 for k in all_lots),default=0))
    for k in types:
        result[k+'_attempts']=attempts[k]
        result[k+'_unique_lots']=sum(e['reason'][k]>0 for e in lots.values())
    result['baseline_match']=True
    days=450 if period=='full450' else 180;end=g.END;start=end-days*g.DAY;profit=z['liq_nav']-g.TOTAL
    cap=dict(period=period,rule=rule,profit_krw=profit,fee_krw=sum(b.fees for b in a.books.values()),peak_held_cost_krw=max(x['held_cost'] for x in a.trace),average_inventory_pct=float(ref['average_inventory_pct']),buy_notional_krw=float(ref['buy_notional_krw']),mdd_pct=z['mdd'],baseline_match=True)
    for rate in [.02,.03,.04]:
        key=str(int(rate*100));cash=g.TOTAL*math.expm1(math.log1p(rate)*days/365)
        full=interest(a.trace,start,end,rate);hair=interest(a.trace,start,end,rate,True)
        assert 0<=hair<=full+1e-6 and math.isfinite(full)  # realized proceeds can exceed initial cash
        cap.update({f'cash_only_{key}pct_krw':cash,f'idle_interest_{key}pct_krw':full,f'combined_excess_{key}pct_krw':profit+full-cash,f'reservation_haircut_excess_{key}pct_krw':profit+hair-cash})
    print('REPLAY',period,rule,'aged',len(aged),'delay_attempts',result['delayed_attempts'],'volume',result['standalone_volume_attempts'],'shared',result['shared_volume_attempts'],'min',result['below_minimum_attempts'],'idle3',round(cap['idle_interest_3pct_krw'],2),'excess3',round(cap['combined_excess_3pct_krw'],2),flush=True)
    return result,cap
def tests():
    t=datetime(2025,1,1);end=t+timedelta(days=30);trace=[]
    ref=g.TOTAL*math.expm1(math.log1p(.03)*30/365)
    assert abs(interest(trace,t,end,.03)-ref)<1e-8
    trace=[dict(time=(t+timedelta(days=1)-H).isoformat(),cash=0.,reserved_cash=0.)]
    assert 0<interest(trace,t,end,.03)<ref
    print('G146_INTEREST_TEST_PASS',flush=True)
if __name__=='__main__':
    tests();tasks=[(p,r) for p in ['full450','full180'] for r in f.RULES]
    with ProcessPoolExecutor(max_workers=10) as ex:out=list(ex.map(work,tasks))
    save('grid_g145_timeout_audit.csv',[x[0] for x in out]);save('grid_g146_cash_sensitivity.csv',[x[1] for x in out])
    print('ENGINEERING_REPLAY_PASS',len(out),flush=True)
