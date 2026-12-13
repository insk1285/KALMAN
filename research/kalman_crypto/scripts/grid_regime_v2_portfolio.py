"""Causal cross-coin sleeve assignment, no account access or real orders."""
import csv, math, statistics as st, json
from collections import defaultdict, Counter
from datetime import timedelta
from concurrent.futures import ProcessPoolExecutor
from bisect import bisect_right
import grid_regime_v2 as rg
import grid_recovery as g
R=g.ROOT;COINS=rg.COINS
PLANS=[(f'{kind}{n}_{gate}',kind,n,gate) for n in [4,6] for kind,gate in [('static','none'),('static','er'),('dynamic','er'),('dynamic','adx'),('dynamic','kalman'),('dynamic','rebound')]]
def prepare_coin(coin):
    # Compute the identical indicators only once per source.
    hh=g.read(coin,'hour');oo=g.read(coin,'old')
    cache={False:([x[0]+timedelta(hours=1) for x in hh],rg.features(hh)),True:([x[0]+timedelta(hours=1) for x in oo],rg.features(oo))}
    out={}
    for p,rows,older in g.prepare(coin):
        ts,ff=cache[older];rr=[]
        for t,o,h,l,c,v,prev,_ in rows:
            j=bisect_right(ts,t)-1;f=ff[j] if j>=0 and t-ts[j]<=timedelta(hours=3) else None
            rr.append((t,o,h,l,c,v,prev,f))
        out[p]=(rr,older)
    return coin,out
def score(f):
    if f is None:return -1.
    ema,er,r7,r24,vol,adx,z,bounce,slope=f
    return (1-er)*vol/(1+5*max(0.,-r7))
def run(period,data,plan):
    name,kind,n,gate=plan;books={c:[] for c in COINS};marks={c:None for c in COINS};idle=g.TOTAL
    counts=Counter();last=None;alloc=[];peak=g.TOTAL;mdd=0.;invsum=0.;bars=0;maxinv=0.
    events={c:{r[0]:r for r in data[c][period][0]} for c in COINS}
    old={c:data[c][period][1] for c in COINS}
    times=sorted({t for e in events.values() for t in e})
    for t in times:
        current={c:events[c][t] for c in COINS if t in events[c]}
        choice=None
        if len(alloc)<n and (last is None or t-last>=timedelta(days=7)):
            if kind=='static':
                c=COINS[len(alloc)%len(COINS)]
                if c in current and rg.allow(gate,current[c][-1]):choice=c
            else:
                feasible=[c for c in current if counts[c]<2 and rg.allow(gate,current[c][-1])]
                if feasible:choice=max(feasible,key=lambda c:(score(current[c][-1]),-COINS.index(c)))
        for c,r in current.items():
            _,o,h,l,p,v,prev,f=r
            limit=int(v*l*.001/g.SIZE)
            for b in books[c]:limit=b.bar(t,o,h,l,p,prev,limit,f)
            marks[c]=p
        if choice:
            # Score is derived only from prior bars; opening price establishes anchor.
            rule=(name,'both',24,n,gate)
            b=rg.RegimeBook(current[choice][1],t,rule,old[choice])
            books[choice].append(b);idle-=g.B;counts[choice]+=1;alloc.append((t.isoformat(),choice));last=t
        inv=sum(b.qty*marks[c] for c in COINS for b in books[c]);cash=idle+sum(b.cash for a in books.values() for b in a);nav=cash+inv
        peak=max(peak,nav);mdd=min(mdd,nav/peak-1);maxinv=max(maxinv,inv/nav);invsum+=inv/nav;bars+=1
        assert cash>=-1e-5
    bb=[b for a in books.values() for b in a];real=sum(b.real for b in bb);unreal=inv-sum(b.cost for b in bb)
    assert abs(nav-g.TOTAL-real-unreal)<1e-4
    return dict(period=period,plan=name,gate=gate,kind=kind,max_batches=n,ret=100*(nav/g.TOTAL-1),mdd=100*mdd,nav=nav,realized=real,unrealized=unreal,grid=sum(b.grid for b in bb),fees=sum(b.fees for b in bb),cycles=sum(b.cycles for b in bb),batches=len(bb),coins=len(counts),avg_inventory=100*invsum/bars,max_inventory=100*maxinv,clean_loss=sum(b.clean_loss for b in bb),paired=sum(b.started for b in bb),recovered=sum(b.closed for b in bb),alloc=json.dumps(alloc))
def main():
    with ProcessPoolExecutor(max_workers=5) as ex:data=dict(ex.map(prepare_coin,COINS))
    print('PORT_DATA_READY',flush=True)
    out=[]
    for p in rg.ALL_SEEN:
        for plan in PLANS:out.append(run(p,data,plan))
        print('PORT_DONE',p,len(PLANS),flush=True)
    rg.write('grid_regime_v2_portfolio_results.csv',out)
    print('PORT_COMPLETE',len(out),'PNL_ERROR',max(abs(x['nav']-g.TOTAL-x['realized']-x['unrealized']) for x in out),flush=True)
    for name,kind,n,gate in PLANS:
        a=[x for x in out if x['plan']==name];v=[x for x in a if x['period'] in rg.SEEN];base=[x for x in out if x['plan']==f'static{n}_none' and x['period'] in rg.SEEN]
        ix={x['period']:x for x in base};ds=[x['ret']-ix[x['period']]['ret'] for x in v]
        print('PORT_RANK',name,json.dumps(dict(mean=round(st.mean(x['ret'] for x in v),5),mdd=round(st.mean(x['mdd'] for x in v),5),delta=round(st.mean(ds),5),wins=sum(x>1e-8 for x in ds),positive=sum(x['ret']>0 for x in v),cycles=round(st.mean(x['cycles'] for x in v)),avg_inventory=round(st.mean(x['avg_inventory'] for x in v),3),periods={x['period']:[round(x['ret'],4),round(x['mdd'],4),x['batches'],x['coins']] for x in a})),flush=True)
if __name__=='__main__':main()

