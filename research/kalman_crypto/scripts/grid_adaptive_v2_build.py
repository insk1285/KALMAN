"""Create a versioned adaptive sizing engine and order-level accounting audit."""
import os,json
from pathlib import Path
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
s=(R/'grid_adaptive.py').read_text(encoding='utf-8-sig')
def replace(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
replace("RULES=['fixed6','fixed12','fixed24','prob_size','market_size','inventory_size','combined_size','gap_only','adaptive_all']","RULES=['fixed6','prob_size','prob12','rare_large','rebound12','guarded']")
replace('def size_for(rule,p,r,cost_units,global_units,cap):', 'def size_for(rule,p,r,cost_units,global_units,cap,f=None):')
replace("    if rule=='prob_size':return prob","""    if rule=='prob_size':return prob
    if rule=='prob12':return 2 if p>=.98 else 1
    if rule=='rare_large':return 4 if p>=.995 else 2 if p>=.99 else 1
    if rule=='rebound12':
        return 2 if p>=.98 and f is not None and f[1][3]<-.04 and f[1][0]>=0 else 1
    if rule=='guarded':
        # Higher order size only if the short-term decline has stabilized.
        if f is None or f[1][0]<0 or f[1][1]<-.08 or cost_units>=8 or global_units>=cap*.50:return 1
        return 4 if p>=.99 and cost_units<4 else 2 if p>=.98 else 1""")
replace("    a={c:v.prepare(c) for c in COINS}\n    if period=='full180':a={c:[z for z in zz if z[0]>=END-180*DAY] for c,zz in a.items()}","""    if period=='julaug62':
        from datetime import datetime
        start=datetime(2025,7,1);end=datetime(2025,9,1)
        a={}
        for c in COINS:
            fn='cross_holdout_60m' if c in v.o.COINS else 'adaptive_early_60m'
            a[c]=v.o.prep(c,(fn,start,end,True,period,60,fn))
            assert len(a[c])>=62*24*.97,(c,len(a[c]))
    else:
        a={c:v.prepare(c) for c in COINS}
        if period=='full180':a={c:[z for z in zz if z[0]>=END-180*DAY] for c,zz in a.items()}
        if period=='early270':a={c:[z for z in zz if z[0]<END-180*DAY] for c,zz in a.items()}""")
replace('    for t in times:\n        current=', '    events=[];open_events={}\n    for t in times:\n        current=')
replace('m=size_for(rule,pscore,r,b.units,held_units,cap)', 'm=size_for(rule,pscore,r,b.units,held_units,cap,f)')
replace('            prior=set(b.held)\n            dd,ss=b.bar(t,h,l,vol,chosen[c],fee,strict,part);net+=dd;spent+=ss\n            for i,qty in chosen[c].items():\n                if i in b.held and i not in prior:\n                    buycounts[qty]+=1;regfills[decisions[c]]+=1', '''            prior=b.held.copy();pre_cost=b.cost;pre_global=held_units;oldprev=prev[c]
            dd,ss=b.bar(t,h,l,vol,chosen[c],fee,strict,part);net+=dd;spent+=ss
            for i,z0 in prior.items():
                if i not in b.held:
                    e=open_events.pop((c,i));bid,ask,q,d,units,bt=z0
                    e.update(exit=t.isoformat(),hours=(t-bt).total_seconds()/3600,closed=1,pnl=q*ask*(1-fee)-d)
            for i,qty in chosen[c].items():
                if i in b.held and i not in prior:
                    buycounts[qty]+=1;regfills[decisions[c]]+=1
                    bid,ask,q,d,units,bt=b.held[i]
                    zscore=v.raw(v.coeff(model,f,pre_cost),bid,ask)
                    pscore=1/(1+math.exp(-max(-30.,min(30.,zscore))))
                    e=dict(period=period,n=n,rule=rule,profile=profile,coin=c,entry=t.isoformat(),exit='',hours=0.,closed=0,pnl=0.,prob=pscore,regime=decisions[c],notional=S*units,entry_price=bid,target=ask,pre_cost=pre_cost,pre_global=pre_global,r3=f[1][0],r24=f[1][1],r168=f[1][3],rv24=f[1][4])
                    events.append(e);open_events[c,i]=e''')
replace('    assert sum(buycounts.values())==buys,(buycounts,buys)\n    return dict(', '''    assert sum(buycounts.values())==buys,(buycounts,buys)
    for (c,i),e in open_events.items():
        bid,ask,q,d,units,bt=books[c].held[i]
        e.update(exit=times[-1].isoformat(),hours=(times[-1]-bt).total_seconds()/3600,closed=0,pnl=q*marks[c]*.9995*(1-fee)-d)
    event_error=abs(sum(e['pnl'] for e in events)-(liq-TOTAL))
    assert event_error<1e-4,(rule,event_error)
    if events:g.write(f'grid_adaptive_v2_events_{period}_{n}_{profile}_{rule}.csv',events)
    return dict(event_error=event_error,''')
replace("    tasks=[('full450',4,'base',RULES),('full180',4,'base',RULES),('full450',6,'base',RULES),('full450',4,'strict',RULES)]","""    import sys
    tasks=[('julaug62',6,'base',RULES),('julaug62',6,'strict',RULES)] if '--early' in sys.argv else [('full450',6,'base',RULES),('full450',6,'strict',RULES),('full180',6,'base',RULES),('full180',6,'strict',RULES),('early270',6,'base',RULES)]""")
replace("with ProcessPoolExecutor(max_workers=4) as ex:r=[x for a in ex.map(worker,tasks) for x in a]", "with ProcessPoolExecutor(max_workers=5) as ex:r=[x for a in ex.map(worker,tasks) for x in a]")
replace("g.write('grid_adaptive_results.csv',r)", "g.write('grid_adaptive_v2_early_results.csv' if '--early' in sys.argv else 'grid_adaptive_v2_results.csv',r)")
replace("f'grid_adaptive_{period}_{n}_{profile}_partial.csv'", "f'grid_adaptive_v2_{period}_{n}_{profile}_partial.csv'")
# New names prevent overwriting any preceding results.
(R/'grid_adaptive_v2.py').write_text(s,encoding='utf8')
(R/'grid_adaptive_v2_protocol.json').write_text(json.dumps(dict(rules=['fixed6','prob_size','prob12','rare_large','rebound12','guarded'],design='All rules use p>=.97 and gap 2%; compare 6 sleeves and equal notional cap; decisions from completed bars only. Full450 contains early270 + full180; separate resets are not additive. July-Aug 2025 period already studied for original 5 coins, novel data for remaining 12. No refit on evaluation data.',order_amounts=[6000,12000,24000]),indent=2),encoding='utf8')
print('BUILT_V2',flush=True)

