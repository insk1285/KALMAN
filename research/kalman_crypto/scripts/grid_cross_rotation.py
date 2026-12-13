"""Continuous multi-coin allocation. All prices from cached public data.
A draining sleeve stops new purchases, keeps exits, and may rotate only after cash is released.
No live account access, no orders."""
import csv,math,json,statistics as st
from collections import defaultdict,Counter
from datetime import datetime,timedelta
from bisect import bisect_left
from concurrent.futures import ProcessPoolExecutor
import grid_cross_study as g
import grid_cross_predict as pr
R=g.R;B=g.B;TOTAL=7200000.;COINS=g.COINS;END=g.END;DAY=timedelta(days=1)
PLANS=[]
for n in [4,6]:
    PLANS.extend([(n,'fixed','keep'),(n,'ridge_cross','keep'),(n,'ridge_risk','keep'),(n,'ridge_net','keep')])
    for score in ['raw_cross','vol','ridge_cross','ridge_risk','ridge_net']:
        for exit in ['drain','force7']:PLANS.append((n,score,exit))
PERIODS=[
('holdout61',datetime(2025,7,1),datetime(2025,9,1),'cross_holdout_60m','cross_holdout_60m',True,60),
('full450',END-450*DAY,END,'60m_465d','60m_465d',False,60),
('full180',END-180*DAY,END,'60m_465d','60m_465d',False,60),
('recent30',END-30*DAY,END,'5m','60m_465d',False,5),
]
class Sleeve(g.CrossBook):
    def __init__(self,p,t,gap,old,fee,strict):
        super().__init__(p,t,gap,'reset','pair_clean',old,fee,strict)
        self.cfg=self.cfg[:-1]+('ema',)
        self.permit=True;self.draining=None;self.open_t=t
    def reset(self,t,prev):
        if self.permit:super().reset(t,prev)
    def process(self,t,o,h,l,c,v,prev,limit):
        self.permit=self.draining is None
        return self.bar(t,o,h,l,c,prev,limit,(self.permit,))
    def liquidate(self,price,limit):
        # A market sale must satisfy the minimum notional and observed-volume ceiling.
        px=price*.9995;gross=self.qty*px;units=math.ceil(gross/g.g.SIZE-1e-10)
        if gross<5000 or units>limit:return False,limit
        net=gross*(1-self.fee);self.real+=net-self.cost;self.fees+=gross*self.fee;self.cash+=net
        self.qty=0.;self.cost=0.;self.held.clear();self.pairs.clear();self.rec_cash=0.;self.sells+=1
        return True,limit-units
def prepare(p):
    name,start,end,fn,hfn,old,unit=p
    data={};hist={}
    for c in COINS:
        a=g.read(R/f'{c}_{fn}.csv');h=g.read(R/f'{c}_{hfn}.csv')
        ts=[z[0] for z in a];i=bisect_left(ts,start);j=bisect_left(ts,end)
        assert i>0 and j>i
        data[c]={z[0]:(*z,a[k-1][4]) for k,z in enumerate(a) if i<=k<j}
        hist[c]=(h,[z[0] for z in h])
    times=sorted(set(t for a in data.values() for t in a))
    # Review every 14 calendar days. Require prior data for every coin. Features from closes strictly before review time.
    F=json.loads((R/'grid_cross_predict_frozen.json').read_text())['models']
    reviews={};at=start
    while at<end:
        scores={}
        for c,(h,ts) in hist.items():
            lo=bisect_left(ts,at-14*DAY);hi=bisect_left(ts,at)
            prior=h[lo:hi]
            if len(prior)>=14*24*.98:scores[c]=pr.scores(g.feature(prior,14),F)
        if len(scores)==5:
            k=bisect_left(times,at)
            if k<len(times):reviews[times[k]]=scores
        at+=14*DAY
    assert reviews
    return data,times,reviews,old
def target(scores,rank,n):
    if rank=='fixed':order=COINS
    else:order=sorted(COINS,key=lambda c:(-scores[c][rank],COINS.index(c)))
    return Counter((order+order[:1])[:n])
def run(p,prepared,plan,gap=.015,fee=.0005,strict=.0002):
    data,times,reviews,old=prepared;n,rank,exit=plan
    pool=TOTAL;live={c:[] for c in COINS};marks={};desired=Counter();closed=[];activations=Counter();forced=0;forced_pnl=0.;review_count=0;peak=TOTAL;mdd=0.;invsum=0.;active_sum=0.;drain_sum=0.;swapped=0;withdrawn=0.;release_days=[];nav=TOTAL;timeline=[]
    for t in times:
        if t in reviews and (not desired or exit!='keep'):
            desired=target(reviews[t],rank,n);review_count+=1
            for c in COINS:
                order=sorted(live[c],key=lambda b:b.open_t)
                for j,b in enumerate(order):
                    if j<desired[c]:b.draining=None
                    elif b.draining is None:b.draining=t
        # Release books empty at start of bar. Released cash is real, never restored to face value.
        for c in COINS:
            for b in list(live[c]):
                if b.draining is not None and b.qty<1e-8:
                    assert abs(b.cash-B-b.real)<1e-4
                    pool+=b.cash;closed.append(b);live[c].remove(b);swapped+=1;withdrawn+=b.cash;release_days.append((t-b.draining).total_seconds()/86400)
        # New sleeves chosen at bar open, funded only from cash available at this point.
        additions=[]
        for c in COINS:
            if t not in data[c]:continue
            while len(live[c])+sum(1 for k,_ in additions if k==c)<desired[c] and sum(map(len,live.values()))+len(additions)<n and pool>=B-1e-6:
                p0=data[c][t][1];additions.append((c,Sleeve(p0,t,gap,old,fee,strict)));pool-=B;activations[c]+=1
        for c in COINS:
            if t not in data[c]:continue
            _,o,h,l,price,v,prev=data[c][t];marks[c]=price;limit=int(v*l*.001/g.g.SIZE)
            for b in live[c]:
                if b.draining is not None and exit=='force7' and t-b.draining>=7*DAY and b.qty>1e-8:
                    before=b.real;ok,limit=b.liquidate(o,limit)
                    if ok:forced+=1;forced_pnl+=b.real-before;continue
                if b.draining is not None and b.qty<1e-8:continue
                limit=b.process(t,o,h,l,price,v,prev,limit)
        for c,b in additions:live[c].append(b)
        bb=[b for a in live.values() for b in a]
        inv=sum(b.qty*marks[c] for c in COINS for b in live[c])
        nav=pool+sum(b.cash for b in bb)+inv;peak=max(peak,nav);mdd=min(mdd,nav/peak-1)
        invsum+=inv/nav;active_sum+=sum(b.draining is None for b in bb);drain_sum+=sum(b.draining is not None for b in bb)
        assert pool>=-1e-5 and sum(map(len,live.values()))<=n
        timeline.append(nav)
    allb=closed+bb;real=sum(b.real for b in allb);unreal=inv-sum(b.cost for b in bb)
    err=abs(nav-TOTAL-real-unreal);assert err<1e-4,(plan,err)
    liq=nav-inv*(1-(1-.0005)*(1-fee))
    return dict(period=p[0],batches=n,score=rank,exit=exit,gap=gap,fee=fee,strict=strict,nav=nav,ret=100*(nav/TOTAL-1),liq_ret=100*(liq/TOTAL-1),mdd=100*mdd,realized=real,unrealized=unreal,grid=sum(b.grid for b in allb),cycles=sum(b.cycles for b in allb),fees=sum(b.fees for b in allb),paired=sum(b.started for b in allb),recovered=sum(b.closed for b in allb),clean_loss=sum(b.clean_loss for b in allb),avg_inventory=100*invsum/len(times),avg_active=active_sum/len(times),avg_draining=drain_sum/len(times),reviews=review_count,activated=sum(activations.values()),closed_sleeves=swapped,forced=forced,forced_pnl=forced_pnl,released_cash=withdrawn,mean_release_days=st.mean(release_days) if release_days else 0.,ending_draining=sum(b.draining is not None for b in bb),pnl_error=err,allocations=json.dumps(dict(activations)))
def worker(p):
    prep=prepare(p);r=[]
    for plan in PLANS:r.append(run(p,prep,plan))
    # Fixed hypotheses, stress both 1% and 1.5% on four representative plans.
    for plan in [(4,'fixed','keep'),(4,'ridge_cross','drain'),(4,'ridge_net','drain'),(4,'ridge_net','force7')]:
        for gap,fee,strict in [(.01,.0005,.0002),(.015,.001,.0005)]:r.append(run(p,prep,plan,gap,fee,strict))
    print('DONE',p[0],len(r),flush=True);return r
def tests():
    t=datetime(2026,1,1);b=Sleeve(100000,t,.015,False,.0005,.0002)
    b.draining=t;b.process(t+DAY,100000,102000,97000,100000,100.,100000,100)
    assert b.buys==0 and b.resets==0
    b.draining=None;b.process(t+2*DAY,100000,100000,97000,98000,100.,100000,100)
    assert b.buys>0
    b.draining=t+2*DAY
    ok,_=b.liquidate(90000,100)
    assert ok and abs(b.cash-B-b.real)<1e-5 and b.qty==0
    print('TESTS PASS',flush=True)
if __name__=='__main__':
    tests()
    with ProcessPoolExecutor(max_workers=4) as ex:r=[x for block in ex.map(worker,PERIODS) for x in block]
    g.write('grid_cross_rotation_results.csv',r)
    print('COMPLETE',len(r),'PNL_MAX',max(x['pnl_error'] for x in r),flush=True)
    for p in PERIODS:
        v=[x for x in r if x['period']==p[0] and x['gap']==.015 and x['fee']==.0005]
        for x in v:print('ROTATE',p[0],x['batches'],x['score'],x['exit'],round(x['liq_ret'],5),round(x['mdd'],5),x['cycles'],round(x['avg_inventory'],4),x['closed_sleeves'],x['forced'],round(x['forced_pnl']),round(x['mean_release_days'],2),x['ending_draining'],flush=True)


