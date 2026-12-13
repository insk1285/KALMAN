"""Shared cash and shared inventory limits. Research only; no credentials/orders."""
import math,csv,json,statistics as st,itertools
from datetime import datetime,timedelta
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import grid_cross_study as g
import grid_cross_rotation as rot
import grid_profit_cleanup as cl
import grid_pair_v2 as pair
R=g.R; B=g.B; TOTAL=7200000.;SIZE=6000.; COINS=g.COINS
# Upbit KRW 2025-07-31 KST maintenance transition, model 02:00 KST.
CHANGE=datetime(2025,7,30,17)
def old_at(t):return t<CHANGE
def tick(p,old=False):
    a=[(2e6,1000),(1e6,500),(5e5,100),(1e5,50),(1e4,10),(1e3,1),(100,.1),(10,.01),(1,.001),(.1,.0001),(.01,.00001),(.001,.000001),(.0001,.0000001)] if old else [(1e6,1000),(5e5,500),(1e5,100),(5e4,50),(1e4,10),(5e3,5),(100,1),(10,.1),(1,.01),(.1,.001),(.01,.0001),(.001,.00001),(.0001,.000001),(.00001,.0000001)]
    for floor,s in a:
        if p>=floor:return s
    return .00000001
g.g.tick=tick
class Book(cl.CleanupBook):
    def __init__(self,p,t,gap,mode,levels,fee,strict):
        self.levels=levels;self.permit=True
        pair.POLICY=(0,'near');cl.CLEAN=(.5 if mode=='pair_clean' else 0.,7,.05)
        cfg=(gap,0,0,7 if mode!='plain' else 0,.05 if mode!='plain' else 0,.2,fee,strict,'fixed','ema')
        super().__init__(p,t,cfg,old_at(t))
    def ladder(self,ids,p):
        super().ladder(sorted(ids,reverse=True)[:self.levels],p)
    def reset(self,t,prev):
        if (t-self.reset_t).total_seconds()<86400 or abs(prev/self.anchor-1)<.02:return
        ids=list(self.idle);self.idle={};self.buy=[];self.ladder(ids,prev);self.anchor=prev;self.reset_t=t;self.resets+=1
    def prepare(self,t,prev):
        # Existing exits remain valid after policy change; new orders use new tick.
        was=self.old;self.old=old_at(t)
        if was!=self.old:
            ids=list(self.idle);self.idle={};self.buy=[];self.ladder(ids,prev);self.anchor=prev;self.reset_t=t;self.resets+=1
        else:self.reset(t,prev)
def grants(books,quotas,cap,style,score,prior,avail,debit):
    # Each grant is a reserved buy order. No intrabar high/low/volume can influence it.
    used={c:round(b.cost/debit) for c,b in books.items()}
    assert all(abs(books[c].cost-used[c]*debit)<1e-4 for c in books)
    left={c:min(len(b.idle),max(0,quotas[c]-used[c])) if c in prior else 0 for c,b in books.items()}
    out={c:0 for c in books}
    remain=max(0,cap-sum(used.values()))
    # Independent and matched pool: same per-coin slots, reserve independently.
    if style in ('isolated','matched'):
        for c in books:
            out[c]=min(left[c],max(0,int((avail[c]-B*.2+1e-7)/debit)),remain)
            remain-=out[c]
        return out
    # Reserve actual capital in addition to the per-book floor needed by inherited engine.
    # Order assignment is based on prior close distance or on previous 14d scores.
    remain=min(remain,max(0,int((avail['pool']-len(books)*B*.2+1e-7)/debit)))
    if remain>=sum(left.values()):return left
    choices=[]
    for c,b in books.items():
        if not left[c]:continue
        prices=sorted((z[0] for z in b.idle.values()),reverse=True)[:left[c]]
        for i,p in enumerate(prices):
            dist=max(0.,math.log(prior[c]/p))
            # Score emphasis is moderate, so low ranking coins still compete for near levels.
            weight=math.sqrt(max(.25,score.get(c,1.))) if style=='score' else 1.
            choices.append((dist/weight,COINS.index(c),i,c))
    for _,__,i,c in sorted(choices)[:remain]:out[c]+=1
    assert sum(out.values())<=remain
    return out
def run(period,prep,n,slots,gap,style,mode='pair_clean',fee=.0005,strict=.0002,participation=.001):
    data,times,reviews,_=prep
    weights=dict(zip(COINS[:4],[1]*4)) if n==4 else dict(zip(COINS,[2,1,1,1,1]))
    flex=style in ('distance','score');quotas={c:slots*w*(2 if flex else 1) for c,w in weights.items()}
    cap=n*slots;debit=SIZE*(1+fee)
    reserve=TOTAL-B*n;ledger={c:B*w for c,w in weights.items()};pool=B*n
    books={};marks={};score={c:1. for c in weights};peak=TOTAL;mdd=0.;invsum=0.;maxinv=0.;costsum=0.;peakcost=0.;maxres=0.;grant_sum=0.;blocked=0;filled=0;bars=0
    for t in times:
        if t in reviews:
            raw={c:reviews[t][c]['ridge_cross'] for c in weights};mean=st.mean(raw.values())
            score={c:v/max(mean,1e-8) for c,v in raw.items()}
        new=[]
        for c in weights:
            if c not in data or t not in data[c]:continue
            if c not in books:
                b=Book(data[c][t][1],t,gap,mode,quotas[c],fee,strict);b.cash=0.;books[c]=b;new.append(c)
        current={c:data[c][t] for c in books if t in data[c]}
        prior={c:z[-1] for c,z in current.items() if c not in new}
        for c in prior:books[c].prepare(t,prior[c])
        avail=ledger if style=='isolated' else ({c:pool/len(books) for c in books} if style=='matched' else {'pool':pool})
        # Matched pool uses identical quotas and sufficient common cash; handle scarce cash conservatively.
        if style=='matched':
            avail={c:pool/len(books) for c in books}
        grant=grants(books,quotas,cap,style,score,prior,avail,debit)
        cost_before=sum(b.cost for b in books.values());reserved=sum(grant.values())*debit
        assert cost_before+reserved<=cap*debit+1e-4
        maxres=max(maxres,reserved);grant_sum+=sum(grant.values())
        blocked+=sum(max(0,min(len(b.idle),quotas[c]-round(b.cost/debit))-grant[c]) for c,b in books.items() if c in prior)
        # Fund each order book BEFORE any bar's sells. No proceeds reused within that candle.
        funds={c:(B*.2+grant[c]*debit if grant[c] else 0.) for c in books}
        if style=='isolated':
            for c,b in books.items():
                assert funds[c]<=ledger[c]+1e-5
                ledger[c]-=funds[c];b.cash=funds[c]
        else:
            assert sum(funds.values())<=pool+1e-5
            pool-=sum(funds.values())
            for c,b in books.items():b.cash=funds[c]
        for c,z in current.items():
            _,o,h,l,p,v,prev=z;marks[c]=p
            if c in new:continue
            b=books[c];before=b.buys
            limit=int(v*l*participation/SIZE)
            b.bar(t,o,h,l,p,prev,limit,(grant[c]>0,))
            assert b.buys-before<=grant[c],(c,b.buys-before,grant[c])
            filled+=b.buys-before
        for c,b in books.items():
            if style=='isolated':ledger[c]+=b.cash
            else:pool+=b.cash
            b.cash=0.
        cost=sum(b.cost for b in books.values())
        assert cost<=cap*debit+1e-4
        inv=sum(b.qty*marks[c] for c,b in books.items());cash=reserve+(sum(ledger.values()) if style=='isolated' else pool)
        assert cash>=-1e-5
        nav=cash+inv;peak=max(peak,nav);mdd=min(mdd,nav/peak-1)
        invsum+=inv/nav;maxinv=max(maxinv,inv/nav);costsum+=cost;peakcost=max(peakcost,cost);bars+=1
    real=sum(b.real for b in books.values());unreal=inv-cost
    err=abs(nav-TOTAL-real-unreal);assert err<1e-4,(style,err)
    liq=cash+inv*.9995*(1-fee)
    return dict(period=period,n=n,slots=slots,gap=gap,style=style,mode=mode,fee=fee,strict=strict,participation=participation,nav=nav,liq_ret=100*(liq/TOTAL-1),ret=100*(nav/TOTAL-1),mdd=100*mdd,realized=real,unrealized=unreal,grid=sum(b.grid for b in books.values()),cycles=sum(b.cycles for b in books.values()),buys=filled,fees=sum(b.fees for b in books.values()),buy_turnover=filled*SIZE/TOTAL,avg_inventory=100*invsum/bars,max_inventory=100*maxinv,avg_cost=costsum/bars,peak_cost=peakcost,inventory_cap=cap*debit,ending_cost=cost,aged_lots=sum((times[-1]-z[5]).total_seconds()>=7*86400 for b in books.values() for z in b.held.values()),paired=sum(b.started for b in books.values()),recovered=sum(b.closed for b in books.values()),peak_reserved=maxres,grant_avg=grant_sum/bars,unfunded_avg=blocked/bars,pnl_error=err,coin_buys=json.dumps({c:b.buys for c,b in books.items()}),coin_cost=json.dumps({c:round(b.cost) for c,b in books.items()}))
PERIODS=rot.PERIODS+[('recent21m',g.END-timedelta(days=21),g.END,'cross_21d_1m','60m_465d',False,1)]
def prep21(p):
    # 1m file begins exactly at test start, use previous completed hourly close.
    name,start,end,fn,hfn,old,unit=p
    data={};hist={}
    from bisect import bisect_left
    for c in COINS:
        a=g.read(R/f'{c}_{fn}.csv');h=g.read(R/f'{c}_{hfn}.csv');ts=[z[0] for z in h];i=bisect_left(ts,start);prev=h[i-1][4]
        data[c]={z[0]:(*z,a[k-1][4] if k else prev) for k,z in enumerate(a) if start<=z[0]<end};hist[c]=(h,ts)
    times=sorted(set(t for a in data.values() for t in a));F=json.loads((R/'grid_cross_predict_frozen.json').read_text())['models'];reviews={};at=start
    import grid_cross_predict as pr
    while at<end:
        scores={}
        for c,(h,ts) in hist.items():
            lo=bisect_left(ts,at-timedelta(days=14));hi=bisect_left(ts,at)
            if hi-lo>=14*24*.98:scores[c]=pr.scores(g.feature(h[lo:hi],14),F)
        if len(scores)==5:
            k=bisect_left(times,at)
            if k<len(times):reviews[times[k]]=scores
        at+=timedelta(days=14)
    return data,times,reviews,False
def worker(p):
    prep=prep21(p) if p[0]=='recent21m' else rot.prepare(p)
    out=[]
    # Primary matched control and shared allocation: same total cost and simultaneous reservation cap.
    for n,style,gap,slots in itertools.product([4,6],['isolated','matched','distance','score'],[.01,.015,.02],[12,24]):
        if style=='matched' and (gap!=.015 or slots!=24):continue
        if p[0]=='recent21m' and (slots!=24 or gap==.01):continue
        out.append(run(p[0],prep,n,slots,gap,style))
    for style,mode in itertools.product(['isolated','distance','score'],['plain','pair']):
        out.append(run(p[0],prep,4,24,.015,style,mode=mode))
    for style in ['isolated','distance','score']:
        out.append(run(p[0],prep,4,24,.015,style,fee=.001,strict=.0015,participation=.0001))
    # Matched pooled and isolated should agree exactly on common constraints.
    for z in out:
        if z['style']=='matched':
            b=next(x for x in out if all(x[k]==z[k] for k in ['n','slots','gap','mode','fee','strict','participation']) and x['style']=='isolated')
            assert abs(z['nav']-b['nav'])<1e-5,(p[0],z['n'],z['nav'],b['nav'])
    g.write(f'grid_pool_{p[0]}_partial.csv',out)
    print('DONE',p[0],len(out),'PNL_ERR',max(x['pnl_error'] for x in out),flush=True);return out
def tests():
    t=datetime(2026,1,1);b=Book(100000,t,.015,'pair_clean',24,.0005,.0002)
    assert len(b.idle)==24 and b.qty==0
    b.cash=B*.2+6003.;b.bar(t+timedelta(hours=1),100000,100000,70000,75000,100000,1000,(True,))
    assert b.buys==1 and abs(b.cost-6003)<1e-7
    assert abs(b.cash+b.cost-(B*.2+6003.))<1e-5
    assert tick(75000,True)==10 and tick(75000,False)==50
    print('TESTS_PASS',flush=True)
if __name__=='__main__':
    tests()
    with ProcessPoolExecutor(max_workers=5) as ex:r=[x for a in ex.map(worker,PERIODS) for x in a]
    g.write('grid_pool_results.csv',r)
    print('COMPLETE',len(r),'PNL_ERR',max(x['pnl_error'] for x in r),flush=True)
    for x in r:
        if x['slots']==24 and x['gap']==.015 and x['mode']=='pair_clean':
            print('POOL',x['period'],x['n'],x['style'],x['fee'],round(x['liq_ret'],5),round(x['mdd'],5),x['cycles'],round(x['buy_turnover'],4),round(x['avg_inventory'],4),round(x['peak_cost']),round(x['ending_cost']),round(x['unfunded_avg'],3),flush=True)

