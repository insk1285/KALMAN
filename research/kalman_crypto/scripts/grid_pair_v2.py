"""Pairing experiment: no extra buy orders; ordinary inventory only."""
import csv,heapq,statistics as st,json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import grid_recovery as g
Base=g.Book
POLICY=(0,'near')
class PairBook(Base):
    def __init__(self,p,t,cfg,old):
        self.original=cfg;self.pairs={};self.window,self.policy=POLICY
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
        if self.rec_cash+g.SIZE*(1+fee)>g.B*cap+1e-6:return limit
        young=[];older=[]
        for i,z in self.held.items():
            if z[8]:continue
            seconds=(t-z[5]).total_seconds()
            if not z[4] and 0<=seconds<=self.window*3600:young.append((z[7],i))
            elif seconds>=age*86400:older.append((z[5],i))
        if not young or not older:return limit
        young.sort(reverse=(self.policy=='near'));older.sort()
        for _,i in older:
            if not young or self.rec_cash+g.SIZE*(1+fee)>g.B*cap+1e-6:break
            a=self.held.get(i)
            if not a or a[8]:continue
            jj=next((n for n,(p,j) in enumerate(young) if p<=a[7]*(1-drop)+1e-8),None)
            if jj is None:continue
            p,j=young.pop(jj);b=self.held[j]
            assert j!=i and not b[8]
            qq=a[0]+b[0];dd=a[1]+b[1];s=g.rp(dd/(qq*(1-fee)),self.old,True)
            assert s*qq*(1-fee)>=dd-1e-6
            self.held.pop(j);self.serial+=1;tok=self.serial
            self.held[i]=(qq,dd,a[2],s,a[4],a[5],tok,a[7],b[1],t)
            self.pairs[i]=(j,b[2],s)
            heapq.heappush(self.sell,(s,i,tok))
            self.started+=1;self.rec_cash+=b[1];self.rec_peak=max(self.rec_peak,self.rec_cash)
        assert len(self.idle)+len(self.held)+len(self.pairs)<=160
        return limit
# Matched controls; 17 predeclared variants. No per-coin tuning.
RULES=[
('fixed_control','fixed',0,0,.2,0,'near'),
('fixed_7d_5','fixed',7,.05,.2,0,'near'),
('fixed_7d_10','fixed',7,.10,.2,0,'near'),
('fixed_3d_5','fixed',3,.05,.2,0,'near'),
('fixed_3d_10','fixed',3,.10,.2,0,'near'),
('fixed_7d_5_24h','fixed',7,.05,.2,24,'near'),
('fixed_7d_10_24h','fixed',7,.10,.2,24,'near'),
('fixed_7d_5_72h','fixed',7,.05,.2,72,'near'),
('fixed_7d_10_72h','fixed',7,.10,.2,72,'near'),
('fixed_7d_5_deep','fixed',7,.05,.2,24,'deep'),
('fixed_7d_10_deep','fixed',7,.10,.2,24,'deep'),
('fixed_7d_5_cap10','fixed',7,.05,.1,0,'near'),
('fixed_7d_10_cap10','fixed',7,.10,.1,0,'near'),
('up_control','up',0,0,.2,0,'near'),
('up_7d_5','up',7,.05,.2,0,'near'),
('up_7d_5_24h','up',7,.05,.2,24,'near'),
('up_7d_10_24h','up',7,.10,.2,24,'near')]
PERIODS=['2024Q4','2025Q1','dev150','full180','recent30_5m','full450']
def worker(coin):
    global POLICY
    g.Book=PairBook
    out=[]
    for p,rows,old in g.prepare(coin):
        if p not in PERIODS:continue
        for name,mode,age,drop,cap,window,policy in RULES:
            POLICY=(window,policy)
            cfg=(.01,0,5,age,drop,cap,.0005,.0002,mode,'none')
            out.append(dict(coin=coin,period=p,rule=name,window_hours=window,match_policy=policy,**g.run(rows,old,cfg)))
        print('DONE',coin,p,len(RULES),flush=True)
        with (g.ROOT/f'pair_v2_{coin}_partial.csv').open('w',newline='') as f:
            wr=csv.DictWriter(f,fieldnames=out[0].keys());wr.writeheader();wr.writerows(out)
    return out
def main():
    print('RUNS',len(RULES)*len(PERIODS)*5,flush=True)
    with ProcessPoolExecutor(max_workers=5) as e:r=[z for a in e.map(worker,['BTC','ETH','XRP','SOL','DOGE']) for z in a]
    with (g.ROOT/'grid_pair_v2_results.csv').open('w',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=r[0].keys());wr.writeheader();wr.writerows(r)
    gr=defaultdict(list);idx={}
    for x in r:gr[x['period'],x['rule']].append(x);idx[x['period'],x['coin'],x['rule']]=x
    print('COMPLETE',len(r),'PNL_ERROR',max(abs(x['nav']-7200000-x['realized']-x['unrealized']) for x in r),flush=True)
    for name,mode,*_ in RULES:
        ctrl=mode+'_control'
        print('RULE',name)
        for p in PERIODS:
            v=gr[p,name];base=gr[p,ctrl]
            ds=[x['ret']-idx[p,x['coin'],ctrl]['ret'] for x in v]
            n=sum(x['rescue_started'] for x in v);closed=sum(x['rescue_closed'] for x in v)
            avg=lambda k:round(st.mean(x[k] for x in v),4)
            print(p,json.dumps(dict(ret=avg('ret'),delta=round(st.mean(ds),4),wins=sum(x>1e-8 for x in ds),mdd=avg('mdd'),grid=round(avg('grid_profit')),started=n,closed=closed,rate=round(100*closed/n,1) if n else None,inventory=avg('avg_inventory'),fees=round(avg('fees')),cash_peak=round(avg('rescue_cash_peak')))))
if __name__=='__main__':main()

