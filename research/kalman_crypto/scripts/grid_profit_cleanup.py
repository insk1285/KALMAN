"""Research: profit-funded inventory cleanup, no real orders."""
import csv, math, heapq, statistics as st, json
from concurrent.futures import ProcessPoolExecutor
from collections import defaultdict
import grid_recovery as g
import grid_pair_v2 as pair
R=g.ROOT
# Correct historical tick table against Upbit 2025-07-31 notice.
def tick(p,old=False):
    a=[(2e6,1000),(1e6,500),(5e5,100),(1e5,50),(1e4,10),(1e3,1),(100,.1),(10,.01),(1,.001),(.1,.0001),(.01,.00001),(.001,.000001),(.0001,.0000001)] if old else [(1e6,1000),(5e5,500),(1e5,100),(5e4,50),(1e4,10),(5e3,5),(100,1),(10,.1),(1,.01),(.1,.001),(.01,.0001),(.001,.00001),(.0001,.000001),(.00001,.0000001)]
    for floor,t in a:
        if p>=floor:return t
    return .00000001
g.tick=tick
CLEAN=(0.,7,.05)
class CleanupBook(pair.PairBook):
    def __init__(self,p,t,cfg,old):
        super().__init__(p,t,cfg,old)
        self.share,self.clean_age,self.clean_drop=CLEAN
        self.clean_loss=0.;self.clean_count=0;self.clean_orders=0;self.clean_cost=0.;self.clean_day=None
    def bar(self,t,o,h,l,c,prev,limit,sig):
        # At the first available candle each UTC day, use profit realized before it.
        # Only unpaired stale lots; no additional purchases. Combined market sale >= KRW 5000.
        gross_profit=self.real+self.clean_loss
        credit=max(0.,self.share*gross_profit-self.clean_loss)
        net_credit=0.;released=[];chosen=[]
        day=t.date();newday=day!=self.clean_day;self.clean_day=day
        if newday and credit>0 and limit>0:
            fee=self.original[6];px=o*.9995
            avail=credit;amount=0.
            cand=sorted((z[5],i) for i,z in self.held.items() if not z[8] and (t-z[5]).total_seconds()>=self.clean_age*86400 and prev<=z[7]*(1-self.clean_drop))
            for _,i in cand:
                z=self.held[i];gross=z[0]*px;loss=z[1]-gross*(1-fee)
                if loss<=0 or loss>avail+1e-8 or amount+gross>limit*g.SIZE:continue
                chosen.append((i,z,gross,loss));amount+=gross;avail-=loss
            if amount>=5000:
                for i,z,gross,loss in chosen:
                    q,cost,b,s,seed,bt,tok,entry,rd,rt=self.held.pop(i)
                    net=gross*(1-fee);net_credit+=net
                    self.qty-=q;self.cost-=cost;self.real-=loss;self.fees+=gross*fee
                    self.clean_loss+=loss;self.clean_count+=1;self.clean_cost+=cost
                    # Return idle slot below both original entry and prior close.
                    p2=g.rp(min(b,prev/(1+self.gap)),self.old)
                    released.append((i,p2,g.rp(p2*(1+self.gap),self.old,True)))
                self.sells+=1;self.clean_orders+=1
                limit-=math.ceil(amount/g.SIZE-1e-10)
                assert self.clean_loss<=self.share*gross_profit+1e-6
        # Sale proceeds and freed slots cannot fund new orders in the same candle.
        limit=super().bar(t,o,h,l,c,prev,limit,sig)
        self.cash+=net_credit
        for i,b,s in released:self.add(i,b,s)
        assert self.cash>=-1e-5
        return limit
RULES=[]
for pairing in [False,True]:
    RULES.append((pairing,0.,7,.05))
    for share in [.25,.5,1.]:
        RULES.append((pairing,share,7,.05))
    RULES.extend([(pairing,.5,3,.05),(pairing,.5,14,.05),(pairing,.5,7,.10)])
PERIODS=['2024Q4','2025Q1','hist_A','hist_B','dev150','full180','recent30_5m','full450']
def rule_id(q):return ('pair' if q[0] else 'grid')+'_'+str(q[1])+'_'+str(q[2])+'_'+str(q[3])
def cfg(rule,adds=5):
    pairing,share,age,drop=rule
    return (.01,0,adds,7 if pairing else 0,.05 if pairing else 0,.2,.0005,.0002,'fixed','none')
def run_one(rows,old,rule,adds=5):
    global CLEAN
    CLEAN=rule[1:];pair.POLICY=(0,'near');g.Book=CleanupBook
    config=cfg(rule,adds);books=[]
    # Capture books created by the existing run, without changing its execution/accounting.
    class Capture(CleanupBook):
        def __init__(self,*a,**kw):
            super().__init__(*a,**kw);books.append(self)
    g.Book=Capture
    x=g.run(rows,old,config)
    x.update(clean_count=sum(b.clean_count for b in books),clean_loss=sum(b.clean_loss for b in books),clean_cost=sum(b.clean_cost for b in books),clean_orders=sum(b.clean_orders for b in books))
    return x
def single_worker(coin):
    out=[]
    for period,rows,old in g.prepare(coin):
        for rule in RULES:out.append(dict(coin=coin,period=period,rule=rule_id(rule),pairing=rule[0],share=rule[1],clean_age=rule[2],clean_drop=rule[3],**run_one(rows,old,rule)))
        print('SINGLE',coin,period,len(RULES),flush=True)
    return out
def write(name,rows):
    with (R/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
def summarize_single(r):
    ix={(x['coin'],x['period'],x['rule']):x for x in r}
    print('SINGLE_COMPLETE',len(r),'PNL_ERROR',max(abs(x['nav']-7200000-x['realized']-x['unrealized']) for x in r),flush=True)
    for rule in RULES:
        rid=rule_id(rule);base=rule_id((rule[0],0.,7,.05))
        for period in ['2024Q4','2025Q1','full180','recent30_5m','full450']:
            v=[x for x in r if x['rule']==rid and x['period']==period]
            a=lambda k:round(st.mean(x[k] for x in v),4)
            ds=[x['ret']-ix[x['coin'],period,base]['ret'] for x in v]
            print('RESULT',rid,period,json.dumps(dict(ret=a('ret'),delta=round(st.mean(ds),4),mdd=a('mdd'),grid=round(a('grid_profit')),clean_count=a('clean_count'),clean_loss=round(a('clean_loss')),clean_cost=round(a('clean_cost')),realized=round(a('realized')),unrealized=round(a('unrealized')),inventory=a('avg_inventory'),win=sum(x>1e-8 for x in ds))),flush=True)
        blocks={'2024Q4','2025Q1','hist_A','hist_B','dev150','recent30_5m'}
        v=[x for x in r if x['rule']==rid and x['period'] in blocks]
        ds=[x['ret']-ix[x['coin'],x['period'],base]['ret'] for x in v]
        print('ROBUST',rid,len(ds),sum(x>1e-8 for x in ds),sum(x<-1e-8 for x in ds),round(st.mean(ds),5),flush=True)
def tests():
    assert tick(220000,True)==50 and tick(220000,False)==100
    from datetime import datetime,timedelta
    global CLEAN
    CLEAN=(.5,7,.05);b=CleanupBook(100000,datetime(2026,1,1),cfg((False,.5,7,.05)),False)
    t=datetime(2026,1,1);b.take(999,100000,101000,100000,t);b.idle={};b.buy=[]
    b.cash+=1000;b.real+=1000
    b.bar(t+timedelta(days=8),94000,94000,94000,94000,94000,10,(True,True))
    assert b.clean_count==1 and b.clean_loss<=500 and abs(b.cash+b.cost-g.B-b.real)<1e-5
    print('TESTS PASS',flush=True)
if __name__=='__main__':
    tests();print('RUNS',len(RULES)*5*8,flush=True)
    with ProcessPoolExecutor(max_workers=5) as ex:r=[x for a in ex.map(single_worker,['BTC','ETH','XRP','SOL','DOGE']) for x in a]
    write('grid_profit_cleanup_results.csv',r);summarize_single(r)

