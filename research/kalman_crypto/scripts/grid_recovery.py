"""Break-even recovery grid: historical research only. No credentials/orders."""
import os,csv,math,heapq,itertools,statistics as st
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ProcessPoolExecutor
from collections import defaultdict
from bisect import bisect_right
import grid_v2 as v2
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
B=1200000.; TOTAL=7200000.; SIZE=6000.; END=v2.END
def tick(p,old=False):
    a=[(2e6,1000),(1e6,500),(5e5,100),(1e5,50),(1e4,10),(1e3,1),(100,.1),(10,.01),(1,.001),(.1,.0001),(.01,.00001),(.001,.000001)] if old else [(1e6,1000),(5e5,500),(1e5,100),(5e4,50),(1e4,10),(5e3,5),(100,1),(10,.1),(1,.01),(.1,.001),(.01,.0001),(.001,.00001)]
    for fl,t in a:
        if p>=fl:return t
    return .00000001
def rp(p,old,up=False):
    t=tick(p,old);x=round((math.ceil(p/t-1e-10) if up else math.floor(p/t+1e-10))*t,10)
    t=tick(x,old);return round((math.ceil(x/t-1e-10) if up else math.floor(x/t+1e-10))*t,10)
class Book:
    def __init__(self,p,t,cfg,old):
        gap,init,adds,age,drop,rcap,fee,strict,mode,gate=cfg
        self.cfg=cfg;self.old=old;self.anchor=p;self.reset_t=t;self.gap=gap;self.fee=fee
        self.cash=B;self.qty=self.cost=self.real=self.grid=self.fees=self.rec_real=self.rec_cash=self.rec_peak=self.rec_wait=0.
        self.cycles=self.buys=self.sells=self.started=self.closed=self.resets=0
        self.idle={};self.held={};self.buy=[];self.sell=[];self.serial=0
        px=p*1.0005
        for i in range(init):
            b=rp(px*(1+gap)**i,old);s=rp(px*(1+gap)**(i+1),old,True)
            self.take(i,px,s,b,t,True)
        self.ladder(list(range(-(160-init),0)),p)
    def add(self,i,b,s):
        if b<=0 or s<=b:return
        self.serial+=1;tok=self.serial;self.idle[i]=(b,s,tok);heapq.heappush(self.buy,(-b,i,tok))
    def ladder(self,ids,p):
        last=p
        for j,i in enumerate(sorted(ids,reverse=True),1):
            b=rp(min(p/(1+self.gap)**j,last-tick(last,self.old)),self.old)
            if b<=0:break
            self.add(i,b,rp(b*(1+self.gap),self.old,True));last=b
    def take(self,i,p,s,b,t,seed=False):
        cost=SIZE*(1+self.fee);q=SIZE/p
        assert self.cash>=cost-1e-5
        self.cash-=cost;self.qty+=q;self.cost+=cost;self.fees+=SIZE*self.fee;self.buys+=1
        self.serial+=1;tok=self.serial
        # qty,cost,reentry,target,seed,origin date,token,entry price,rescue spend,rescue date
        self.held[i]=(q,cost,b,s,seed,t,tok,p,0.,None);heapq.heappush(self.sell,(s,i,tok))
    def reset(self,t,prev):
        mode=self.cfg[-2]
        if mode=='fixed' or (t-self.reset_t).total_seconds()<21600:return
        if prev<self.anchor*1.02:return
        ids=list(self.idle);self.idle={};self.buy=[];self.ladder(ids,prev);self.anchor=prev;self.reset_t=t;self.resets+=1
    def bar(self,t,o,h,l,c,prev,limit,sig):
        gap,init,adds,age,drop,rcap,fee,strict,mode,gate=self.cfg
        self.reset(t,prev)
        startcash=self.cash;startcost=self.cost;startrec=self.rec_cash;pending=[]
        while limit>0 and self.sell:
            s,i,tok=self.sell[0];z=self.held.get(i)
            if z is None or z[6]!=tok:heapq.heappop(self.sell);continue
            if h<s*(1+strict) or h<s+tick(s,self.old)-1e-8:break
            q,d,b,s,seed,bt,tok,entry,rd,rt=z;gross=q*s;units=math.ceil(gross/SIZE-1e-10)
            if units>limit:break
            heapq.heappop(self.sell);self.held.pop(i)
            assert gross>=5000
            net=gross*(1-fee)-d
            self.cash+=gross*(1-fee);self.qty-=q;self.cost-=d;self.real+=net;self.fees+=gross*fee;self.sells+=1;limit-=units
            if rd:
                assert net>=-1e-6,(net,s,q,d)
                self.rec_cash-=rd;self.rec_real+=net;self.closed+=1;self.rec_wait+=(t-rt).total_seconds()/86400
            elif not seed:self.cycles+=1;self.grid+=net
            # Recovery cannot reenter above the liquidation level. Trailing orders use prior close.
            p2=b
            if rd:p2=min(p2,s/(1+gap))
            if mode!='fixed':p2=min(p2,prev/(1+gap))
            p2=rp(p2,self.old);pending.append((i,p2,rp(p2*(1+gap),self.old,True)))
        debit=SIZE*(1+fee)
        # Recovery orders: same size as original; one rescue max; eligible at start of candle.
        # Prefer oldest eligible positions; no same-bar re-sale of rescued positions.
        if age and limit>0 and startrec+debit<=B*rcap+1e-6 and startcost+debit<=B*.8+1e-6 and startcash-debit>=B*.2-1e-6:
            eligible=[]
            for i,z in self.held.items():
                q,d,b,s,seed,bt,tok,entry,rd,rt=z
                if rd or (t-bt).total_seconds()<age*86400:continue
                threshold=rp(entry*(1-drop),self.old)
                if threshold>0 and l<=threshold*(1-strict) and l<=threshold-tick(threshold,self.old)+1e-8:
                    eligible.append((bt,i,threshold))
            for _,i,p in sorted(eligible):
                if limit<=0 or startrec+debit>B*rcap+1e-6 or startcost+debit>B*.8+1e-6 or startcash-debit<B*.2-1e-6:break
                q,d,b,s,seed,bt,tok,entry,rd,rt=self.held[i]
                # Limit fill at the threshold, even if market opens below it; no favorable gap assumption.
                nq=SIZE/p;qq=q+nq;dd=d+debit;target=rp(dd/(qq*(1-fee)),self.old,True)
                assert target*qq*(1-fee)>=dd-1e-6
                self.cash-=debit;self.qty+=nq;self.cost+=debit;self.fees+=SIZE*fee;self.buys+=1
                self.serial+=1;tok=self.serial
                self.held[i]=(qq,dd,b,target,seed,bt,tok,entry,debit,t);heapq.heappush(self.sell,(target,i,tok))
                self.started+=1;self.rec_cash+=debit;self.rec_peak=max(self.rec_peak,self.rec_cash)
                startcash-=debit;startcost+=debit;startrec+=debit;limit-=1
        # Normal buy orders. Reserve cash for recovery and use previous signal only.
        permit=gate=='none' or (gate=='ema' and sig[0])
        while permit and limit>0 and self.buy and startcash-debit>=B*.2-1e-6 and startcost+debit<=B*.8+1e-6:
            nb,i,tok=self.buy[0];b=-nb;z=self.idle.get(i)
            if z is None or z[2]!=tok:heapq.heappop(self.buy);continue
            if l>b*(1-strict) or l>b-tick(b,self.old)+1e-8:break
            heapq.heappop(self.buy);b,s,_=self.idle.pop(i);self.take(i,b,s,b,t)
            startcash-=debit;startcost+=debit;limit-=1
        for i,b,s in pending:self.add(i,b,s)
        assert self.cash>=-1e-5 and self.qty>=-1e-6 and self.rec_cash>=-1e-5
        return limit
def read(coin,kind):
    fn=f'{coin}_60m_2024Q4_2025Q1.csv' if kind=='old' else f'{coin}_60m_465d.csv' if kind=='hour' else f'{coin}_5m.csv'
    with (ROOT/fn).open() as f:a=[(datetime.fromisoformat(x['time']),*[float(x[k]) for k in ('open','high','low','close','volume')]) for x in csv.DictReader(f)]
    assert all(a[i][0]>a[i-1][0] for i in range(1,len(a)))
    assert all(0<l<=min(o,c)<=max(o,c)<=h and v>0 for _,o,h,l,c,v in a)
    return a
def prepare(coin):
    old=read(coin,'old');hour=read(coin,'hour');fine=read(coin,'fine')
    ao=v2.align(old,old,v2.signal(old));ah=v2.align(hour,hour,v2.signal(hour));af=v2.align(fine,hour,v2.signal(hour))
    defs=[('2024Q4',old,ao,datetime(2024,10,1),datetime(2025,1,1),True),('2025Q1',old,ao,datetime(2025,1,1),datetime(2025,4,1),True),('hist_A',hour,ah,END-timedelta(days=450),END-timedelta(days=315),False),('hist_B',hour,ah,END-timedelta(days=315),END-timedelta(days=180),False),('dev150',hour,ah,END-timedelta(days=180),END-timedelta(days=30),False),('full180',hour,ah,END-timedelta(days=180),END,False),('recent30_5m',fine,af,END-timedelta(days=30),END,False),('full450',hour,ah,END-timedelta(days=450),END,False)]
    out=[]
    for label,a,sig,start,end,older in defs:
        ts=[x[0] for x in a];i=bisect_right(ts,start)-1;j=bisect_right(ts,end)
        rows=[];prev=a[max(0,i-1)][4]
        for k in range(i,j):
            t,o,h,l,c,v=a[k]
            if start<=t<end:rows.append((t,o,h,l,c,v,prev,sig[k]))
            prev=c
        out.append((label,rows,older))
    return out
def run(rows,old,cfg):
    gap,init,adds,age,drop,rcap,fee,strict,mode,gate=cfg
    cash_idle=TOTAL;books=[];peak=TOTAL;mdd=0.;avg=0.;maxinv=0.;rpeak=0.;lastadd=None;first=None
    for t,o,h,l,c,v,prev,sig in rows:
        activate=not books or (len(books)<adds+1 and prev<=lastadd*.9)
        limit=int(v*l*.001/SIZE)
        for b in books:limit=b.bar(t,o,h,l,c,prev,limit,sig)
        if activate:
            books.append(Book(o,t,cfg,old));cash_idle-=B;lastadd=o
            if first is None:first=o
        cash=cash_idle+sum(b.cash for b in books);q=sum(b.qty for b in books);nav=cash+q*c
        peak=max(peak,nav);mdd=min(mdd,nav/peak-1);inv=q*c/nav;avg+=inv;maxinv=max(maxinv,inv)
        rpeak=max(rpeak,sum(b.rec_cash for b in books));assert cash>=-1e-4
    real=sum(b.real for b in books);cost=sum(b.cost for b in books);unreal=q*c-cost
    assert abs(nav-TOTAL-real-unreal)<1e-4
    recover=sum(b.started for b in books);closed=sum(b.closed for b in books)
    rec_unreal=sum(z[0]*c-z[1] for b in books for z in b.held.values() if z[8])
    rec_pending=sum(z[8]>0 for b in books for z in b.held.values())
    assert rec_pending==recover-closed
    liq=cash+q*c*(1-.0005)*(1-fee)
    return dict(gap=gap,init_pct=init/2,adds=adds,age=age,drop=drop,rcap=rcap,fee=fee,strict=strict,mode=mode,gate=gate,ret=(nav/TOTAL-1)*100,liq_ret=(liq/TOTAL-1)*100,mdd=mdd*100,nav=nav,realized=real,unrealized=unreal,grid_profit=sum(b.grid for b in books),fees=sum(b.fees for b in books),cycles=sum(b.cycles for b in books),rescue_started=recover,rescue_closed=closed,rescue_pending=rec_pending,rescue_pnl=sum(b.rec_real for b in books),rescue_unreal=rec_unreal,rescue_cash_peak=rpeak,rescue_wait_days=sum(b.rec_wait for b in books)/max(1,closed),batches=len(books),avg_inventory=100*avg/len(rows),max_inventory=100*maxinv,resets=sum(b.resets for b in books),hold=(c/first/((1+fee)*1.0005)-1)*100)
def configs():
    cc=set()
    # Matched baseline for every combination. Focus 7/14/30 day age, -5/-10%, one rescue.
    for mode,gap,init,adds in itertools.product(['fixed','up'],[.005,.01],[0,20],[0,5]):
        for age,drop in [(0,0),(7,.05),(7,.1),(14,.05),(14,.1),(30,.05),(30,.1)]:
            cc.add((gap,init,adds,age,drop,.2,.0005,.0002,mode,'none'))
    # Exposure caps, and fee+fill sensitivity on the core setup; no grid tuning.
    for age,drop,cap in itertools.product([7,14],[.05,.1],[.1,.3]):
        cc.add((.01,0,5,age,drop,cap,.0005,.0002,'fixed','none'))
    for mode in ['fixed','up']:
        for age,drop in [(0,0),(7,.05),(7,.1)]:
            cc.add((.01,0,5,age,drop,.2,.001,.0005,mode,'none'))
            cc.add((.01,0,5,age,drop,.2,.0005,.0002,mode,'ema'))
    return sorted(cc)
def worker(coin):
    out=[];cc=configs()
    for label,rows,old in prepare(coin):
        for cfg in cc:out.append(dict(coin=coin,period=label,**run(rows,old,cfg)))
        print('DONE',coin,label,len(cc),flush=True)
        with (ROOT/f'recovery_{coin}_partial.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=out[0].keys());w.writeheader();w.writerows(out)
    return out
def tests():
    t=datetime(2026,1,1);cfg=(.01,0,0,7,.05,.2,.0005,.0002,'fixed','none')
    b=Book(100000,t,cfg,False)
    b.take(999,100000,101000,100000,t)
    b.bar(t+timedelta(days=6),95000,97000,94000,95000,95000,1,(True,True))
    assert not b.started
    # Isolate the original lot, prevent normal grid from complicating this unit test.
    b.idle={};b.buy=[]
    b.bar(t+timedelta(days=7),95000,97000,94000,95000,95000,1,(True,True))
    assert b.started==1 and b.closed==0
    z=b.held[999];assert z[8]>0
    b.bar(t+timedelta(days=8),90000,93000,89000,90000,90000,1,(True,True))
    assert b.started==1 and b.closed==0
    s=z[3];b.bar(t+timedelta(days=9),s,s*1.01,s*.99,s,s,10,(True,True))
    assert b.closed==1 and b.rec_real>=0 and abs(b.rec_cash)<1e-6
    assert abs(b.cash+b.cost-B-b.real)<1e-6
    print('TESTS PASS',flush=True)
if __name__=='__main__':
    tests();print('CONFIGS',len(configs()),'TOTAL',len(configs())*5*8,flush=True)
    with ProcessPoolExecutor(max_workers=4) as ex:rows=[r for block in ex.map(worker,['BTC','ETH','XRP','SOL','DOGE']) for r in block]
    with (ROOT/'grid_recovery_results.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    print('COMPLETE',len(rows),flush=True)

