"""Frozen wider-target sensitivity, matched minute resolution, no live orders."""
from pathlib import Path
import os,json
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
s=(R/'grid_g119.py').read_text(encoding='utf-8-sig')
def sub(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
a=s.index('RULES=');b=s.index('class Book(',a)
s=s[:a]+'''RULES=['target60','target70','target80','target100','target120','target80_h120','target100_h120','target120_h120','mix68','mix610']
def target_choice(rule,f,b,bid,ask,models):
    if rule.startswith('target'):
        return int(rule.split('_')[0][6:])/1000
    if rule in ('mix68','mix610'):
        # Predeclared sensitivity, no refit: larger goal only for elevated prior volatility
        # and high baseline admission score. Admission is still the original 2% model.
        return (.08 if rule=='mix68' else .10) if f[1][4]>=.07 and f[1][3]<=-.08 else .06
    return .03
'''+s[b:]
sub("if (t-bt).total_seconds()/3600<72:continue","if (t-bt).total_seconds()/3600<(120 if rule.endswith('_h120') else 72):continue")
# At the first instant of a forced exit, use the prior close only for replanning.
s=s.replace('grid_g119_events_','grid_g125_events_').replace('grid_g119_{period}','grid_g125_{period}')
sub("    prep=base.prepare(period);coins=list(base.COINS)","    prep,coins=prepare_local(period)")
a=s.index('def worker(task):')
s=s[:a]+'''def prepare_local(period):
    if period in ('recent21m','recent21h'):
        import grid_crash_context as ctx
        import grid_order_v4 as v
        coins=list(v.o.COINS)
        start=END-21*DAY
        unit=1 if period.endswith('m') else 60
        a={c:v.o.prep(c,('cross_21d_1m' if unit==1 else '60m_465d',start,END,False,period,unit,'60m_465d')) for c in coins}
        data={c:{z[0]:z for z in zz} for c,zz in a.items()}
        times=sorted({t for zz in data.values() for t in zz})
        context=ctx.build(coins)
        return (data,times,context,gx.build(context,coins,None,period)),coins
    prep=base.prepare(period)
    return prep,list(base.COINS)
'''+s[a:]
s=s[:s.index("if __name__=='__main__':")]+'''if __name__=='__main__':
    tests();mode=sys.argv[1] if len(sys.argv)>1 else 'core'
    if mode=='core':
        tasks=[(p,'strict',r) for p in ['full450','full180'] for r in [RULES[:5],RULES[5:]]]
    elif mode=='additional':
        tasks=[(p,'strict',RULES[:5]+['target80_h120','mix68']) for p in ['expanded180','pretrain121','julaug62']]
    else:
        rr=['target30','target60','target80','target100','trail3_15','trail4_20','split3_15','split3_15_partial_time']
        tasks=[(p,profile,r) for p in ['recent21m','recent21h'] for profile in ['base','strict'] for r in [rr[:4],rr[4:]]]
    print('TASKS',mode,sum(len(z[-1]) for z in tasks),flush=True)
    with ProcessPoolExecutor(max_workers=min(6,len(tasks))) as e:r=[z for a in e.map(worker,tasks) for z in a]
    base.g.write(f'grid_g125_{mode}_results.csv',r)
    print('COMPLETE',mode,len(r),'PNL',max(z['pnl_error'] for z in r),'EVENT',max(z['event_error'] for z in r),flush=True)
    if mode!='minute':
        refs=[]
        for name in ['core','additional']:refs+=list(csv.DictReader((R/f'grid_g119_{name}_results.csv').open()))
        for z in r:
            if z['rule']=='target60':
                a=next(q for q in refs if q['period']==z['period'] and q['rule']==z['rule'])
                assert abs(float(a['liq_ret'])-z['liq_ret'])<1e-9,(z,a)
        print('BASELINE_MATCH_PASS',flush=True)
'''
(R/'grid_g125.py').write_text(s,encoding='utf8')
(R/'grid_g125_protocol.json').write_text(json.dumps(dict(rules=['6%','7%','8%','10%','12%','8/10/12%-120h','6/8% adaptive','6/10% adaptive'],holdout='none genuinely prospective',minute='matched 21d five coins with 17-coin hourly market signal; strict volume cap per candle; no same bar sale',episode='report clustered PNL and paired bootstrap with dependence caveat'),indent=2))
print('BUILD_PASS',flush=True)

