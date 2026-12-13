"""Variable-notional Adaptive Grid. Historical simulation, no account access or live orders."""
import csv,math,json,statistics as st
from collections import Counter,defaultdict
from datetime import timedelta
from concurrent.futures import ProcessPoolExecutor
import grid_order_v4 as v
import grid_cross_study as g
R=v.R;B=v.B;S=v.SIZE;TOTAL=7200000.;DAY=timedelta(days=1);END=v.END;COINS=v.ALL
rp=g.g.rp;tick=g.g.tick;old_at=v.o.pool.old_at
RULES=['fixed6','fixed12','fixed24','prob_size','market_size','inventory_size','combined_size','gap_only','adaptive_all']
PROFILES={'base':(.0005,.0002,.001),'strict':(.001,.0015,.0001)}
def regime(f):
    if f is None:return 'unknown'
    _,a=f;r3,r24,r72,r168,rv24,rv72,er72,dd72,dev72=a
    if r168<=-.12 or r24<=-.05:return 'sharp_down'
    if r168<-.04:return 'down'
    if r168>=.12 or r24>=.06:return 'sharp_up'
    if r168>.04:return 'up'
    return 'volatile_flat' if rv24>=.02 else 'quiet_flat'
def size_for(rule,p,r,cost_units,global_units,cap):
    if rule=='fixed12':return 2
    if rule=='fixed24':return 4
    if rule in ('fixed6','gap_only'):return 1
    prob=4 if p>=.99 else 2 if p>=.98 else 1
    market=4 if r=='up' else 2 if r=='volatile_flat' else 1
    inventory=4 if cost_units<4 and global_units<cap*.25 else 2 if cost_units<8 and global_units<cap*.50 else 1
    if rule=='prob_size':return prob
    if rule=='market_size':return market
    if rule=='inventory_size':return inventory
    return min(prob,market,inventory)
def plan_gap(rule,r):return .015 if rule in ('gap_only','adaptive_all') and r=='quiet_flat' else .02
def cutoff(rule,r):
    if rule!='adaptive_all':return .97
    if r in ('sharp_down','unknown'):return 1.
    if r in ('down','sharp_up'):return .985
    return .97
class Book:
    def __init__(self,p,t):
        self.old=old_at(t);self.anchor=p;self.reset_t=t;self.gap=.02
        self.idle={};self.held={};self.units=0;self.qty=0.;self.cost=0.;self.real=0.;self.fees=0.;self.grid=0.;self.buys=0;self.cycles=0;self.units_bought=0;self.units_sold=0;self.switches=0;self.ladder(list(range(-24,0)),p)
    def add(self,i,b,s):
        if b>0 and s>b:self.idle[i]=(b,s)
    def ladder(self,ids,p):
        last=p
        for j,i in enumerate(sorted(ids,reverse=True),1):
            b=rp(min(p/(1+self.gap)**j,last-tick(last,self.old)),self.old)
            if b<=0:break
            self.add(i,b,rp(b*(1+self.gap),self.old,True));last=b
    def reset(self,t,prev,newgap):
        was=self.old;self.old=old_at(t);elapsed=t-self.reset_t>=DAY
        if was!=self.old or (elapsed and (abs(prev/self.anchor-1)>=.02 or newgap!=self.gap)):
            self.switches+=int(newgap!=self.gap);self.gap=newgap
            ids=list(self.idle);self.idle={};self.ladder(ids,prev);self.anchor=prev;self.reset_t=t
    def bar(self,t,h,l,vol,chosen,fee,strict,part):
        limit=int(vol*l*part/S);pending=[];cash_delta=0.;notional_buys=0.
        # Existing sells only, use identical price-through and volume bound to old engine.
        for i,z in sorted(self.held.items(),key=lambda a:(a[1][1],a[0])):
            b,s,q,d,n,bt=z
            if limit<=0 or h<s*(1+strict) or h<s+tick(s,self.old)-1e-8:break
            gross=q*s;need=math.ceil(gross/S-1e-10)
            if need>limit:break
            assert gross>=5000
            self.held.pop(i);net=gross*(1-fee);cash_delta+=net
            self.qty-=q;self.cost-=d;self.units-=n;self.real+=net-d;self.grid+=net-d;self.fees+=gross*fee;self.cycles+=1;self.units_sold+=n;limit-=need
            p2=rp(b,self.old);pending.append((i,p2,rp(p2*(1+self.gap),self.old,True)))
        # Only pre-reserved bids; proceeds cannot fund new orders within same candle.
        for i,n in sorted(chosen.items(),key=lambda a:(-self.idle[a[0]][0],a[0])):
            b,s=self.idle[i]
            if limit<n or l>b*(1-strict) or l>b-tick(b,self.old)+1e-8:break
            self.idle.pop(i);amount=S*n;d=amount*(1+fee);q=amount/b
            cash_delta-=d;notional_buys+=d
            self.qty+=q;self.cost+=d;self.units+=n;self.fees+=amount*fee;self.buys+=1;self.units_bought+=n;limit-=n
            self.held[i]=(b,s,q,d,n,t)
        for i,b,s in pending:self.add(i,b,s)
        assert self.units>=0 and self.units<=24 and self.qty>=-1e-6 and abs(self.cost-self.units*S*(1+fee))<1e-4
        return cash_delta,notional_buys
def prepare(period):
    a={c:v.prepare(c) for c in COINS}
    if period=='full180':a={c:[z for z in zz if z[0]>=END-180*DAY] for c,zz in a.items()}
    data={c:{z[0]:z for z in zz} for c,zz in a.items()}
    times=sorted({t for zz in data.values() for t in zz})
    return data,times
def run(prep,period,n,rule,profile,model):
    data,times=prep;fee,strict,part=PROFILES[profile];debit=S*(1+fee);cap=n*24;cash=n*B;reserve=TOTAL-n*B
    books={};marks={};prev={};peak=TOTAL;mdd=0.;invsum=0.;peakcost=0.;buycounts=Counter();proposed=Counter();regcounts=Counter();regfills=Counter();totalunits=0;blocked=0;eligible=0;held_units=0;near_miss=0
    for t in times:
        current={c:data[c][t] for c in COINS if t in data[c]}
        candidates=[];new=set();decisions={}
        for c,z in current.items():
            _,op,h,l,p,vol,f=z
            if c not in books:
                books[c]=Book(op,t);new.add(c);prev[c]=op;marks[c]=p;continue
            b=books[c];r=regime(f);b.reset(t,prev[c],plan_gap(rule,r));decisions[c]=r
            if f is None or cutoff(rule,r)>=1.:continue
            pmin=cutoff(rule,r);cut=math.log(pmin/(1-pmin))
            # Same original trained model and actual current inventory cost. No refit.
            coef=v.coeff(model,f,b.cost)
            for i,(bid,ask) in b.idle.items():
                zscore=v.raw(coef,bid,ask)
                if zscore<cut:continue
                pscore=1/(1+math.exp(-max(-30.,min(30.,zscore))))
                m=size_for(rule,pscore,r,b.units,held_units,cap)
                candidates.append((max(0.,math.log(prev[c]/bid)),c,i,m))
                proposed[m]+=1;regcounts[r]+=1
        eligible+=len(candidates);rem=cap-held_units;funds=0.;chosen=defaultdict(dict);coin_reserved=Counter()
        # Retain old model's temporary per-book compatibility cash floor for matched baseline.
        # Reservation amount changes with order notional. No current candle price/volume in selection.
        for dist,c,i,m in sorted(candidates):
            if rem<=0:break
            room=24-books[c].units-coin_reserved[c]
            if m>room or m>rem:continue
            extra=m*debit+(B*.2 if not chosen[c] else 0.)
            if funds+extra>cash+1e-6:continue
            chosen[c][i]=m;coin_reserved[c]+=m;funds+=extra;rem-=m
        blocked+=len(candidates)-sum(map(len,chosen.values()))
        assert held_units+sum(coin_reserved.values())<=cap and funds<=cash+1e-5
        net=0.;spent=0.
        for c,z in current.items():
            _,op,h,l,p,vol,f=z;b=books[c];marks[c]=p;prev[c]=p
            if c in new:continue
            prior=set(b.held)
            dd,ss=b.bar(t,h,l,vol,chosen[c],fee,strict,part);net+=dd;spent+=ss
            for i,qty in chosen[c].items():
                if i in b.held and i not in prior:
                    buycounts[qty]+=1;regfills[decisions[c]]+=1
        assert spent<=sum(coin_reserved.values())*debit+1e-4
        cash+=net;assert cash>=-1e-4
        held_units=sum(b.units for b in books.values());assert held_units<=cap
        cost=sum(b.cost for b in books.values());assert abs(cost-held_units*debit)<1e-3
        inv=sum(b.qty*marks[c] for c,b in books.items());nav=reserve+cash+inv
        peak=max(peak,nav);mdd=min(mdd,nav/peak-1);invsum+=inv/nav;peakcost=max(peakcost,cost)
    real=sum(b.real for b in books.values());unreal=inv-cost;err=abs(nav-TOTAL-real-unreal);assert err<1e-4,(rule,err)
    liq=reserve+cash+inv*.9995*(1-fee);cycles=sum(b.cycles for b in books.values());buys=sum(b.buys for b in books.values())
    assert sum(buycounts.values())==buys,(buycounts,buys)
    return dict(period=period,n=n,rule=rule,profile=profile,fee=fee,strict=strict,liq_ret=100*(liq/TOTAL-1),profit=liq-TOTAL,mdd=100*mdd,nav=nav,cycles=cycles,buys=buys,units_bought=sum(b.units_bought for b in books.values()),units_sold=sum(b.units_sold for b in books.values()),mean_order= S*sum(b.units_bought for b in books.values())/max(1,buys),inventory=100*invsum/len(times),peak_cost=peakcost,ending_cost=cost,realized=real,unrealized=unreal,fees=sum(b.fees for b in books.values()),aged_units=sum(z[4] for b in books.values() for z in b.held.values() if times[-1]-z[5]>=7*DAY),gap_switches=sum(b.switches for b in books.values()),blocked_pct=100*blocked/max(1,eligible),buy6=buycounts[1],buy12=buycounts[2],buy24=buycounts[4],regime_fills=json.dumps(regfills),pnl_error=err)
def tests():
    import datetime
    t=datetime.datetime(2026,1,1);b=Book(100000.,t);i=max(b.idle);p,s=b.idle[i]
    b.bar(t+DAY,s*1.1,p*.95,10000.,{i:4},.0005,.0002,.001)
    assert b.units==4 and b.cycles==0 and abs(b.cost-24012)<1e-6
    d,_=b.bar(t+2*DAY,s*1.01,p*.99,10000.,{},.0005,.0002,.001)
    assert b.units==0 and b.cycles==1 and abs(b.real-(d-24012))<1e-6
    assert size_for('combined_size',.995,'up',0,0,96)==4
    assert size_for('combined_size',.995,'up',9,0,96)==1
    assert cutoff('adaptive_all','sharp_down')==1.
    print('TESTS_PASS',flush=True)
def worker(task):
    period,n,profile,rules=task
    model0=json.loads((R/'grid_order_v4_frozen.json').read_text())['p']
    model=dict(weights=model0['weights'][2],bias=model0['bias'][2])
    prep=prepare(period);out=[]
    for rule in rules:
        x=run(prep,period,n,rule,profile,model);out.append(x)
        print('RESULT',period,n,profile,rule,*[round(x[k],6) for k in ['liq_ret','profit','mdd','cycles','inventory','mean_order','peak_cost','ending_cost','buy6','buy12','buy24','gap_switches']],flush=True)
        g.write(f'grid_adaptive_{period}_{n}_{profile}_partial.csv',out)
    return out
if __name__=='__main__':
    tests()
    tasks=[('full450',4,'base',RULES),('full180',4,'base',RULES),('full450',6,'base',RULES),('full450',4,'strict',RULES)]
    print('TASKS',sum(len(t[-1]) for t in tasks),flush=True)
    with ProcessPoolExecutor(max_workers=4) as ex:r=[x for a in ex.map(worker,tasks) for x in a]
    g.write('grid_adaptive_results.csv',r)
    print('COMPLETE',len(r),'PNL',max(x['pnl_error'] for x in r),flush=True)
    old=list(csv.DictReader(open(R/'grid_order_v4_portfolio_results.csv')))
    strict=list(csv.DictReader(open(R/'grid_order_v5_portfolio_results.csv')))
    for x in r:
        if x['rule']!='fixed6':continue
        z=[a for a in (old if x['profile']=='base' else strict) if a['period']==x['period'] and int(a['n'])==x['n'] and a['rule']==('p97' if x['profile']=='base' else 'p97_g20') and int(a['universe'])==17]
        if z:print('BASELINE_CHECK',x['period'],x['n'],x['profile'],x['liq_ret'],z[0]['liq_ret'],x['cycles'],z[0]['cycles'],flush=True)

