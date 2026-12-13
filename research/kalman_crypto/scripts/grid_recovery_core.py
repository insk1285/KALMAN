import csv,statistics as st,json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import grid_recovery as g
R=g.ROOT
def w(coin):
    ans=[]
    for p,rows,old in g.prepare(coin):
        if p not in ['2024Q4','2025Q1','hist_A','hist_B','dev150','full180','recent30_5m','full450']:continue
        for mode,age,drop in [('fixed',0,0),('fixed',7,.05),('fixed',7,.1),('fixed',14,.05),('fixed',14,.1),('fixed',30,.05),('fixed',30,.1),('up',0,0),('up',7,.05),('up',7,.1)]:
            cfg=(.01,0,5,age,drop,.2,.0005,.0002,mode,'none')
            ans.append(dict(coin=coin,period=p,**g.run(rows,old,cfg)))
    return ans
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=5) as e:r=[z for a in e.map(w,['BTC','ETH','XRP','SOL','DOGE']) for z in a]
    with (R/'grid_recovery_core.csv').open('w',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=r[0].keys());wr.writeheader();wr.writerows(r)
    gr=defaultdict(list)
    for x in r:gr[x['period'],x['mode'],x['age'],x['drop']].append(x)
    print('CORE COMPLETE',len(r))
    for (p,m,a,d),v in gr.items():
        if p not in ['2024Q4','2025Q1','full180','recent30_5m','full450']:continue
        n=sum(x['rescue_started'] for x in v);closed=sum(x['rescue_closed'] for x in v)
        avg=lambda k:round(st.mean(x[k] for x in v),3)
        print(p,m,a,d,json.dumps(dict(ret=avg('ret'),mdd=avg('mdd'),grid=round(avg('grid_profit')),realized=round(avg('realized')),unrealized=round(avg('unrealized')),started=n,closed=closed,pending=n-closed,rate=round(100*closed/n,1) if n else None,rec_unreal=round(avg('rescue_unreal')),cash_peak=round(avg('rescue_cash_peak')),avg_days=round(sum(x['rescue_wait_days']*x['rescue_closed'] for x in v)/closed,2) if closed else None,inventory=avg('avg_inventory'),pos=sum(x['ret']>0 for x in v))))
    print('PNL_ERROR',max(abs(x['nav']-7200000-x['realized']-x['unrealized']) for x in r))

