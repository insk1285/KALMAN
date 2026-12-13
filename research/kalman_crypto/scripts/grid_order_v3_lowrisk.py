"""Low-exposure and random-admission controls for p95; retrospective checks only."""
import json,csv,statistics as st
from datetime import timedelta
from concurrent.futures import ProcessPoolExecutor
import grid_order_v3 as v
import grid_order_v2 as o
R=v.R;DAY=timedelta(days=1);END=v.END;COINS=o.COINS+v.EXT
original=v.threshold
def cut(gate,f,m):return v.logit(.95) if gate=='random' else original(gate,f,m)
def worker(c):
    v.threshold=cut
    b=json.loads((R/'grid_order_v3_frozen.json').read_text())
    ext=c in v.EXT;fn='order_external_60m' if ext else '60m_465d'
    a=o.prep(c,(fn,END-450*DAY,END,False,'full450',60,fn))
    out=[]
    for period,rows in [('full450',a),('full180',[z for z in a if z[0]>=END-180*DAY])]:
        for rule in [(f'cap{n}',.02,'none','plain',n,0) for n in [1,2,4]]+[(f'random95_{seed}',.02,'random','plain',24,seed) for seed in [1,2,3]]:
            r,_=v.simulate(rows,rule,b)
            out.append(dict(coin=c,universe='external' if ext else 'known',period=period,**r))
    print('DONE',c,len(out),flush=True);return out
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=4) as e:r=[z for a in e.map(worker,COINS) for z in a]
    v.write('grid_order_v3_lowrisk_results.csv',r)
    print('COMPLETE',len(r),'PNL_ERR',max(x['pnl_error'] for x in r),flush=True)
    for universe in ['known','external']:
        for period in ['full450','full180']:
            for rule in ['cap1','cap2','cap4','random95_1','random95_2','random95_3']:
                a=[x for x in r if x['universe']==universe and x['period']==period and x['rule']==rule]
                print('RISK',universe,period,rule,*[round(st.mean(x[k] for x in a),5) for k in ['liq_ret','mdd','cycles','inventory','blocked_pct']],sum(x['liq_ret']>0 for x in a),flush=True)

