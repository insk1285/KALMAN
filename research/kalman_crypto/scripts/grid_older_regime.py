"""Fixed candidate checks on two earlier calendar quarters, no re-tuning."""
import csv,os,statistics as st,json
from pathlib import Path
from datetime import datetime,timedelta
from collections import defaultdict
import grid_v2 as g
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
def old_tick(p):
    for floor,t in [(2e6,1000),(1e6,500),(5e5,100),(1e5,50),(1e4,10),(1e3,1),(100,.1),(10,.01),(1,.001),(.1,.0001),(.01,.00001),(.001,.000001),(.0001,.0000001)]:
        if p>=floor:return t
    return .00000001
g.tick=old_tick
def cfg(gap,init,gate,adds,cap=.8,trigger='drop',sd=0,fee=.0005,strict=.0002):return(gap,init,gate,adds,trigger,cap,sd,.05,fee,strict)
rules={
'BASE_05_INIT30_5ADD':cfg(.005,60,'none',5),
'BASE_1_INIT30_5ADD':cfg(.01,60,'none',5),
'LOW_INIT10_5ADD':cfg(.01,20,'none',5),
'ZERO_5ADD_CAP40':cfg(.01,0,'none',5,.4),
'DEV_BEST_ZERO_NOADD':cfg(.01,0,'none',0),
'ZERO_EMA_NOADD':cfg(.01,0,'ema',0),
'ZERO_EMA_5ADD':cfg(.01,0,'ema',5),
'ZERO_KALMAN_5ADD':cfg(.01,0,'kalman',5),
'ZERO_EMA_STOP7_5ADD':cfg(.01,0,'ema',5,sd=7),
'ZERO_5ADD_STOP7':cfg(.01,0,'none',5,sd=7),
}
def main():
    rows=[];total=0;missing=0
    for coin in ['BTC','ETH','XRP','SOL','DOGE']:
        file=ROOT/f'{coin}_60m_2024Q4_2025Q1.csv'
        with file.open() as f:
            a=[(datetime.fromisoformat(r['time']),*[float(r[k]) for k in ('open','high','low','close','volume')]) for r in csv.DictReader(f)]
        assert all(a[i][0]>a[i-1][0] for i in range(1,len(a)))
        assert all(0<l<=min(o,c)<=max(o,c)<=h and v>0 for _,o,h,l,c,v in a)
        miss=sum(max(0,round((a[i][0]-a[i-1][0]).total_seconds()/3600)-1) for i in range(1,len(a)))
        print('DATA',coin,len(a),'missing',miss,flush=True);total+=len(a);missing+=miss
        aligned=g.align(a,a,g.signal(a))
        for name,start,end in [('2024Q4',datetime(2024,10,1),datetime(2025,1,1)),('2025Q1',datetime(2025,1,1),datetime(2025,4,1))]:
            for model,config in rules.items():
                res=g.run(a,aligned,start,end,config)
                rows.append(dict(coin=coin,period=name,model=model,**res))
    with (ROOT/'grid_older_regime_results.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    groups=defaultdict(list)
    for x in rows:groups[x['period'],x['model']].append(x)
    print('SUMMARY',len(rows),'candles',total,'missing',missing)
    for p in ['2024Q4','2025Q1']:
        print('PERIOD',p)
        for model in rules:
            v=groups[p,model]
            print(model,json.dumps({k:round(st.mean(x[k] for x in v),3) for k in ['ret','mdd','avg_inventory','realized','unrealized','grid_profit','roundtrips','batches','hold','dca']}|{'positive':sum(x['ret']>0 for x in v)}))
        print('BY_COIN',[(x['coin'],round(x['hold'],2),round(x['ret'],2)) for x in groups[p,'DEV_BEST_ZERO_NOADD']])
    print('PNL_ERROR',max(abs(x['nav']-x['budget']-x['realized']-x['unrealized']) for x in rows))
if __name__=='__main__':main()

