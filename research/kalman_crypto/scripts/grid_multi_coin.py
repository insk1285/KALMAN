"""Portfolio-level 1.2m KRW sleeves, actual synchronized equity, no trading."""
import csv,math,json,statistics as st
from collections import defaultdict
from datetime import timedelta
from concurrent.futures import ProcessPoolExecutor
import grid_profit_cleanup as cl
import grid_recovery as g
import grid_pair_v2 as pair
R=g.ROOT;COINS=['BTC','ETH','XRP','SOL','DOGE']
RULES=[(False,0.,7,.05),(True,0.,7,.05),(True,.5,7,.05)]
PERIODS=['2024Q4','2025Q1','hist_A','hist_B','dev150','full180','recent30_5m','full450']
def simulate_leg(rows,old,rule,offsets,drop_n,start):
    cl.CLEAN=rule[1:];pair.POLICY=(0,'near')
    cfg=cl.cfg(rule)
    cap=drop_n if drop_n else len(offsets);budget=g.B*cap
    books=[];idle=budget;lastadd=None;timeline=[];totalinv=0.
    dates=[start+timedelta(days=d) for d in offsets]
    for t,o,h,l,c,v,prev,sig in rows:
        limit=int(v*l*.001/g.SIZE)
        for b in books:limit=b.bar(t,o,h,l,c,prev,limit,sig)
        n=0
        if drop_n:
            n=int(not books or (len(books)<drop_n and prev<=lastadd*.9))
        else:
            while len(books)+n<len(dates) and t>=dates[len(books)+n]:n+=1
        for _ in range(n):
            books.append(cl.CleanupBook(o,t,cfg,old));idle-=g.B;lastadd=o
        cash=idle+sum(b.cash for b in books);q=sum(b.qty for b in books);nav=cash+q*c
        timeline.append((t,nav,q*c))
        assert cash>=-1e-5
    real=sum(b.real for b in books);unreal=q*c-sum(b.cost for b in books)
    assert abs(nav-budget-real-unreal)<1e-4
    result=dict(budget=budget,nav=nav,realized=real,unrealized=unreal,grid=sum(b.grid for b in books),fees=sum(b.fees for b in books),cycles=sum(b.cycles for b in books),batches=len(books),paired=sum(b.started for b in books),recovered=sum(b.closed for b in books),clean_loss=sum(b.clean_loss for b in books),clean_count=sum(b.clean_count for b in books))
    return timeline,result
def worker(period):
    data={coin:next((rows,old) for label,rows,old in g.prepare(coin) if label==period) for coin in COINS}
    start=min(rows[0][0] for rows,_ in data.values());times=sorted({x[0] for rows,_ in data.values() for x in rows})
    plans={}
    for coin in COINS:
        plans['single_'+coin+'_1']={coin:((0,),0)}
        plans['single_'+coin+'_drop4']={coin:((),4)}
        plans['single_'+coin+'_drop6']={coin:((),6)}
        plans['single_'+coin+'_start4']={coin:((0,0,0,0),0)}
        plans['single_'+coin+'_start6']={coin:((0,0,0,0,0,0),0)}
    plans['diverse4_start']={c:((0,),0) for c in COINS[:4]}
    plans['diverse5_start']={c:((0,),0) for c in COINS}
    plans['diverse6_start']={c:((0,0) if c=='BTC' else (0,),0) for c in COINS}
    plans['diverse4_staged']={c:((i*7,),0) for i,c in enumerate(COINS[:4])}
    plans['diverse5_staged']={c:((i*7,),0) for i,c in enumerate(COINS)}
    plans['diverse6_staged']={c:((0,35) if c=='BTC' else (i*7,),0) for i,c in enumerate(COINS)}
    # Same capital deployment timetable as diversified staged allocations, single asset controls.
    for coin in COINS:
        plans['single_'+coin+'_staged4']={coin:((0,7,14,21),0)}
        plans['single_'+coin+'_staged6']={coin:((0,7,14,21,28,35),0)}
    out=[]
    for rule in RULES:
        cache={}
        for name,legs in plans.items():
            for coin,(offsets,dn) in legs.items():
                k=(coin,offsets,dn)
                if k not in cache:cache[k]=simulate_leg(*data[coin],rule,offsets,dn,start)
            selected=[cache[(coin,offsets,dn)] for coin,(offsets,dn) in legs.items()]
            budget=sum(x[1]['budget'] for x in selected);reserve=g.TOTAL-budget
            assert reserve>=0
            events=[dict((t,(n,v)) for t,n,v in x[0]) for x in selected]
            marks=[(x[1]['budget'],0.) for x in selected];peak=g.TOTAL;mdd=0.;inv_sum=0.;maxinv=0.
            for t in times:
                for i,e in enumerate(events):
                    if t in e:marks[i]=e[t]
                nav=reserve+sum(n for n,v in marks);inv=sum(v for n,v in marks)/nav;peak=max(peak,nav);mdd=min(mdd,nav/peak-1);inv_sum+=inv;maxinv=max(maxinv,inv)
            stt={k:sum(z[1][k] for z in selected) for k in ['realized','unrealized','grid','fees','cycles','batches','paired','recovered','clean_loss','clean_count']}
            assert abs(nav-g.TOTAL-stt['realized']-stt['unrealized'])<1e-4
            out.append(dict(period=period,rule=cl.rule_id(rule),plan=name,allocated_batches=int(budget/g.B),reserve=reserve,nav=nav,ret=100*(nav/g.TOTAL-1),mdd=100*mdd,avg_inventory=100*inv_sum/len(times),max_inventory=100*maxinv,**stt))
        print('PORTFOLIO',period,cl.rule_id(rule),len(plans),flush=True)
    return out
def main():
    print('PORTFOLIO START',len(PERIODS),len(RULES),41,flush=True)
    with ProcessPoolExecutor(max_workers=4) as e:r=[x for a in e.map(worker,PERIODS) for x in a]
    cl.write('grid_multi_coin_results.csv',r)
    print('PORTFOLIO_COMPLETE',len(r),'PNL_ERROR',max(abs(x['nav']-g.TOTAL-x['realized']-x['unrealized']) for x in r),flush=True)
    for rule in RULES:
        rid=cl.rule_id(rule)
        for period in PERIODS:
            rows=[x for x in r if x['rule']==rid and x['period']==period]
            print('PERIOD',rid,period,flush=True)
            for plan in ['single_1','single_drop4','single_drop6','single_start4','single_start6','single_staged4','single_staged6','diverse4_start','diverse5_start','diverse6_start','diverse4_staged','diverse5_staged','diverse6_staged']:
                if plan.startswith('single'):v=[x for x in rows if x['plan'].startswith('single_') and x['plan'].endswith('_'+plan[7:])]
                else:v=[x for x in rows if x['plan']==plan]
                a=lambda k:round(st.mean(x[k] for x in v),4)
                print(plan,json.dumps(dict(ret=a('ret'),mdd=a('mdd'),grid=round(a('grid')),realized=round(a('realized')),unrealized=round(a('unrealized')),cycles=round(a('cycles')),batches=a('batches'),avg_inventory=a('avg_inventory'),clean_loss=round(a('clean_loss')),clean_count=round(a('clean_count')))),flush=True)
if __name__=='__main__':main()

