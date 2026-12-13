"""Crossing-frequency and gap study. Research-only. Fixed initial 1.2m sleeve.
Each 14-day test is liquidated at the end. No claim of continuous-trading CAGR."""
import csv,math,statistics as st,json,sys
from collections import defaultdict,Counter
from datetime import datetime,timedelta
from concurrent.futures import ProcessPoolExecutor
from bisect import bisect_left
import grid_recovery as g
import grid_pair_v2 as pair
import grid_profit_cleanup as cl
R=g.ROOT; END=g.END; COINS=['BTC','ETH','XRP','SOL','DOGE']; GAPS=[.003,.005,.008,.01,.015,.02]; B=g.B
DAY=timedelta(days=1); N=14
SOURCES=[
('unseen_2024_60m',datetime(2024,1,1),datetime(2024,9,1),True,'dev'),
('60m_2024Q4_2025Q1',datetime(2024,10,1),datetime(2025,4,1),True,'dev'),
('unseen_2025Q2_60m',datetime(2025,4,1),datetime(2025,7,1),True,'dev'),
('60m_465d',END-timedelta(days=450),END,False,'retro'),
]
HOLDOUT=[('cross_holdout_60m',datetime(2025,7,1),datetime(2025,9,1),True,'holdout')]
RULES=[(p,mode,gap) for p in ['fixed','reset'] for mode in ['plain','pair_clean'] for gap in GAPS]+[(p,'pair',.01) for p in ['fixed','reset']]
def read(fn):
    with fn.open() as f:a=[(datetime.fromisoformat(x['time']),*[float(x[k]) for k in ['open','high','low','close','volume']]) for x in csv.DictReader(f)]
    assert a and all(a[i][0]>a[i-1][0] for i in range(1,len(a)))
    assert all(0<l<=min(o,c)<=max(o,c)<=h and v>0 for _,o,h,l,c,v in a)
    return a
def feature(a,days):
    p=[math.log(x[4]) for x in a];d=[y-x for x,y in zip(p,p[1:])]
    er=abs(p[-1]-p[0])/max(1e-12,sum(abs(z) for z in d))
    rv=math.sqrt(sum(z*z for z in d)/days)
    drift=math.expm1(p[-1]-p[0])
    out={'rv':rv,'er':er,'drift':drift,'range':math.expm1(max(p)-min(p)),'n':len(a),'daily_range':sum(math.log(x[2]/x[3]) for x in a)/days}
    for gap,label in [(.005,'05'),(.01,'1'),(.02,'2')]:
        # Discrete log-price crossing count: match up/down visits to the SAME boundary.
        # Closing prices only: no invented intrabar path; no trades implied.
        z=[math.floor((x-p[0])/math.log1p(gap)) for x in p]
        up=Counter();dn=Counter()
        for x,y in zip(z,z[1:]):
            if y>x:up.update(range(x+1,y+1))
            elif x>y:dn.update(range(y+1,x+1))
        matched=sum(min(v,dn[k]) for k,v in up.items());allc=sum(up.values())+sum(dn.values())
        out['cross'+label]=matched/days;out['revisit'+label]=2*matched/max(1,allc)
    out['score']=out['cross1']*(1-er)/(1+5*max(0.,-drift))
    return out
class CrossBook(cl.CleanupBook):
    def __init__(self,price,t,gap,policy,mode,old,fee,strict):
        self.anchor_policy=policy;self.levels=24
        pair.POLICY=(0,'near');cl.CLEAN=(.5 if mode=='pair_clean' else 0.,7,.05)
        cfg=(gap,0,0,7 if mode!='plain' else 0,.05 if mode!='plain' else 0,.2,fee,strict,'fixed','none')
        super().__init__(price,t,cfg,old)
    def ladder(self,ids,p):
        super().ladder(sorted(ids,reverse=True)[:self.levels],p)
    def reset(self,t,prev):
        if self.anchor_policy=='fixed' or (t-self.reset_t).total_seconds()<86400 or abs(prev/self.anchor-1)<.02:return
        ids=list(self.idle);self.idle={};self.buy=[];self.ladder(ids,prev);self.anchor=prev;self.reset_t=t;self.resets+=1
def simulate(a,prior_close,old,rule,fee=.0005,strict=.0002):
    policy,mode,gap=rule
    b=CrossBook(a[0][1],a[0][0],gap,policy,mode,old,fee,strict)
    peak=B;mdd=0.;invsum=0.;maxinv=0.;prev=prior_close
    for j,(t,o,h,l,c,v) in enumerate(a):
        if j:
            limit=int(v*l*.001/g.SIZE)
            b.bar(t,o,h,l,c,prev,limit,(True,))
        nav=b.cash+b.qty*c
        peak=max(peak,nav);mdd=min(mdd,nav/peak-1);inv=b.qty*c/nav;invsum+=inv;maxinv=max(maxinv,inv)
        assert b.cash>=-1e-5 and b.qty>=-1e-6
        prev=c
    unreal=b.qty*c-b.cost
    assert abs(nav-B-b.real-unreal)<1e-5
    # Mark terminal liquidation at observed close with additional sell fee and slippage.
    liq=b.cash+b.qty*c*(1-.0005)*(1-fee)
    return dict(policy=policy,mode=mode,gap=gap,fee=fee,strict=strict,ret=100*(nav/B-1),liq_ret=100*(liq/B-1),nav=nav,liq_nav=liq,mdd=100*mdd,realized=b.real,unrealized=unreal,grid_profit=b.grid,fees=b.fees,cycles=b.cycles,buys=b.buys,turnover=b.buys*g.SIZE/B,avg_inventory=100*invsum/len(a),max_inventory=100*maxinv,ending_inventory=b.qty*c,aged_lots=sum((a[-1][0]-z[5]).total_seconds()>=7*86400 for z in b.held.values()),paired=b.started,recovered=b.closed,clean_count=b.clean_count,clean_loss=b.clean_loss,resets=b.resets)
def windows(coin,sources):
    for fname,start,end,old,split in sources:
        a=read(R/f'{coin}_{fname}.csv');ts=[x[0] for x in a]
        t=start
        while t+N*DAY<=end:
            e=t+N*DAY
            i=bisect_left(ts,t);j=bisect_left(ts,e);k=bisect_left(ts,t-N*DAY)
            prior=a[k:i];future=a[i:j]
            if len(prior)>=N*24*.98 and len(future)>=N*24*.98:
                yield split,t,e,old,prior,future
            else:print('SKIP_COVERAGE',coin,t.isoformat(),len(prior),len(future),flush=True)
            t=e
def worker(arg):
    coin,holdout=arg;out=[]
    for split,t,e,old,prior,future in windows(coin,HOLDOUT if holdout else SOURCES):
        x=feature(prior,N);y=feature(future,N)
        pre={**{'pre_'+k:v for k,v in x.items()},**{'during_'+k:v for k,v in y.items()}}
        for rule in RULES:
            r=simulate(future,prior[-1][4],old,rule)
            out.append(dict(coin=coin,split=split,start=t.isoformat(),end=e.isoformat(),**pre,**r))
    print('DONE',coin,'holdout' if holdout else 'seen',len(out),flush=True)
    return out
def write(fn,rows):
    with (R/fn).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
def tests():
    t=datetime(2026,1,1)
    a=[(t+i*timedelta(hours=1),x,x,x,x,1.) for i,x in enumerate([100.,102.,100.,102.,100.])]
    z=feature(a,1);assert z['cross1']>0 and z['revisit1']>.9
    assert feature(a[:2],1)['cross1']==0
    b=CrossBook(100000,t,.01,'fixed','plain',False,.0005,.0002);assert len(b.idle)==24
    b.reset(t+DAY,95000);assert b.resets==0
    b=CrossBook(100000,t,.01,'reset','pair_clean',False,.0005,.0002)
    b.reset(t+DAY,95000);assert b.resets==1 and len(b.idle)==24
    print('TESTS_PASS',flush=True)
if __name__=='__main__':
    tests();holdout='--holdout' in sys.argv
    if holdout:assert (R/'grid_cross_frozen.json').exists(),'freeze before holdout'
    with ProcessPoolExecutor(max_workers=5) as ex:r=[x for block in ex.map(worker,[(c,holdout) for c in COINS]) for x in block]
    write('grid_cross_holdout_results.csv' if holdout else 'grid_cross_seen_results.csv',r)
    print('COMPLETE',len(r),'WINDOWS',len({(x['coin'],x['start']) for x in r}),'RULES',len(RULES),'PNL_ERR',max(abs(x['nav']-B-x['realized']-x['unrealized']) for x in r),flush=True)

