"""Same 7-day window at 1/5/60 minutes; frozen gaps, fee stress and data aggregation checks."""
import csv,math,json,statistics as st
from collections import defaultdict
from datetime import timedelta
from concurrent.futures import ProcessPoolExecutor
import grid_cross_study as g
R=g.R;END=g.END;START=END-timedelta(days=7)
def compare(fine,coarse,unit):
    ag=defaultdict(list)
    for z in fine:
        t=z[0].replace(minute=z[0].minute//unit*unit,second=0,microsecond=0) if unit<60 else z[0].replace(minute=0,second=0,microsecond=0)
        ag[t].append(z)
    target={x[0]:x for x in coarse};mismatch=0;vol_mismatch=0
    for t,rows in ag.items():
        if t not in target:continue
        q=target[t];vals=[rows[0][1],max(x[2] for x in rows),min(x[3] for x in rows),rows[-1][4]]
        if not all(math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-8) for x,y in zip(vals,q[1:5])):mismatch+=1
        if not math.isclose(sum(x[5] for x in rows),q[5],rel_tol=1e-7,abs_tol=1e-5):vol_mismatch+=1
    return dict(buckets=len(ag),coarse=len(target),missing_fine=len(set(target)-set(ag)),missing_coarse=len(set(ag)-set(target)),ohlc_mismatch=mismatch,volume_mismatch=vol_mismatch)
def worker(c):
    hour=g.read(R/f'{c}_60m_465d.csv');fine=g.read(R/f'{c}_cross_fine_1m.csv');five=g.read(R/f'{c}_5m.csv')
    a={1:fine,5:[x for x in five if START<=x[0]<END],60:[x for x in hour if START<=x[0]<END]}
    prev=[x for x in hour if x[0]<START][-1][4]
    print('QUALITY',c,'counts',{u:len(x) for u,x in a.items()},'1TO5',json.dumps(compare(a[1],a[5],5)),'1TO60',json.dumps(compare(a[1],a[60],60)),flush=True)
    out=[]
    for unit,rows in a.items():
        for gap in [.01,.015]:
            for fee,strict in [(.0005,.0002),(.001,.0005)]:
                # Pair/cleanup age of 7 days cannot trigger in this exact 7d interval.
                x=g.simulate(rows,prev,False,('reset','pair_clean',gap),fee,strict)
                out.append(dict(coin=c,unit=unit,start=START.isoformat(),end=END.isoformat(),**x))
    return out
def hworker(c):
    out=[]
    for split,t,e,old,prior,future in g.windows(c,g.HOLDOUT):
        for gap in [.01,.015]:
            for mode in ['plain','pair_clean']:
                x=g.simulate(future,prior[-1][4],old,('reset',mode,gap),.001,.0005)
                out.append(dict(coin=c,split=split,start=t.isoformat(),end=e.isoformat(),**x))
    return out
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=5) as ex:
        r=[x for block in ex.map(worker,g.COINS) for x in block]
        h=[x for block in ex.map(hworker,g.COINS) for x in block]
    g.write('grid_cross_fine_results.csv',r);g.write('grid_cross_holdout_stress.csv',h)
    print('FINE_COMPLETE',len(r),'STRESS_COMPLETE',len(h),'PNL_ERR',max(abs(x['nav']-g.B-x['realized']-x['unrealized']) for x in r+h),flush=True)
    for unit in [60,5,1]:
        for gap in [.01,.015]:
            for fee in [.0005,.001]:
                v=[x for x in r if x['unit']==unit and x['gap']==gap and x['fee']==fee]
                print('FINE',unit,gap,fee,'ret',round(st.mean(x['liq_ret'] for x in v),5),'cycles',round(st.mean(x['cycles'] for x in v),2),'pos',sum(x['liq_ret']>0 for x in v),'mdd',round(st.mean(x['mdd'] for x in v),4),'turnover',round(st.mean(x['turnover'] for x in v),4),'coins',[(x['coin'],round(x['liq_ret'],4),x['cycles']) for x in v],flush=True)
    for gap in [.01,.015]:
        for mode in ['plain','pair_clean']:
            v=[x for x in h if x['gap']==gap and x['mode']==mode]
            print('HOLDOUT_STRESS',gap,mode,'N',len(v),'ret',round(st.mean(x['liq_ret'] for x in v),5),'positive',sum(x['liq_ret']>0 for x in v),'mdd',round(st.mean(x['mdd'] for x in v),5),flush=True)

