"""KALMAN-GRID V2; historical research only. No account access or orders."""
import os, csv, math, heapq, itertools, statistics, json
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ProcessPoolExecutor
from bisect import bisect_right
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
END=datetime.fromisoformat('2026-12-13T08:00:00')
B=1200000.; TOTAL=7200000.; SIZE=6000.; FEE=.0005; SLIP=.0005
def tick(p):
    for floor,t in [(1e6,1000),(5e5,500),(1e5,100),(5e4,50),(1e4,10),(5e3,5),(100,1),(10,.1),(1,.01),(.1,.001),(.01,.0001),(.001,.00001)]:
        if p>=floor:return t
    return .000001
def rp(p,up=False):
    t=tick(p);return round((math.ceil(p/t-1e-9) if up else math.floor(p/t+1e-9))*t,10)
def load(coin,unit,extended=False):
    name=f'{coin}_{unit}m'+('_465d' if extended else '')+'.csv'
    with (ROOT/name).open() as f:
        a=[(datetime.fromisoformat(r['time']),*[float(r[k]) for k in ('open','high','low','close','volume')]) for r in csv.DictReader(f)]
    assert all(a[i][0]>a[i-1][0] for i in range(1,len(a)))
    assert all(0<l<=min(o,c)<=max(o,c)<=h and v>0 for _,o,h,l,c,v in a)
    missing=sum(max(0,round((a[i][0]-a[i-1][0]).total_seconds()/(unit*60))-1) for i in range(1,len(a)))
    return a,missing
def signal(hour):
    out=[]; e1=e7=x=math.log(hour[0][4]); P=1.; past=[]
    for t,o,h,l,c,v in hour:
        y=math.log(c);e1+=(y-e1)*2/25;e7+=(y-e7)*2/169
        P+=.00001/24;k=P/(P+.0001);x+=k*(y-x);P*=1-k
        dx=x-past[max(0,len(past)-24)] if past else 0.
        past.append(x)
        out.append((e1>=e7,dx>=0.,y>=e7,math.exp(x)))
    return out
def align(data,hour,signals):
    ts=[x[0]+timedelta(hours=1) for x in hour]
    return [signals[max(0,bisect_right(ts,x[0])-1)] for x in data]
def allow(gate,s):
    if gate=='none':return True
    if gate=='ema':return s[0]
    if gate=='kalman':return s[1]
    if gate=='both':return s[0] and s[1]
    raise ValueError(gate)
class Batch:
    def __init__(self,anchor,gap,init,cap,fee,ts,strict):
        self.gap=gap;self.cap=cap;self.fee=fee;self.strict=strict
        self.cash=B;self.qty=self.cost=self.real=self.grid=self.fees=self.stop_pnl=0.
        self.cycles=self.buys=self.sells=self.stop_lots=self.stop_orders=0
        self.buy=[];self.sell=[];self.held={};self.idle={};self.serial=0
        price=anchor*(1+SLIP)
        for i in range(init):
            b=rp(price*(1+gap)**i);s=rp(price*(1+gap)**(i+1),True)
            self.take_buy(i,price,s,b,ts,True)
        for i in range(-(160-init),0):
            b=rp(anchor*(1+gap)**i);self.add_buy(i,b,rp(b*(1+gap),True))
    def add_buy(self,i,b,s):
        if b<=0:return
        self.serial+=1;token=self.serial;self.idle[i]=(b,s,token)
        heapq.heappush(self.buy,(-b,i,token))
    def take_buy(self,i,b,s,reentry,ts,initial=False):
        debit=SIZE*(1+self.fee);q=SIZE/b
        assert self.cash>=debit-1e-6
        self.cash-=debit;self.qty+=q;self.cost+=debit;self.fees+=SIZE*self.fee;self.buys+=1
        self.serial+=1;token=self.serial
        self.held[i]=(q,debit,reentry,s,initial,ts,token,b)
        heapq.heappush(self.sell,(s,i,token))
    def stop(self,ts,op,prev,days,loss):
        if not days:return []
        p=op*(1-SLIP)
        ids=[i for i,(q,c,b,s,init,t,token,entry) in self.held.items() if (ts-t).total_seconds()>=days*86400 and prev<=entry*(1-loss)]
        gross=sum(self.held[i][0]*p for i in ids)
        if gross<5000:return []
        re=[]
        for i in ids:
            q,c,b,s,init,t,token,entry=self.held.pop(i)
            g=q*p;net=g*(1-self.fee)-c
            self.cash+=g*(1-self.fee);self.qty-=q;self.cost-=c;self.fees+=g*self.fee;self.real+=net;self.stop_pnl+=net;self.stop_lots+=1
            b=rp(min(b,prev/(1+self.gap)))
            re.append((i,b,rp(b*(1+self.gap),True)))
        self.stop_orders+=1;self.sells+=1
        return re
    def bar(self,h,l,ts,permit,limit,op,prev,stop_days,stop_loss,daily):
        # New/re-entered orders cannot fill within same bar. Stop uses prior close and next open.
        startcash=self.cash;startcost=self.cost;re=[]
        if daily and stop_days:re.extend(self.stop(ts,op,prev,stop_days,stop_loss))
        while limit>0 and self.sell:
            s,i,token=self.sell[0];z=self.held.get(i)
            if z is None or z[6]!=token:heapq.heappop(self.sell);continue
            if h<s*(1+self.strict) or h<s+tick(s)-1e-8:break
            heapq.heappop(self.sell)
            q,c,b,s,init,t,token,entry=self.held.pop(i);gross=q*s
            assert gross>=5000
            self.cash+=gross*(1-self.fee);self.qty-=q;self.cost-=c;self.fees+=gross*self.fee
            pnl=gross*(1-self.fee)-c;self.real+=pnl;self.sells+=1;limit-=1
            if not init:self.cycles+=1;self.grid+=pnl
            re.append((i,b,s))
        # Cash/proceeds from any sell only become available for new buys on the next bar.
        debit=SIZE*(1+self.fee)
        while permit and limit>0 and self.buy and startcash-debit>=B*.20-1e-6 and startcost+debit<=B*self.cap+1e-6:
            nb,i,token=self.buy[0];z=self.idle.get(i);b=-nb
            if z is None or z[2]!=token:heapq.heappop(self.buy);continue
            if l>b*(1-self.strict) or l>b-tick(b)+1e-8:break
            heapq.heappop(self.buy);b,s,_=self.idle.pop(i)
            self.take_buy(i,b,s,b,ts);startcash-=debit;startcost+=debit;limit-=1
        for i,b,s in re:self.add_buy(i,b,s)
        assert self.cash>=-1e-5 and self.qty>=-1e-6
        return limit
def run(data,aligned,start,end,cfg):
    gap,init,gate,adds,trigger,cap,sd,sl,fee,strict=cfg
    cash_idle=TOTAL;bs=[];lastadd=None;trough=None;armed=False;peak=TOTAL;mdd=0.;maxinv=0.;exposure=0.;bars=0;activebars=0;lastc=None;first=None;lastdate=None;dcaqty=0.;dcacash=TOTAL;starts=[]
    for j,(t,o,h,l,c,v) in enumerate(data):
        if t<start:continue
        if t>=end:break
        prev=data[j-1][4] if j else o;s=aligned[j];permit=allow(gate,s)
        daily=t.date()!=lastdate;lastdate=t.date()
        create=not bs
        if bs and len(bs)<adds+1:
            trough=min(trough,prev);armed=armed or prev<=lastadd*.9
            if trigger=='drop':create=prev<=lastadd*.9
            elif trigger=='gated_drop':create=armed and permit
            elif trigger=='rebound':create=armed and prev>=trough*1.03 and permit and s[1]
            elif trigger=='deep':create=prev<=lastadd*.85
        # Limit fills to 0.1% of observed bar notional, shared across batches.
        # A bar may have lower executable liquidity: this is only a ceiling, not an order book.
        limit=int(v*l*.001/SIZE)
        for b in bs:limit=b.bar(h,l,t,permit,limit,o,prev,sd,sl,daily)
        if create:
            cash_idle-=B;b=Batch(o,gap,init,cap,fee,t,strict);bs.append(b);lastadd=o;trough=o;armed=False;starts.append(t.isoformat())
            dcaqty+=B/((1+fee)*o*(1+SLIP));dcacash-=B
            if first is None:first=o
        cash=cash_idle+sum(b.cash for b in bs);q=sum(b.qty for b in bs);nav=cash+q*c
        peak=max(peak,nav);mdd=min(mdd,nav/peak-1);inv=q*c/nav;maxinv=max(maxinv,inv);exposure+=inv;bars+=1;activebars+=permit;lastc=c
        assert cash>=-1e-4
    assert bs
    cash=cash_idle+sum(b.cash for b in bs);q=sum(b.qty for b in bs);cost=sum(b.cost for b in bs)
    nav=cash+q*lastc;real=sum(b.real for b in bs);unreal=q*lastc-cost
    assert abs(nav-TOTAL-real-unreal)<1e-4
    # Indicative liquidation after last close, additional fee and slippage.
    liq=cash+q*lastc*(1-SLIP)*(1-fee)
    hold=TOTAL/((1+fee)*first*(1+SLIP))*lastc
    return dict(gap=gap,init_pct=init/2,gate=gate,adds=adds,trigger=trigger,cap=cap,stop_days=sd,stop_loss=sl,fee=fee,strict=strict,budget=TOTAL,nav=nav,ret=100*(nav/TOTAL-1),liq_ret=100*(liq/TOTAL-1),mdd=100*mdd,realized=real,unrealized=unreal,grid_profit=sum(b.grid for b in bs),fees=sum(b.fees for b in bs),roundtrips=sum(b.cycles for b in bs),buys=sum(b.buys for b in bs),sells=sum(b.sells for b in bs),stop_lots=sum(b.stop_lots for b in bs),stop_pnl=sum(b.stop_pnl for b in bs),batches=len(bs),deployed=len(bs)*B,avg_inventory=100*exposure/bars,max_inventory=100*maxinv,gate_open_pct=100*activebars/bars,hold=100*(hold/TOTAL-1),dca=100*((dcacash+dcaqty*lastc)/TOTAL-1),add_dates=';'.join(starts),bars=bars)
def configs():
    # Fixed rules are shared across coins; no asset-specific calibration.
    z=set()
    def add(gap,init,gate,adds=5,trigger='drop',cap=.8,sd=0,sl=.05,fee=FEE,strict=.0002):z.add((gap,init,gate,adds,trigger,cap,sd,sl,fee,strict))
    for gap,init,gate in itertools.product([.005,.01],[0,20,40,60],['none','ema','kalman']):add(gap,init,gate)
    for gap,init,gate in itertools.product([.005,.01],[0,20,60],['none','ema']):
        for adds in [0,3]:add(gap,init,gate,adds)
    for gap,init,gate in itertools.product([.005,.01],[0,20],['ema','kalman']):
        for trigger in ['gated_drop','rebound','deep']:add(gap,init,gate,trigger=trigger)
    for init,gate,cap in itertools.product([0,20],['none','ema'],[.2,.4,.6]):add(.01,init,gate,cap=cap)
    for init,gate,sd in itertools.product([0,20,60],['none','ema'],[7,30]):add(.01,init,gate,sd=sd)
    for init,gate in itertools.product([0,20],['none','ema','kalman']):
        add(.01,init,gate,fee=.001,strict=.0005)
        add(.005,init,gate,fee=.001,strict=.0005)
    return sorted(z)
def worker(coin):
    hour,miss=load(coin,60,True);fine,missfine=load(coin,5);sig=signal(hour)
    ha=align(hour,hour,sig);fa=align(fine,hour,sig)
    print('DATA',coin,len(hour),miss,len(fine),missfine,flush=True)
    periods=[('hist_A_135d',450,315,hour,ha),('hist_B_135d',315,180,hour,ha),('dev150',180,30,hour,ha),('full180',180,0,hour,ha),('recent30_60m',30,0,hour,ha),('recent30_5m',30,0,fine,fa)]
    rows=[];cc=configs()
    for label,a,b,data,aligned in periods:
        start=END-timedelta(days=a);end=END-timedelta(days=b)
        # Slice while retaining the previous completed candle for price decisions.
        ts=[x[0] for x in data];i=max(0,bisect_right(ts,start)-2);j=bisect_right(ts,end)
        ds=data[i:j];al=aligned[i:j]
        for cfg in cc:
            r=run(ds,al,start,end,cfg)
            rows.append(dict(coin=coin,period=label,**r))
        print('DONE',coin,label,len(cc),flush=True)
        f=ROOT/f'v2_{coin}_partial.csv'
        with f.open('w',newline='') as fp:
            w=csv.DictWriter(fp,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    return rows
def tests():
    t=datetime(2026,1,1)
    b=Batch(100000,.01,0,.8,.0005,t,.0002)
    assert b.qty==0 and b.cash==B
    b.bar(110000,97000,t,False,100,100000,100000,0,.05,False)
    assert b.buys==0
    b.bar(110000,97000,t,True,100,100000,100000,0,.05,False)
    assert b.buys>0 and b.sells==0
    b.bar(110000,100000,t+timedelta(hours=1),False,100,100000,100000,0,.05,False)
    assert b.sells>0
    assert abs(b.cash+b.cost-B-b.real)<1e-5
    b=Batch(100000,.01,20,.8,.0005,t,.0002)
    b.bar(80000,79000,t+timedelta(days=8),False,100,80000,80000,7,.05,True)
    assert b.stop_lots==20 and b.stop_pnl<0 and abs(b.qty)<1e-6
    assert abs(b.cash-B-b.real)<1e-5
    print('TESTS PASS',flush=True)
if __name__=='__main__':
    tests();print('CONFIGS',len(configs()),'RUNS',len(configs())*5*6,flush=True)
    with ProcessPoolExecutor(max_workers=4) as ex:
        rows=[r for block in ex.map(worker,['BTC','ETH','XRP','SOL','DOGE']) for r in block]
    with (ROOT/'grid_v2_results.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    print('COMPLETE',len(rows),flush=True)

