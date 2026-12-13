"""Frozen 7d payoff model, expanded asset checks and shared-cash portfolio. Research only."""
import csv,math,json,heapq,statistics as st,sys
from collections import defaultdict,Counter
from bisect import bisect_left,bisect_right
from datetime import datetime,timedelta
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import grid_order_v2 as o
import grid_order_v3 as v
import grid_cross_study as g
R=v.R;END=v.END;B=v.B;SIZE=v.SIZE;DAY=timedelta(days=1)
NEW=['TRX','BCH','ETC','HBAR','SUI','DOT','ATOM','NEAR']
KNOWN=o.COINS+v.EXT;ALL=KNOWN+NEW
RULES=[('base2',.02,0.,-1e9),('p93',.02,.93,-1e9),('p95',.02,.95,-1e9),('p97',.02,.97,-1e9),('p95_15',.015,.95,-1e9),('ev90',.02,.90,0.),('ev93_20',.02,.93,20.),('ev95_20',.02,.95,20.)]
RULEMAP={z[0]:z for z in RULES}
def fn(c):return '60m_465d' if c in o.COINS else 'order_external_60m'
def fit_ev():
    m=json.loads((R/'grid_order_v3_frozen.json').read_text())['full']
    with (R/'grid_order_v2_training_events.csv').open() as f:a=list(csv.DictReader(f))
    grouped=defaultdict(list)
    for x in a:grouped[x['coin'],x['period']].append(x)
    rows=[]
    for (c,period),z in grouped.items():
        data=g.read(R/f'{c}_{period}.csv');ts=[x[0] for x in data]
        for x in z:
            t=datetime.fromisoformat(x['t']);p=float(x['entry']);s=float(x['target'])
            horizon=t+7*DAY
            i=bisect_right(ts,t);j=bisect_left(ts,horizon)
            if j<=i or horizon-(ts[j-1]+timedelta(hours=1))>timedelta(hours=3):continue
            assert ts[j-1]<datetime(2025,7,1)
            hit=any(q[2]>=s*1.0002 and q[2]>=s+o.pool.tick(s,o.pool.old_at(q[0]))-1e-8 for q in data[i:j])
            exitp=s if hit else data[j-1][4]*.9995
            pnl=SIZE/p*exitp*.9995-SIZE*1.0005
            rows.append((x,[float(x[k]) for k in o.FEATS],pnl,hit))
    X=np.array([z[1] for z in rows]);y=np.array([z[2] for z in rows]);mu=X.mean(axis=0);sd=np.maximum(X.std(axis=0),1e-8);Z=(X-mu)/sd
    w=np.linalg.solve(Z.T@Z+len(Z)*.1*np.eye(Z.shape[1]),Z.T@(y-y.mean()))
    ev=dict(weights=(w/sd).tolist(),bias=float(y.mean()-mu@(w/sd)),n=len(y),mean=float(y.mean()),target='7d closed-bar target hit, else terminal market sale, per 6000 KRW',alpha=.1)
    bundle=dict(p=m,ev=ev,rules=RULES,new_assets=NEW,train_max=max(z[0]['t'] for z in rows),note='New assets never used in training. Frozen candidate set before loading their OHLC. Historical periods correlated.')
    (R/'grid_order_v4_frozen.json').write_text(json.dumps(bundle,indent=2))
    print('FROZEN',len(y),'mean_pnl',round(ev['mean'],3),'max_event',bundle['train_max'],flush=True)
    return bundle
def coeff(m,f,cost):
    lp,a=f;w=m['weights']
    return m['bias']+sum(i*j for i,j in zip(w[:9],a))+w[9]*lp+w[11]*cost/B,w[9],w[10]
def raw(c,p,s):return c[0]-c[1]*math.log(p)+c[2]*math.log(s/p)
class Book(o.Book):
    def __init__(self,p,t,rule,bundle,fee,strict):
        self.rule=rule;self.bundle=bundle
        self.pm=dict(weights=bundle['p']['weights'][2],bias=bundle['p']['bias'][2])
        self.em=bundle['ev'];self.cut=v.logit(rule[2]) if rule[2]>0 else -1e9
        super().__init__(p,t,rule[1],'plain',None,'none',fee,strict)
    def eligible_orders(self,t,prev,f):
        self.reset(t,prev)
        if self.rule[2]==0:return [(i,max(0.,math.log(prev/z[0])),0.) for i,z in self.idle.items()]
        if f is None:return []
        pcoef=coeff(self.pm,f,self.cost);ecoef=coeff(self.em,f,self.cost)
        out=[]
        for i,z in self.idle.items():
            p,s=z[:2];score=raw(pcoef,p,s);ev=raw(ecoef,p,s)
            if score>=self.cut and ev>=self.rule[3]:out.append((i,max(0.,math.log(prev/p)),ev))
        return out
    def trade(self,t,o_,h,l,c,vol,prev,allowed,part):
        removed={i:self.idle.pop(i) for i in list(self.idle) if i not in allowed}
        if removed:
            self.buy=[(-z[0],i,z[2]) for i,z in self.idle.items()];heapq.heapify(self.buy)
        self.lock_reset=True
        try:self.bar(t,o_,h,l,c,prev,int(vol*l*part/SIZE),(True,))
        finally:self.lock_reset=False
        for i,z in removed.items():
            assert i not in self.held and i not in self.idle
            self.idle[i]=z;heapq.heappush(self.buy,(-z[0],i,z[2]))
def prepare(c):
    a=o.prep(c,(fn(c),END-450*DAY,END,False,'full450',60,fn(c)))
    return a
def single(c,rows,rule,bundle,fee=.0005,strict=.0002,part=.001):
    b=Book(rows[0][1],rows[0][0],rule,bundle,fee,strict);prev=rows[0][1];peak=B;mdd=0.;invsum=0.;allowed_sum=0;avail_sum=0
    for j,(t,op,h,l,p,vol,f) in enumerate(rows):
        if j:
            orders=b.eligible_orders(t,prev,f);allowed_sum+=len(orders);avail_sum+=len(b.idle)
            b.trade(t,op,h,l,p,vol,prev,{x[0] for x in orders},part)
        nav=b.cash+b.qty*p;peak=max(peak,nav);mdd=min(mdd,nav/peak-1);invsum+=b.qty*p/nav;prev=p
    unreal=b.qty*p-b.cost;err=abs(nav-B-b.real-unreal);assert err<1e-5
    liq=b.cash+b.qty*p*.9995*(1-fee)
    return dict(coin=c,universe='new8' if c in NEW else 'prior9',rule=rule[0],fee=fee,strict=strict,part=part,liq_ret=100*(liq/B-1),nav=nav,mdd=100*mdd,cycles=b.cycles,buys=b.buys,inventory=100*invsum/len(rows),realized=b.real,unrealized=unreal,grid=b.grid,fees=b.fees,ending_cost=b.cost,allowed_pct=100*allowed_sum/max(1,avail_sum),pnl_error=err)
def worker(c):
    a=prepare(c);bundle=json.loads((R/'grid_order_v4_frozen.json').read_text());r=[]
    for label,rows in [('full450',a),('full180',[z for z in a if z[0]>=END-180*DAY])]:
        for rule in RULES:r.append(dict(period=label,**single(c,rows,rule,bundle)))
        for name in ['p95','ev93_20','p97']:
            r.append(dict(period=label,**single(c,rows,RULEMAP[name],bundle,.001,.0015,.0001)))
    g.write(f'grid_order_v4_{c}_partial.csv',r)
    print('DONE_SINGLE',c,len(r),flush=True);return r
def portfolio(rows_by,period,n,scope,rule,bundle,fee=.0005,strict=.0002,part=.001):
    # 1.2m sleeves interpreted as a common cash budget and 24 inventory slots per sleeve.
    # No more than n*24 orders may be held or reserved at the start of any candle.
    total=7200000.;active=n*B;pool=active;reserve=total-active;debit=SIZE*(1+fee);cap=24*n
    books={};marks={};prev={};costpeak=0.;peak=total;mdd=0.;invsum=0.;reservepeak=0.;blocked=0;eligible=0;buys=0
    data={c:{z[0]:z for z in rows_by[c]} for c in scope};times=sorted({t for a in data.values() for t in a})
    for t in times:
        current={c:data[c][t] for c in scope if t in data[c]};candidate=[];new=[]
        for c,z in current.items():
            _,op,h,l,p,vol,f=z
            if c not in books:
                b=Book(op,t,rule,bundle,fee,strict);b.cash=0.;books[c]=b;new.append(c);prev[c]=op
            else:
                for i,dist,ev in books[c].eligible_orders(t,prev[c],f):
                    candidate.append((dist,-ev,c,i))
            marks[c]=p
        cost=sum(b.cost for b in books.values())
        slots_used=round(cost/debit);assert abs(cost-slots_used*debit)<1e-4
        rem=max(0,cap-slots_used);chosen=defaultdict(set);funds=0.
        # Reserve per-book compatibility floor only temporarily; do not spend or reuse it.
        # All funding decisions use previous completed candle only. Volume is used only for execution.
        eligible+=len(candidate)
        for _,__,c,i in sorted(candidate):
            if rem<=0:break
            extra=debit+(B*.2 if not chosen[c] else 0.)
            if funds+extra>pool+1e-6:continue
            chosen[c].add(i);funds+=extra;rem-=1
        blocked+=len(candidate)-sum(map(len,chosen.values()))
        assert cost+sum(map(len,chosen.values()))*debit<=cap*debit+1e-4
        reservepeak=max(reservepeak,sum(map(len,chosen.values()))*debit)
        pool-=funds
        for c,z in current.items():
            b=books[c];b.cash=(B*.2+debit*len(chosen[c])) if chosen[c] else 0.
            _,op,h,l,p,vol,f=z;oldbuys=b.buys
            if c not in new:b.trade(t,op,h,l,p,vol,prev[c],chosen[c],part)
            assert b.buys-oldbuys<=len(chosen[c]);prev[c]=p
        # Sell proceeds are released only after all order books have processed this bar.
        for c,b in books.items():pool+=b.cash;b.cash=0.
        assert pool>=-1e-5
        cost=sum(b.cost for b in books.values());assert cost<=cap*debit+1e-4
        costpeak=max(costpeak,cost)
        inv=sum(b.qty*marks[c] for c,b in books.items());nav=reserve+pool+inv;peak=max(peak,nav);mdd=min(mdd,nav/peak-1);invsum+=inv/nav
    real=sum(b.real for b in books.values());unreal=inv-cost;err=abs(nav-total-real-unreal);assert err<1e-4
    liq=reserve+pool+inv*.9995*(1-fee)
    return dict(period=period,n=n,universe=len(scope),rule=rule[0],fee=fee,strict=strict,part=part,liq_ret=100*(liq/total-1),active_ret=100*(liq-total)/active,nav=nav,mdd=100*mdd,cycles=sum(b.cycles for b in books.values()),buys=sum(b.buys for b in books.values()),inventory=100*invsum/len(times),realized=real,unrealized=unreal,grid=sum(b.grid for b in books.values()),fees=sum(b.fees for b in books.values()),ending_cost=cost,peak_cost=costpeak,peak_reserved=reservepeak,unfunded_pct=100*blocked/max(1,eligible),pnl_error=err,coins_traded=sum(b.buys>0 for b in books.values()))
def port_worker(task):
    period,n=task
    bundle=json.loads((R/'grid_order_v4_frozen.json').read_text())
    available=[c for c in ALL if (R/f'{c}_{fn(c)}.csv').exists()]
    data={c:prepare(c) for c in available}
    if period=='full180':data={c:[z for z in a if z[0]>=END-180*DAY] for c,a in data.items()}
    scopes=[KNOWN[:n],KNOWN,available]
    out=[]
    for scope in scopes:
        for name in ['p95','ev93_20','p97']:
            out.append(portfolio(data,period,n,scope,RULEMAP[name],bundle))
        out.append(portfolio(data,period,n,scope,RULEMAP['p95'],bundle,.001,.0015,.0001))
        print('DONE_PORT',period,n,len(scope),len(out),flush=True)
        g.write(f'grid_order_v4_port_{period}_{n}_partial.csv',out)
    return out
if __name__=='__main__':
    if '--freeze' in sys.argv:fit_ev()
    elif '--portfolio' in sys.argv:
        with ProcessPoolExecutor(max_workers=4) as ex:r=[z for a in ex.map(port_worker,[(p,n) for p in ['full450','full180'] for n in [4,6]]) for z in a]
        g.write('grid_order_v4_portfolio_results.csv',r);print('PORT_COMPLETE',len(r),'PNL',max(x['pnl_error'] for x in r),flush=True)
        for x in r:print('PORT',x['period'],x['n'],x['universe'],x['rule'],x['fee'],*[round(x[k],5) for k in ['liq_ret','active_ret','mdd','cycles','inventory','ending_cost','unfunded_pct','coins_traded']],flush=True)
    else:
        coins=[c for c in (NEW if '--new' in sys.argv else KNOWN) if (R/f'{c}_{fn(c)}.csv').exists()]
        assert coins
        with ProcessPoolExecutor(max_workers=5) as ex:r=[z for a in ex.map(worker,coins) for z in a]
        suffix='new' if '--new' in sys.argv else 'known'
        g.write(f'grid_order_v4_{suffix}_results.csv',r);print('COMPLETE',suffix,len(r),'PNL',max(x['pnl_error'] for x in r),flush=True)
        for period in ['full450','full180']:
            for rule in RULES:
                for fee in [.0005,.001]:
                    a=[x for x in r if x['period']==period and x['rule']==rule[0] and x['fee']==fee]
                    if a:print('RESULT',suffix,period,rule[0],fee,len(a),*[round(st.mean(x[k] for x in a),5) for k in ['liq_ret','mdd','cycles','inventory','ending_cost']],sum(x['liq_ret']>0 for x in a),flush=True)

