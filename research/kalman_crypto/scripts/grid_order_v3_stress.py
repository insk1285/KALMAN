"""Sensitivity and isolated order payoff audit. Historical simulation, no real orders."""
import csv,math,json,statistics as st
from datetime import datetime,timedelta
from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor
from collections import defaultdict
import grid_order_v3 as v
import grid_order_v2 as o
import grid_cross_study as g
R=v.R;DAY=timedelta(days=1);END=v.END
COINS=o.COINS+v.EXT
def worker(c):
    ext=c in v.EXT;fn='order_external_60m' if ext else '60m_465d'
    bundle=json.loads((R/'grid_order_v3_frozen.json').read_text())
    p=(fn,END-450*DAY,END,False,'full450',60,fn);a=o.prep(c,p)
    periods=[('full450',a),('full180',[z for z in a if z[0]>=END-180*DAY])]
    if not ext:
        periods.append(('recent21m',o.prep(c,('cross_21d_1m',END-21*DAY,END,False,'recent21m',1,'60m_465d'))))
    r=[]
    for name,rows in periods:
        # Compare the new 95% candidate under stricter fee and price-through conditions.
        for rid,gap,mode in [('p95',.02,'plain'),('p95_15',.015,'plain'),('pair95',.02,'pair')]:
            rule=(rid,gap,'p95',mode,24,0)
            for profile,fee,strict,part in [('base',.0005,.0002,.001),('fee',.001,.0005,.001),('strict',.001,.0015,.0001)]:
                res,_=v.simulate(rows,rule,bundle,fee=fee,strict=strict,participation=part)
                r.append(dict(coin=c,universe='external' if ext else 'known',period=name,profile=profile,participation=part,**res))
        print('DONE',c,name,len(r),flush=True)
        v.write(f'grid_order_v3_stress_{c}_partial.csv',r)
    return r
def payoff():
    events=[]
    for universe in ['known','external']:
        fn=R/f'grid_order_v3_{universe}_eval.csv'
        with fn.open() as f:events+=list(csv.DictReader(f))
    hist={}
    for c in COINS:
        a=g.read(R/f'{c}_{"order_external_60m" if c in v.EXT else "60m_465d"}.csv')
        hist[c]=([z[0]+timedelta(hours=1) for z in a],a)
    out=[]
    for x in events:
        t=datetime.fromisoformat(x['t']);p=float(x['entry']);target=float(x['target']);ts,a=hist[x['coin']]
        end=t+7*DAY;j=bisect_right(ts,end)-1
        if j<0 or end-ts[j]>timedelta(hours=3):continue
        delay=float(x['delay'])
        # Enforce fully closed bars within 168h; ignore hit at the horizon-start bar.
        hit=int(float(x['hit'])) and delay<168
        exitp=target if hit else a[j][4]*.9995
        profit=6000/p*exitp*.9995-6000*1.0005
        out.append(dict(coin=x['coin'],universe=x['universe'],period=x['period'],gap=float(x['gap']),t=x['t'],p7=float(x['p168']),hit=int(hit),delay=delay if hit else 168.,pnl=profit,ret=100*profit/(6000*1.0005)))
    v.write('grid_order_v3_payoff_events.csv',out)
    print('PAYOFF_N',len(out),flush=True)
    for u in ['known','external']:
        for p in ['full450','full180']:
            z=[x for x in out if x['universe']==u and x['period']==p]
            for lo,hi in [(0,.85),(.85,.90),(.90,.95),(.95,1.000001)]:
                a=[x for x in z if lo<=x['p7']<hi]
                if not a:continue
                print('PAYOFF',u,p,lo,hi,len(a),'hit',round(st.mean(x['hit'] for x in a),5),'mean_won',round(st.mean(x['pnl'] for x in a),2),'mean_ret',round(st.mean(x['ret'] for x in a),5),'worst',round(min(x['pnl'] for x in a),2),'days',round(st.mean(x['delay'] for x in a)/24,3),flush=True)
if __name__=='__main__':
    payoff()
    with ProcessPoolExecutor(max_workers=4) as e:r=[x for a in e.map(worker,COINS) for x in a]
    v.write('grid_order_v3_stress_results.csv',r)
    print('COMPLETE',len(r),'PNL_ERROR',max(x['pnl_error'] for x in r),flush=True)
    for u in ['known','external']:
        for p in ['full450','full180','recent21m']:
            for rule in ['p95','p95_15','pair95']:
                for profile in ['base','fee','strict']:
                    a=[x for x in r if x['universe']==u and x['period']==p and x['rule']==rule and x['profile']==profile]
                    if a:print('STRESS',u,p,rule,profile,len(a),*[round(st.mean(x[k] for x in a),5) for k in ['liq_ret','mdd','cycles','inventory','ending_cost']],sum(x['liq_ret']>0 for x in a),flush=True)
    for x in r:
        if x['period']=='full450' and x['rule']=='p95' and x['profile']=='base':print('COIN',x['coin'],round(x['liq_ret'],5),round((x['liq_ret']/100)*1200000),round(x['mdd'],5),x['cycles'],flush=True)

