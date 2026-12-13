"""Frozen matched research comparisons. Offline only. Run in isolated workspace."""
import csv,json,math,statistics as st
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime,timedelta,timezone
import grid_g131 as g
R=g.R
RULES=['target60','target80','target120','target150','hold72']
def rows(name):
    with (R/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def save(name,rs):
    p=R/name;tmp=p.with_suffix('.tmp')
    with tmp.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
    tmp.replace(p)
def worker(task):
    period,scenario,rules=task
    cfg=json.loads((R/'grid_g137_protocol.json').read_text())
    prep,coins=g.prepare_local(period)
    m=json.loads((R/'grid_order_v4_frozen.json').read_text())['p'];model=dict(weights=m['weights'][2],bias=m['bias'][2])
    assert coins==cfg['coins']
    ids=set(cfg['historical_omissions'].get(scenario,[]))
    allow=g.gx.allow
    def gated(rule,t,c,p,l,ctx):
        if not allow(rule,t,c,p,l,ctx):return False
        e=p[t][.6][1]
        return e is None or e.isoformat() not in ids
    g.gx.allow=gated
    out=[]
    try:
        for rule in rules:
            actual=rule+'_partial_time' if scenario=='partial_time' else rule
            z=g.run(prep,period,actual,'strict',model,coins)
            a=rows(f'grid_g131_events_{period}_strict_{actual}.csv')
            ep=defaultdict(float)
            for e in a:
                assert e['episode'] not in ids
                ep[e['episode']]+=float(e['pnl'])
            assert abs(sum(ep.values())-z['profit'])<1e-4
            hrs=[float(e['hours']) for e in a]
            days=450 if period=='full450' else 180
            profit=z['profit'];cagr=100*((1+profit/7200000)**(365/days)-1)
            r=dict(period=period,scenario=scenario,rule=rule,liq_ret=z['liq_ret'],profit_krw=profit,mdd_pct=z['mdd'],annualized_pct=cagr,buys=z['buys'],cycles=z['cycles'],time_sales=z['forced'],time_partial_sales=z['time_partials'],over72_orders=sum(h>72 for h in hrs),median_hours=st.median(hrs),ending_cost_krw=z['ending_cost'],peak_cost_krw=z['peak_cost'],average_inventory_pct=z['inventory'],buy_notional_krw=z['notional_turnover'],traded_episodes=len(ep),positive_episodes=sum(x>0 for x in ep.values()),worst_episode_krw=min(ep.values()),top3_share_pct=100*sum(sorted(ep.values(),reverse=True)[:3])/profit if profit>0 else None,ex_top3_contribution_krw=profit-sum(sorted(ep.values(),reverse=True)[:3]),excluded_events=len(ids),pnl_error=z['pnl_error'],event_error=z['event_error'])
            for rate in [.02,.03,.04]:
                r['excess_vs_cash_'+str(int(rate*100))+'pct_krw']=profit-7200000*((1+rate)**(days/365)-1)
            out.append(r)
            save(f'grid_g137_{period}_{scenario}_{rules[0]}_partial.csv',out)
            print('RESULT',period,scenario,rule,'ret',round(z['liq_ret'],6),'pnl',round(profit,2),'mdd',round(z['mdd'],6),'over72',r['over72_orders'],'partial',r['time_partial_sales'],'episodes',len(ep),flush=True)
    finally:g.gx.allow=allow
    return out
def tests():
    t=datetime(2026,1,1);b=g.Book(100000.,t);i=max(b.idle);p,s=b.idle[i];b.exit_choices[i]=.12
    b.bar(t,s,p*.98,1e6,{i:2},.001,.0015,.0001,p,p,'target120_partial_time')
    # Exactly one 6k participation unit available; full lot cannot exit, one tranche can.
    px=p*.95;vol=1.1*6000/(px*.0001)
    d,_=b.bar(t+timedelta(hours=72),p,px,vol,{},.001,.0015,.0001,px,px,'target120_partial_time')
    assert b.units==1 and b.time_partials==1 and abs(b.cost-6006)<1e-5
    assert abs(b.real-(d-6006))<1e-5
    d2,_=b.bar(t+timedelta(hours=73),p,px,vol,{},.001,.0015,.0001,px,px,'target120_partial_time')
    assert b.units==0 and abs(b.real-(d+d2-12012))<1e-5
    print('G139_PARTIAL_TIME_PASS',flush=True)
if __name__=='__main__':
    tests()
    tasks=[('full450','all',RULES),('full180','all',RULES),('full450','omit_top1',RULES),('full450','omit_top3',RULES),('full450','partial_time',['target120','target150']),('full180','partial_time',['target120','target150'])]
    print('TASKS',sum(len(t[-1]) for t in tasks),flush=True)
    with ProcessPoolExecutor(max_workers=6) as ex:rs=[z for a in ex.map(worker,tasks) for z in a]
    refs=rows('grid_g125_core_results.csv')+rows('grid_g131_core_results.csv')
    for r in rs:
        if r['scenario']=='all':
            ref=next(x for x in refs if x['period']==r['period'] and x['rule']==r['rule'])
            assert abs(r['liq_ret']-float(ref['liq_ret']))<1e-9,(r,ref)
    save('grid_g137_comparison_results.csv',rs)
    print('COMPLETE',len(rs),'BASELINE_MATCH',sum(x['scenario']=='all' for x in rs),'MAX_ERROR',max(max(x['pnl_error'],x['event_error']) for x in rs),flush=True)

