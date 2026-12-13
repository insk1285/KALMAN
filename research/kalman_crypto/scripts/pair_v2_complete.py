"""Fill two earlier evaluation blocks and check matched controls across six blocks."""
import csv,statistics as st
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import grid_pair_v2 as p
import grid_recovery as g
def worker(coin):
    g.Book=p.PairBook
    out=[]
    for period,rows,old in g.prepare(coin):
        if period not in ['hist_A','hist_B']:continue
        for name,mode,age,drop,cap,window,policy in p.RULES:
            p.POLICY=(window,policy)
            cfg=(.01,0,5,age,drop,cap,.0005,.0002,mode,'none')
            out.append(dict(coin=coin,period=period,rule=name,window_hours=window,match_policy=policy,**g.run(rows,old,cfg)))
        print('DONE',coin,period,17,flush=True)
    return out
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=5) as e:new=[x for a in e.map(worker,['BTC','ETH','XRP','SOL','DOGE']) for x in a]
    with (g.ROOT/'grid_pair_v2_results.csv').open() as f:existing=list(csv.DictReader(f))
    r=existing+new
    with (g.ROOT/'grid_pair_v2_all_results.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=existing[0].keys());w.writeheader();w.writerows(r)
    blocks={'2024Q4','2025Q1','hist_A','hist_B','dev150','recent30_5m'}
    idx={(x['coin'],x['period'],x['rule']):x for x in r}
    print('COMPLETE NEW',len(new),'TOTAL',len(r),'UNIQUE',len(idx),'PNL_ERROR',max(abs(float(x['nav'])-7200000-float(x['realized'])-float(x['unrealized'])) for x in r),flush=True)
    for name,mode,*_ in p.RULES:
        if name.endswith('control'):continue
        v=[x for x in r if x['rule']==name and x['period'] in blocks]
        ds=[float(x['ret'])-float(idx[x['coin'],x['period'],mode+'_control']['ret']) for x in v]
        print(name,'n',len(ds),'win',sum(d>1e-8 for d in ds),'loss',sum(d<-1e-8 for d in ds),'tie',sum(abs(d)<=1e-8 for d in ds),'mean_delta',round(st.mean(ds),5),'median_delta',round(st.median(ds),5),'mean_ret',round(st.mean(float(x['ret']) for x in v),4),'mean_mdd',round(st.mean(float(x['mdd']) for x in v),4),'full450_ret',round(st.mean(float(x['ret']) for x in r if x['rule']==name and x['period']=='full450'),4))

