"""Research only: no API keys/orders. Upbit historical OHLCV."""
import os,csv,math,json,heapq,time
from pathlib import Path
from datetime import datetime,timedelta
from collections import deque,Counter
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
END=datetime.fromisoformat('2026-12-13T08:00:00')
BUDGET=1200000.; ORDER=6000.; RESERVE=.20; INIT=60; LOWER=100
def tick(p):
    for floor,t in [(1e6,1000),(5e5,500),(1e5,100),(5e4,50),(1e4,10),(5e3,5),(100,1),(10,.1),(1,.01),(.1,.001),(.01,.0001),(.001,.00001)]:
        if p>=floor:return t
    return .000001
def roundp(p,up=False):
    t=tick(p);return round((math.ceil(p/t-1e-9) if up else math.floor(p/t+1e-9))*t,10)
def load(coin,unit):
    with (ROOT/f'{coin}_{unit}m.csv').open() as f:
        a=[(datetime.fromisoformat(r['time']),*[float(r[k]) for k in ('open','high','low','close','volume')]) for r in csv.DictReader(f)]
    assert all(a[i][0]>a[i-1][0] for i in range(1,len(a)))
    assert all(0<l<=min(o,c)<=max(o,c)<=h and v>0 for _,o,h,l,c,v in a)
    missing=sum(max(0,round((a[i][0]-a[i-1][0]).total_seconds()/(unit*60))-1) for i in range(1,len(a)))
    print('DATA',coin,unit,len(a),'missing',missing,flush=True)
    return a
def signals(data,unit):
    # All values at bar t are only used at the open of bar t+1.
    n=1440//unit; p0=math.log(data[0][4]); x=p0; P=1.; lastx=x; last=p0
    rv=deque(); total=0.; out=[]; q=0.00001/n; r=0.0001
    for _,o,h,l,c,v in data:
        y=math.log(c); P+=q; k=P/(P+r); x+=k*(y-x);P*=1-k
        d=(y-last)**2;rv.append(d);total+=d
        if len(rv)>n:total-=rv.popleft()
        vol=math.sqrt(max(0,total)*n/max(1,len(rv)))
        out.append((math.exp(x),x-lastx,max(.003,min(.02,.25*vol))))
        last=y;lastx=x
    return out
class Batch:
    def __init__(self,anchor,spacing,fee,cap,slip):
        self.anchor=anchor;self.spacing=spacing;self.fee=fee;self.cap=cap
        self.cash=BUDGET;self.qty=0.;self.cost=0.;self.fees=0.;self.realized=0.;self.gridp=0.;self.cycles=0;self.sells=0;self.buys=0
        self.buy=[];self.sell=[]; self.idle={};self.held={};self.serial=0
        price=anchor*(1+slip);self.init_price=price
        # 60 independent initial lots, bought at opening price with slippage.
        for i in range(INIT):
            b=roundp(price*(1+spacing)**i);s=roundp(price*(1+spacing)**(i+1),True)
            self.take_buy(i,price,s,b,True)
        for i in range(-LOWER,0):
            b=roundp(anchor*(1+spacing)**i);s=roundp(b*(1+spacing),True)
            self.add_buy(i,b,s)
    def add_buy(self,i,b,s):
        if b<=0:return
        self.serial+=1;token=self.serial;self.idle[i]=(b,s,token)
        heapq.heappush(self.buy,(-b,i,token))
    def take_buy(self,i,b,s,reentry,initial=False):
        debit=ORDER*(1+self.fee);q=ORDER/b
        assert self.cash>=debit-1e-6
        self.cash-=debit;self.qty+=q;self.cost+=debit;self.fees+=ORDER*self.fee;self.buys+=1
        self.held[i]=(q,debit,reentry,s,initial);heapq.heappush(self.sell,(s,i))
    def reset_idle(self,anchor,spacing):
        ids=sorted(self.idle,reverse=True);self.buy=[];self.idle={}
        for j,i in enumerate(ids,1):
            b=roundp(anchor/(1+spacing)**j)
            self.add_buy(i,b,roundp(b*(1+spacing),True))
        self.spacing=spacing
    def bar(self,h,l,strict):
        # New orders from a fill cannot fill in the same bar. Buys use starting cash.
        # Existing limit orders must be crossed, not merely touched.
        startcash=self.cash;startcost=self.cost;re=[];new_sells=[]
        while self.sell and self.sell[0][0]*(1+strict)<=h:
            s,i=heapq.heappop(self.sell)
            if h<s+tick(s)-1e-8:
                heapq.heappush(self.sell,(s,i));break
            q,c,b,_,init=self.held.pop(i);gross=q*s
            assert gross>=5000
            self.cash+=gross*(1-self.fee);self.qty-=q;self.cost-=c;self.fees+=gross*self.fee
            pnl=gross*(1-self.fee)-c;self.realized+=pnl;self.sells+=1
            if not init:self.cycles+=1;self.gridp+=pnl
            re.append((i,b,s))
        # Reserve/cost limits enforced before spending; sell proceeds reusable next bar.
        while self.buy and startcash-ORDER*(1+self.fee)>=BUDGET*RESERVE-1e-6 and startcost+ORDER*(1+self.fee)<=BUDGET*self.cap+1e-6:
            nb,i,token=self.buy[0];b=-nb
            if l>b*(1-strict) or l>b-tick(b)+1e-8:break
            heapq.heappop(self.buy)
            b,s,t=self.idle.pop(i);assert t==token
            self.take_buy(i,b,s,b)
            startcash-=ORDER*(1+self.fee);startcost+=ORDER*(1+self.fee)
        for i,b,s in re:self.add_buy(i,b,s)
        assert self.cash>=-1e-5 and self.qty>=-1e-7
def run(data,sig,unit,start,end,mode,gap,adds,trigger,fee=.0005,strict=.0002,cap=.80,slip=.0005):
    budget=BUDGET*(adds+1); peak=budget;mdd=0.; maxinv=0.;mincash=budget;bs=[];idle=budget
    first=None;lastadd=None;trough=None;armed=False;adddays=[];lastdate=None;holdqty=0.;holdcash=budget;lastc=None
    for j,(t,o,h,l,c,v) in enumerate(data):
        if t<start:continue
        if t>=end:break
        pc=data[j-1][4] if j else o; filt,slope,vg=sig[max(0,j-1)]
        g=gap if mode in ('fixed','recenter') else vg
        create=not bs
        if bs and len(bs)<adds+1:
            trough=min(trough,pc)
            armed=armed or pc<=lastadd*.9
            if trigger=='drop':create=pc<=lastadd*.9
            elif trigger=='rebound':create=armed and pc>=trough*1.03 and slope>0
        # Daily recenter only inactive buy orders; held exits are immutable.
        if bs and mode!='fixed' and t.date()!=lastdate:
            center=pc if mode in ('atr','recenter') else min(pc,filt)
            for b in bs:b.reset_idle(center,g)
        lastdate=t.date()
        for b in bs:b.bar(h,l,strict)
        # New batch established at open; do not assume any orders fill in activation bar.
        if create:
            idle-=BUDGET; b=Batch(o,g,fee,cap,slip);bs.append(b)
            lastadd=o;trough=o;armed=False;adddays.append(t.isoformat())
            holdqty+=BUDGET/(1+fee)/(o*(1+slip));holdcash-=BUDGET
            if first is None:first=o
        cash=idle+sum(b.cash for b in bs);qty=sum(b.qty for b in bs);cost=sum(b.cost for b in bs)
        nav=cash+qty*c; peak=max(peak,nav);mdd=min(mdd,nav/peak-1);maxinv=max(maxinv,qty*c/nav);mincash=min(mincash,cash);lastc=c
        assert cash>=-1e-4
    if not bs:return None
    cash=idle+sum(b.cash for b in bs);qty=sum(b.qty for b in bs);cost=sum(b.cost for b in bs)
    nav=cash+qty*lastc;realized=sum(b.realized for b in bs);unreal=qty*lastc-cost
    assert abs(nav-budget-realized-unreal)<1e-4,(nav,budget,realized,unreal)
    hold=holdcash+holdqty*lastc
    buyhold=budget/(1+fee)/(first*(1+slip))*lastc
    return dict(mode=mode,gap=gap,adds=adds,trigger=trigger,cap=cap,fee=fee,strict=strict,initial=first,last=lastc,budget=budget,deployed=len(bs)*BUDGET,batches=len(bs),nav=nav,ret=100*(nav/budget-1),mdd=100*mdd,realized=realized,unrealized=unreal,grid_profit=sum(b.gridp for b in bs),fees=sum(b.fees for b in bs),roundtrips=sum(b.cycles for b in bs),buys=sum(b.buys for b in bs),sells=sum(b.sells for b in bs),max_inventory=100*maxinv,min_cash=mincash,hold=100*(buyhold/budget-1),matched_dca=100*(hold/budget-1),add_dates=';'.join(adddays))
def tests():
    b=Batch(100000,.01,.0005,.8,.0005)
    n=b.sells;b.bar(100000,98000,.0002);assert b.sells==n
    assert len(b.held)>60
    # Cannot sell a newly bought lot within its buy bar, even with a wide candle.
    b=Batch(100000,.01,.0005,.8,.0005)
    b.bar(100000,97000,.0002);assert b.sells==0
    assert abs(b.cash+b.cost-BUDGET)<1e-6
    assert roundp(151.8)==151 and roundp(151.8,True)==152
tests()
configs=[]
for adds in [0,3,5]:
    for gap in [.003,.005,.008,.01,.015,.02]:configs.append(('fixed',gap,adds,'drop',.8))
    for mode in ['recenter','atr','kalman']:configs.append((mode,.005,adds,'drop',.8))
for mode in ['fixed','kalman','atr']:
    for gap in ([.005,.01] if mode=='fixed' else [.005]):
        configs.append((mode,gap,5,'rebound',.8))
        configs.append((mode,gap,5,'drop',.60))
# Two fee regimes for preselected .5%, 1%, Kalman, ATR with no and max add.
stress=[(m,g,a,'drop',.8) for a in [0,5] for m,g in [('fixed',.005),('fixed',.01),('atr',.005),('kalman',.005)]]
rows=[]
for coin in ['BTC','ETH','XRP','SOL','DOGE']:
    for unit in [60,5]:
        data=load(coin,unit);sig=signals(data,unit)
        periods=[('180d_60m',END-timedelta(days=180),END),('dev150_60m',END-timedelta(days=180),END-timedelta(days=30)),('recent30_60m',END-timedelta(days=30),END)] if unit==60 else [('recent30_5m',END-timedelta(days=30),END)]
        for label,start,end in periods:
            for mode,gap,adds,trigger,cap in configs:
                row=run(data,sig,unit,start,end,mode,gap,adds,trigger,cap=cap)
                rows.append(dict(coin=coin,period=label,**row))
            for mode,gap,adds,trigger,cap in stress:
                row=run(data,sig,unit,start,end,mode,gap,adds,trigger,fee=.001,strict=.0005,cap=cap)
                rows.append(dict(coin=coin,period=label,**row))
            with (ROOT/'grid_results.csv').open('w',newline='') as f:
                w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
            print('DONE',coin,label,len(rows),flush=True)
print('COMPLETE',len(rows),str(ROOT/'grid_results.csv'),flush=True)

