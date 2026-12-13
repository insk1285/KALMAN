"""Partial cash recycling: preserve orphan exits, no new buys in retired books."""
import math,json,csv,statistics as st
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import grid_cross_rotation as rot
import grid_cross_study as g
R=g.R;B=rot.B;TOTAL=rot.TOTAL;COINS=rot.COINS
PLANS=[(n,score,cap) for n in [4,6] for score in ['raw_cross','ridge_cross','ridge_net'] for cap in [.02,.05,.10]]
def run(p,prep,plan):
    data,times,reviews,old=prep;n,score,cap=plan;gap=.015;fee=.0005;strict=.0002
    active={c:[] for c in COINS};orphan={c:[] for c in COINS};closed=[];marks={};pool=TOTAL;desired=Counter();peak=TOTAL;mdd=0.;invsum=0.;active_sum=0.;orphan_sum=0.;orphan_peak=0.;released=0.;moves=0;partial=0;starts=0;review_count=0
    def sweep(b):
        nonlocal pool,released
        if b.cash>0:
            x=b.cash;b.cash=0.;b.withdrawn=getattr(b,'withdrawn',0.)+x;pool+=x;released+=x
        assert abs(b.cash+getattr(b,'withdrawn',0.)+b.cost-B-b.real)<1e-4
    for t in times:
        if t in reviews:
            desired=rot.target(reviews[t],score,n);review_count+=1
            for c in COINS:
                for j,b in enumerate(sorted(active[c],key=lambda b:b.open_t)):
                    if j<desired[c]:b.draining=None
                    elif b.draining is None:b.draining=t
        # Sweep only previously available cash from orphan books. Never use their held assets as cash.
        for c in COINS:
            for b in list(orphan[c]):
                sweep(b)
                if b.qty<1e-8:
                    orphan[c].remove(b);closed.append(b)
        ocost=sum(b.cost for a in orphan.values() for b in a)
        for c in COINS:
            for b in list(active[c]):
                if b.draining is None:continue
                if b.qty>=1e-8 and ocost+b.cost>TOTAL*cap+1e-6:continue
                active[c].remove(b);sweep(b);moves+=1
                if b.qty>=1e-8:
                    orphan[c].append(b);ocost+=b.cost;partial+=1
                else:closed.append(b)
        assert ocost<=TOTAL*cap+1e-5
        orphan_peak=max(orphan_peak,ocost)
        additions=[]
        for c in COINS:
            if t not in data[c]:continue
            while len(active[c])+sum(k==c for k,_ in additions)<desired[c] and sum(map(len,active.values()))+len(additions)<n and pool>=B-1e-6:
                b=rot.Sleeve(data[c][t][1],t,gap,old,fee,strict)
                additions.append((c,b));pool-=B;starts+=1
        for c in COINS:
            if t not in data[c]:continue
            _,o,h,l,price,v,prev=data[c][t];marks[c]=price;limit=int(v*l*.001/g.g.SIZE)
            # Orphan exits have priority; only normal books can place new buys.
            for b in orphan[c]:
                assert b.draining is not None
                nb=b.buys;limit=b.process(t,o,h,l,price,v,prev,limit);assert b.buys==nb
            for b in active[c]:limit=b.process(t,o,h,l,price,v,prev,limit)
        for c,b in additions:active[c].append(b)
        aa=[b for a in active.values() for b in a];oo=[b for a in orphan.values() for b in a];bb=aa+oo
        inv=sum(b.qty*marks[c] for c in COINS for b in active[c]+orphan[c])
        nav=pool+sum(b.cash for b in bb)+inv;peak=max(peak,nav);mdd=min(mdd,nav/peak-1)
        invsum+=inv/nav;active_sum+=sum(b.draining is None for b in aa);orphan_sum+=len(oo)
        assert pool>=-1e-5 and len(aa)<=n
    allb=closed+bb;real=sum(b.real for b in allb);unreal=inv-sum(b.cost for b in bb)
    err=abs(nav-TOTAL-real-unreal);assert err<1e-4
    liq=nav-inv*(1-.9995*(1-fee))
    return dict(period=p[0],batches=n,score=score,orphan_cap=cap,nav=nav,liq_ret=100*(liq/TOTAL-1),mdd=100*mdd,realized=real,unrealized=unreal,grid=sum(b.grid for b in allb),cycles=sum(b.cycles for b in allb),fees=sum(b.fees for b in allb),paired=sum(b.started for b in allb),recovered=sum(b.closed for b in allb),avg_inventory=100*invsum/len(times),avg_active=active_sum/len(times),avg_orphan=orphan_sum/len(times),orphan_cost_peak=orphan_peak,orphan_cost_end=sum(b.cost for b in oo),orphan_count_end=len(oo),released_cash=released,moves=moves,partial_moves=partial,activated=starts,reviews=review_count,pnl_error=err)
def worker(p):
    prep=rot.prepare(p);out=[run(p,prep,z) for z in PLANS]
    print('DONE',p[0],len(out),flush=True);return out
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=4) as ex:r=[x for a in ex.map(worker,rot.PERIODS) for x in a]
    g.write('grid_cross_cash_recycle_results.csv',r)
    print('COMPLETE',len(r),'PNL_ERR',max(x['pnl_error'] for x in r),flush=True)
    for x in r:
        if x['orphan_cap'] not in [.02,.05]:continue
        print('CASH',x['period'],x['batches'],x['score'],x['orphan_cap'],'ret',round(x['liq_ret'],5),'mdd',round(x['mdd'],5),'cycles',x['cycles'],'moves',x['moves'],'partial',x['partial_moves'],'active',round(x['avg_active'],2),'orphan_peak',round(x['orphan_cost_peak']),'orphan_end',round(x['orphan_cost_end']),'released',round(x['released_cash']),flush=True)

