"""Use normal grid purchases for pairing; do not send extra recovery orders."""
import csv,heapq,statistics as st,json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import grid_recovery as g
Base=g.Book
class PairBook(Base):
    def __init__(self,p,t,cfg,old):
        self.original=cfg;self.pairs={}
        gap,init,adds,age,drop,cap,fee,strict,mode,gate=cfg
        super().__init__(p,t,(gap,init,adds,0,0,cap,fee,strict,mode,gate),old)
    def bar(self,t,o,h,l,c,prev,limit,sig):
        limit=super().bar(t,o,h,l,c,prev,limit,sig)
        gap,init,adds,age,drop,cap,fee,strict,mode,gate=self.original
        for i,(j,b,s) in list(self.pairs.items()):
            if i not in self.held:
                p2=g.rp(min(b,s/(1+gap),prev/(1+gap)),self.old)
                self.add(j,p2,g.rp(p2*(1+gap),self.old,True))
                del self.pairs[i]
        if not age:return limit
        older=sorted((z[5],i) for i,z in self.held.items() if not z[8] and (t-z[5]).total_seconds()>=age*86400)
        new=sorted((z[7],i) for i,z in self.held.items() if not z[8] and z[5]==t and not z[4])
        for _,i in older:
            a=self.held.get(i)
            if not a or a[8]:continue
            choices=[(p,j) for p,j in new if j in self.held and not self.held[j][8] and p<=a[7]*(1-drop)+1e-8]
            if not choices:continue
            p,j=max(choices)
            b=self.held[j]
            if self.rec_cash+b[1]>g.B*cap+1e-6:continue
            qq=a[0]+b[0];dd=a[1]+b[1];s=g.rp(dd/(qq*(1-fee)),self.old,True)
            assert s*qq*(1-fee)>=dd-1e-6
            self.held.pop(j)
            self.serial+=1;tok=self.serial
            self.held[i]=(qq,dd,a[2],s,a[4],a[5],tok,a[7],b[1],t)
            self.pairs[i]=(j,b[2],s)
            heapq.heappush(self.sell,(s,i,tok))
            self.started+=1;self.rec_cash+=b[1];self.rec_peak=max(self.rec_peak,self.rec_cash)
        assert len(self.idle)+len(self.held)+len(self.pairs)<=160
        return limit
def w(coin):
    g.Book=PairBook;ans=[]
    for p,rows,old in g.prepare(coin):
        for mode in ['fixed','up']:
            for age,drop in [(0,0),(7,.05),(7,.1),(14,.05),(14,.1)]:
                cfg=(.01,0,5,age,drop,.2,.0005,.0002,mode,'none')
                ans.append(dict(coin=coin,period=p,**g.run(rows,old,cfg)))
    return ans
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=4) as e:r=[z for a in e.map(w,['BTC','ETH','XRP','SOL','DOGE']) for z in a]
    with (g.ROOT/'grid_pair_existing_results.csv').open('w',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=r[0].keys());wr.writeheader();wr.writerows(r)
    gr=defaultdict(list)
    for x in r:gr[x['period'],x['mode'],x['age'],x['drop']].append(x)
    print('PAIR COMPLETE',len(r))
    for (p,m,a,d),v in gr.items():
        if p not in ['2024Q4','2025Q1','full180','recent30_5m','full450']:continue
        n=sum(x['rescue_started'] for x in v);closed=sum(x['rescue_closed'] for x in v)
        avg=lambda k:round(st.mean(x[k] for x in v),3)
        print(p,m,a,d,json.dumps(dict(ret=avg('ret'),mdd=avg('mdd'),grid=round(avg('grid_profit')),started=n,closed=closed,rate=round(100*closed/n,1) if n else None,rec_unreal=round(avg('rescue_unreal')),inventory=avg('avg_inventory'),pos=sum(x['ret']>0 for x in v))))
    print('PNL_ERROR',max(abs(x['nav']-7200000-x['realized']-x['unrealized']) for x in r))

