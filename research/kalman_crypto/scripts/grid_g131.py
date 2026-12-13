"""G101-G104: matched exit policies and episode caps, no live orders.
Partial exits retain proportional cost basis; online recovery estimates use matured observations."""
import csv,math,json,statistics as st,sys
from collections import defaultdict,Counter,deque
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
import grid_g96 as base
import grid_g96_context as gx
R=base.R;S=base.S;B=base.B;TOTAL=base.TOTAL;DAY=base.DAY;END=base.END
RULES=['target120','target150','target200','hold12','hold24','hold48','hold72','hold120','exit_decay','exit_reversal']
def horizon(rule):
    return int(rule[4:]) if rule.startswith('hold') else 72
def underlying(rule):
    return 'target120' if rule.startswith('omit') else rule
def target_choice(rule,f,b,bid,ask,models):
    rule=underlying(rule)
    if rule in ('exit_decay','exit_reversal'):return .12
    if rule.startswith('hold'):return .12  # placeholder; target orders disabled
    if rule.startswith('target'):
        return int(rule.split('_')[0][6:])/1000
    if rule in ('mix68','mix610'):
        # Predeclared sensitivity, no refit: larger goal only for elevated prior volatility
        # and high baseline admission score. Admission is still the original 2% model.
        return (.08 if rule=='mix68' else .10) if f[1][4]>=.07 and f[1][3]<=-.08 else .06
    return .03
class Book(base.Book):
    def __init__(self,p,t):
        super().__init__(p,t)
        self.exit_choices={};self.prior_f=None;self.trail_peak={};self.split_done=set();self.trail_sales=0;self.split_sales=0;self.time_partials=0;self.tranches={};self.deadlines={};self.track={};self.mature=deque();self.sale_log=[];self.partial=0;self.forced=0;self.target_adjusted=0;self.adapt_count=0
    def timeout(self,t):
        while self.mature and t-self.mature[0][0]>90*DAY:self.mature.popleft()
        if len(self.mature)<8:return 72
        z=sorted(x[1] for x in self.mature);q=z[math.ceil(.9*len(z))-1]+24
        return next((n for n in [48,72,120,168] if q<=n),168)
    def advance_maturity(self,t):
        for key,(bt,s,hit) in list(self.track.items()):
            if t-bt>=7*DAY:
                self.mature.append((t,168. if hit is None else hit));del self.track[key]
    def bar(self,t,h,l,vol,chosen,fee,strict,part,op,prior,rule):
        rule=underlying(rule)
        limit=int(vol*l*part/S);pending=[];cash_delta=0.;spent=0.;self.sale_log=[]
        is_trail=rule.startswith('trail');is_split=rule.startswith('split')
        trail_gap=.025 if '_25' in rule else .02 if '_20' in rule else .015
        activation=.04 if rule.startswith('trail4') else .03
        existing=set(self.held);sold_this_bar=set()
        def sale(i,units,px,reason):
            nonlocal limit,cash_delta
            b,s,q,d,n,bt=self.held[i];fraction=units/n;sq=q*fraction;sd=d*fraction;gross=sq*px
            need=math.ceil(gross/S-1e-10)
            if gross<5000 or need>limit:return False
            net=gross*(1-fee);cash_delta+=net;self.qty-=sq;self.cost-=sd;self.units-=units;self.real+=net-sd;self.fees+=gross*fee;self.units_sold+=units;limit-=need
            self.sale_log.append((i,bt,units,px,net-sd,reason))
            sold_this_bar.add(i)
            if reason=='time':self.forced+=1
            elif reason=='trail':self.trail_sales+=1;self.grid+=net-sd
            elif reason=='split_target':self.split_sales+=1;self.grid+=net-sd
            else:self.grid+=net-sd
            if units<n:
                self.held[i]=(b,s,q-sq,d-sd,n-units,bt);self.partial+=1
                if reason=='time':self.time_partials+=1
                if reason=='split_target':self.split_done.add(i)
            else:
                self.held.pop(i);self.trail_peak.pop(i,None);self.split_done.discard(i)
                if reason!='time':self.cycles+=1
                p2=base.rp(b if reason!='time' else min(b,prior/(1+self.gap)),self.old)
                pending.append((i,p2,base.rp(p2*(1+self.gap),self.old,True)))
            return True
        # Forced exits are tried at the next eligible open. Baseline retains its discrete
        # conservative volume cap; partial-time variant can exit a 6k tranche.
        for i,z in sorted(self.held.items(),key=lambda a:(a[1][5],a[0])):
            b,s,q,d,n,bt=z
            age=(t-bt).total_seconds()/3600
            # Pre-bar decisions only; 3-hour log return from completed hourly feature.
            decay=(rule=='exit_decay' and age>=12 and prior>=b*1.04 and self.prior_f is not None and self.prior_f[1][0]<=-.015)
            reversal=(rule=='exit_reversal' and age>=6 and self.trail_peak.get(i,b)>=b*1.06 and prior<=self.trail_peak.get(i,b)*.96)
            if age<horizon(rule) and not (decay or reversal):continue
            if not sale(i,n,op*.9995,'time') and rule.endswith('partial_time') and n>=2:
                sale(i,1,op*.9995,'time')
        # Trailing levels use ONLY highs from prior completed candles. The fill candle
        # cannot arm or raise the stop; no same-bar target and trailing exit on one lot.
        for i,z in sorted(list(self.held.items()),key=lambda a:(a[1][1],a[0])):
            if i in sold_this_bar or rule.startswith('hold'):continue
            b,s,q,d,n,bt=z
            follow=is_trail or (is_split and i in self.split_done)
            if not follow:
                if h<s*(1+strict) or h<s+base.tick(s,self.old)-1e-8:
                    if not is_split:break
                    continue
                units=1 if is_split and n>=2 else n
                reason='split_target' if units<n else 'target'
                if not sale(i,units,s,reason):
                    # Preserve the original sorted target engine's stop-on-budget rule.
                    if not is_split:break
                continue
            peak=self.trail_peak.get(i,b)
            # Activation must have been observed before this candle.
            if peak<b*(1+activation):continue
            stop=base.rp(peak*(1-trail_gap),self.old)
            if l>stop:continue
            # Conservative gap handling: no fill above the opening price.
            sale(i,n,min(op,stop)*.9995,'trail')
        # Update peaks for only positions held before the current candle, AFTER all exits.
        # For split legs, the first target-hit candle can arm the next candle, never itself.
        for i in existing & set(self.held):
            b,s,q,d,n,bt=self.held[i]
            if is_trail or rule=='exit_reversal' or (is_split and i in self.split_done):
                self.trail_peak[i]=max(self.trail_peak.get(i,b),h)
        for i,n in sorted(chosen.items(),key=lambda a:(-self.idle[a[0]][0],a[0])):
            b,s=self.idle[i]
            if limit<n or l>b*(1-strict) or l>b-base.tick(b,self.old)+1e-8:break
            self.idle.pop(i);amt=S*n;d=amt*(1+fee);q=amt/b
            cash_delta-=d;spent+=d;self.qty+=q;self.cost+=d;self.units+=n;self.fees+=amt*fee;self.buys+=1;self.units_bought+=n;limit-=n
            gap=self.exit_choices.get(i,.03)
            s=base.rp(b*(1+gap),self.old,True)
            self.held[i]=(b,s,q,d,n,t);self.trail_peak[i]=b
        for i,b,s in pending:self.add(i,b,s)
        assert self.units>=0 and self.units<=24 and self.qty>=-1e-6 and abs(self.cost-self.units*S*(1+fee))<1e-4
        return cash_delta,spent
def run(prep,period,rule,profile,model,coins):
    data,times,context,(phase,liq)=prep
    fee,strict,part=base.PROFILES[profile];debit=S*(1+fee);cap=216 if rule=='exit72_216' else 288 if rule=='exit72_288' else 144;cash=TOTAL;books={};marks={};prev={}
    peak=TOTAL;mdd=0.;invsum=0.;peakcost=0.;ep_units=Counter();peak_ep=0;events=[];opened={};n=6
    event_cap={'open48':48,'open72':72,'open96':96}.get(rule)
    forced_slots={};cool={};refresh=set();risk_block=0;peak_loss=0.;peak_open_episode=0;peak_aged=0;recycled=0;recycled_pnl=0.;recycle_wait=[];recycled_open=0
    omit=set()
    if rule.startswith('omit'):
        d=defaultdict(float)
        with (R/'grid_g125_events_full450_strict_target120.csv').open() as fp:
            for row in csv.DictReader(fp):d[row['episode']]+=float(row['pnl'])
        ranking=sorted(d,key=d.get,reverse=True)
        omit=set(ranking[:1 if rule=='omit_top1' else 3])
    loss_cut=None;models=json.loads((R/'grid_g113_target_model.json').read_text())['models'];target_counts=Counter();notional_turnover=0.
    for t in times:
        hh=t.replace(minute=0,second=0,microsecond=0);p=phase.get(hh);ep=p[.6][1] if p and p[.6][0] else None
        held=sum(b.units for b in books.values());current={c:data[c][t] for c in coins if t in data[c]}
        # Prior marks only: no current-bar prices enter the reservation decision.
        loss=sum(max(0.,z[3]-z[2]*marks[c]*.9995*(1-fee)) for c,b in books.items() for z in b.held.values())
        peak_loss=max(peak_loss,loss)
        block=bool(loss_cut is not None and loss>=loss_cut) or (rule=='loss_scale' and loss>=36000.)
        risk_block+=int(block and ep is not None)
        ep_live=sum(e['units']-e['sold_units'] for e in opened.values() if ep is not None and e['episode']==ep.isoformat())
        candidates=[];new=set();probs={}
        for c,z in current.items():
            _,op,h,l,price,vol,f=z
            if c not in books:
                books[c]=Book(op,t);new.add(c);prev[c]=op;marks[c]=price;continue
            b=books[c];b.exit_choices={};b.prior_f=f
            gap=.015 if rule=='gap15' or (rule=='adaptive_gap' and f is not None and f[1][4]<.04) else .02
            if c in refresh:
                ids=list(b.idle);b.idle={};b.gap=gap;b.ladder(ids,prev[c]);b.anchor=prev[c];b.reset_t=t;refresh.remove(c)
            b.reset(t,prev[c],gap)
            if block or (c in cool and t<cool[c]):continue
            if f is None or not gx.allow('late6',hh,c,phase,liq,context):continue
            if ep is not None and ep.isoformat() in omit:continue
            # Expanded universe gets the same past liquidity guard as preceding study.
            if period=='expanded180' and not gx.allow('liquid_guard',hh,c,phase,liq,context):continue
            coef=base.v.coeff(model,f,b.cost)
            for i,(bid,ask) in b.idle.items():
                zz=base.v.raw(coef,bid,ask)
                if zz<math.log(.97/.03):continue
                prob=1/(1+math.exp(-max(-30.,min(30.,zz))));m=2 if prob>=.98 else 1
                if rule=='loss_scale' and loss>=18000.:m=1
                candidates.append((max(0.,math.log(prev[c]/bid)),c,i,m));probs[c,i]=prob
                b.exit_choices[i]=target_choice(rule,f,b,bid,ask,models)
        rem=cap-held
        if event_cap is not None and ep is not None:rem=min(rem,max(0,event_cap-ep_live))
        chosen=defaultdict(dict);cr=Counter();funds=0.
        for dist,c,i,m in sorted(candidates):
            if rem<=0:break
            if m>rem or m>24-books[c].units-cr[c]:continue
            extra=m*debit+(B*.2 if not chosen[c] else 0.)
            if funds+extra>cash+1e-6:continue
            chosen[c][i]=m;cr[c]+=m;funds+=extra;rem-=m
        assert held+sum(cr.values())<=cap and funds<=cash+1e-5
        if event_cap is not None and ep is not None:assert ep_live+sum(cr.values())<=event_cap
        net=spent=0.;filled=0
        for c,z in current.items():
            _,op,h,l,price,vol,f=z;b=books[c];oldprev=prev[c];prev[c]=price;marks[c]=price
            if c in new:continue
            dd,ss=b.bar(t,h,l,vol,chosen[c],fee,strict,part,op,oldprev,rule);net+=dd;spent+=ss
            for i,bt,units,px,pnl,reason in b.sale_log:
                e=opened[c,i];e['pnl']+=pnl;e['sold_units']+=units;e['sales']+=1
                if reason=='time':
                    e['forced_units']+=units;e['forced_pnl']+=pnl
                    if i not in b.held:
                        forced_slots[c,i]=t
                        if rule in ('cool6','cool24'):cool[c]=t+timedelta(hours=6 if rule=='cool6' else 24)
                        if rule=='recenter':refresh.add(c)
                assert e['sold_units']<=e['units']
                if e['sold_units']==e['units']:
                    assert i not in b.held
                    e.update(closed=1,exit=t.isoformat(),hours=(t-bt).total_seconds()/3600);del opened[c,i]
            for i,m in chosen[c].items():
                if i not in b.held or b.held[i][5]!=t:continue
                assert (c,i) not in opened
                e=dict(period=period,rule=rule,profile=profile,coin=c,entry=t.isoformat(),episode=ep.isoformat() if ep else '',units=m,prob=probs[c,i],pnl=0.,sold_units=0,forced_units=0,forced_pnl=0.,sales=0,closed=0,exit='',hours=0.,timeout=b.deadlines.get(i,0))
                last=forced_slots.pop((c,i),None)
                bid,ask,qty,d,nn,bt=b.held[i]
                e.update(entry_price=bid,target_price=ask,target_gap=b.exit_choices.get(i,.02),entry_distance=math.log(oldprev/bid),rv24=f[1][4],r24=f[1][1],r168=f[1][3])
                target_counts[str(e['target_gap'])]+=1;notional_turnover+=S*m
                e['recycled']=int(last is not None);e['recycle_hours']=(t-last).total_seconds()/3600 if last is not None else -1.
                if last is not None:assert t>last
                events.append(e);opened[c,i]=e;filled+=m
        assert spent<=sum(cr.values())*debit+1e-4
        if ep is not None:
            ep_units[ep]+=filled;peak_ep=max(peak_ep,ep_units[ep])
            if event_cap is not None:
                live=sum(e['units']-e['sold_units'] for e in opened.values() if e['episode']==ep.isoformat())
                assert live<=event_cap
            live=sum(e['units']-e['sold_units'] for e in opened.values() if e['episode']==ep.isoformat())
            peak_open_episode=max(peak_open_episode,live)
        cash+=net;assert cash>=-1e-5
        cost=sum(b.cost for b in books.values());inv=sum(b.qty*marks[c] for c,b in books.items());nav=cash+inv
        assert sum(b.units for b in books.values())<=cap
        peak=max(peak,nav);mdd=min(mdd,nav/peak-1);invsum+=inv/nav;peakcost=max(peakcost,cost)
        peak_aged=max(peak_aged,sum(z[4] for b in books.values() for z in b.held.values() if t-z[5]>=72*timedelta(hours=1)))
    real=sum(b.real for b in books.values());unreal=inv-cost;err=abs(nav-TOTAL-real-unreal);assert err<1e-4
    final=cash+inv*.9995*(1-fee)
    for (c,i),e in opened.items():
        b,s,q,d,n,bt=books[c].held[i];e['pnl']+=q*marks[c]*.9995*(1-fee)-d;e.update(exit=times[-1].isoformat(),hours=(times[-1]-bt).total_seconds()/3600)
    ee=abs(sum(e['pnl'] for e in events)-(final-TOTAL));assert ee<1e-4,(rule,ee)
    if events:base.g.write(f'grid_g131_events_{period}_{profile}_{rule}.csv',events)
    recycled_events=[e for e in events if e['recycled']]
    recycled=len(recycled_events);recycled_pnl=sum(e['pnl'] for e in recycled_events)
    recycled_open=sum(not e['closed'] for e in recycled_events)
    recycle_wait=st.median(e['recycle_hours'] for e in recycled_events) if recycled else -1.
    return dict(omitted_episodes=len(omit),trail_sales=sum(b.trail_sales for b in books.values()),split_sales=sum(b.split_sales for b in books.values()),time_partials=sum(b.time_partials for b in books.values()),target_counts=json.dumps(target_counts),notional_turnover=notional_turnover,cap_units=cap,recycled=recycled,recycled_pnl=recycled_pnl,recycled_open=recycled_open,recycle_wait=recycle_wait,peak_gross_loss=peak_loss,risk_block=risk_block,peak_open_episode_units=peak_open_episode,peak_aged_units=peak_aged,period=period,profile=profile,rule=rule,coins=len(coins),liq_ret=100*(final/TOTAL-1),profit=final-TOTAL,mdd=100*mdd,cycles=sum(b.cycles for b in books.values()),buys=sum(b.buys for b in books.values()),forced=sum(b.forced for b in books.values()),forced_pnl=sum(e['forced_pnl'] for e in events),partial=sum(b.partial for b in books.values()),adjusted=sum(b.target_adjusted for b in books.values()),adaptive_entries=sum(b.adapt_count for b in books.values()),max_episode_units=peak_ep,episodes=len(ep_units),inventory=100*invsum/len(times),peak_cost=peakcost,ending_cost=cost,pnl_error=err,event_error=ee)
def prepare_local(period):
    if period in ('recent21m','recent21h'):
        import grid_crash_context as ctx
        import grid_order_v4 as v
        coins=list(v.o.COINS)
        start=END-21*DAY
        unit=1 if period.endswith('m') else 60
        a={c:v.o.prep(c,('cross_21d_1m' if unit==1 else '60m_465d',start,END,False,period,unit,'60m_465d')) for c in coins}
        data={c:{z[0]:z for z in zz} for c,zz in a.items()}
        times=sorted({t for zz in data.values() for t in zz})
        context=ctx.build(coins)
        return (data,times,context,gx.build(context,coins,None,period)),coins
    prep=base.prepare(period)
    return prep,list(base.COINS)
def worker(task):
    period,profile,rules=task
    prep,coins=prepare_local(period)
    m=json.loads((R/'grid_order_v4_frozen.json').read_text())['p'];m=dict(weights=m['weights'][2],bias=m['bias'][2]);out=[]
    for rule in rules:
        z=run(prep,period,rule,profile,m,coins);out.append(z)
        print('RESULT',period,profile,rule,*[round(z[k],6) for k in ['liq_ret','profit','mdd','cycles','forced','trail_sales','split_sales','time_partials','ending_cost','inventory']],flush=True)
        base.g.write(f'grid_g131_{period}_{profile}_{rules[0]}_partial.csv',out)
    return out
def tests():
    from datetime import datetime
    t=datetime(2026,1,1)
    # The entry candle has an extreme high: it must NOT arm the trail.
    b=Book(100000.,t);i=max(b.idle);p,s=b.idle[i];b.exit_choices[i]=.03
    b.bar(t,p*1.2,p*.98,1e6,{i:2},.001,.0015,.0001,p,p,'trail3_15')
    assert b.units==2 and b.trail_peak[i]==p
    # First post-entry bar reaches activation and crosses the theoretical new stop;
    # cannot exit on that same bar because the new peak was not known at its start.
    b.bar(t+timedelta(hours=1),p*1.06,p*.98,1e6,{},.001,.0015,.0001,p,p,'trail3_15')
    assert b.units==2 and b.trail_sales==0 and b.trail_peak[i]==p*1.06
    d,_=b.bar(t+timedelta(hours=2),p*1.06,p*1.01,1e6,{},.001,.0015,.0001,p*1.02,p,'trail3_15')
    assert b.units==0 and b.trail_sales==1 and abs(b.real-(d-12012.))<1e-5
    # Partial fixed target, then trailing only from the following candle.
    b=Book(100000.,t);i=max(b.idle);p,s=b.idle[i];b.exit_choices[i]=.03
    b.bar(t,p*1.1,p*.98,1e6,{i:2},.001,.0015,.0001,p,p,'split3_15')
    x,_=b.bar(t+timedelta(hours=1),p*1.08,p*.98,1e6,{},.001,.0015,.0001,p,p,'split3_15')
    assert b.units==1 and b.split_sales==1 and b.trail_sales==0
    y,_=b.bar(t+timedelta(hours=2),p*1.08,p*1.02,1e6,{},.001,.0015,.0001,p*1.03,p,'split3_15')
    assert b.units==0 and b.trail_sales==1 and abs(b.real-(x+y-12012.))<1e-5
    b=Book(100000.,t);i=max(b.idle);p,s=b.idle[i];b.exit_choices[i]=.12
    b.bar(t,p*1.2,p*.98,1e6,{i:2},.001,.0015,.0001,p,p,'hold24')
    b.bar(t+timedelta(hours=1),p*1.3,p*.98,1e6,{},.001,.0015,.0001,p,p,'hold24')
    assert b.units==2 and b.cycles==0
    d,_=b.bar(t+timedelta(hours=24),p*1.3,p*.98,1e6,{},.001,.0015,.0001,p*1.1,p,'hold24')
    assert b.units==0 and b.forced==1 and abs(b.real-(d-12012.))<1e-5
    print('HOLD_ONLY_AND_CAUSAL_EXIT_TEST_PASS',flush=True)
if __name__=='__main__':
    tests();mode=sys.argv[1] if len(sys.argv)>1 else 'core'
    if mode=='core':
        tasks=[(p,'strict',r) for p in ['full450','full180'] for r in [RULES[:3],RULES[3:8],RULES[8:]]]
    elif mode=='additional':
        tasks=[(p,'strict',['target120','target150','target200','hold24','hold72','hold120']) for p in ['expanded180','pretrain121','julaug62']]
    elif mode=='omit':
        tasks=[('full450','strict',[r]) for r in ['omit_top1','omit_top3']]
    else:
        tasks=[('recent21m','strict',['target120','target150','target200','hold24','hold72','hold120'])]
    print('TASKS',mode,sum(len(z[-1]) for z in tasks),flush=True)
    with ProcessPoolExecutor(max_workers=min(6,len(tasks))) as e:r=[z for a in e.map(worker,tasks) for z in a]
    base.g.write(f'grid_g131_{mode}_results.csv',r)
    print('COMPLETE',mode,len(r),'PNL',max(z['pnl_error'] for z in r),'EVENT',max(z['event_error'] for z in r),flush=True)
    if mode in ('core','additional'):
        refs=[]
        for name in ['core','additional']:refs+=list(csv.DictReader((R/f'grid_g125_{name}_results.csv').open()))
        for z in r:
            if z['rule']=='target120':
                a=next(q for q in refs if q['period']==z['period'] and q['rule']==z['rule'])
                assert abs(float(a['liq_ret'])-z['liq_ret'])<1e-9,(z,a)
        print('BASELINE_MATCH_PASS',flush=True)
