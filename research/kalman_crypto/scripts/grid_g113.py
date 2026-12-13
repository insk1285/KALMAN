"""G101-G104: matched exit policies and episode caps, no live orders.
Partial exits retain proportional cost basis; online recovery estimates use matured observations."""
import csv,math,json,statistics as st,sys
from collections import defaultdict,Counter,deque
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
import grid_g96 as base
import grid_g96_context as gx
R=base.R;S=base.S;B=base.B;TOTAL=base.TOTAL;DAY=base.DAY;END=base.END
RULES=['exit72','target25','target30','vol_target','model_target','target25_120','target30_120','exit72_216','exit72_288']
def target_choice(rule,f,b,bid,ask,models):
    if rule.startswith('target25'):return .025
    if rule.startswith('target30'):return .03
    if rule=='vol_target':
        return .03 if f[1][4]>=.07 else .025 if f[1][4]>=.04 else .02
    if rule=='model_target':
        x=base.v.o.vector(f,bid,ask,b.cost)
        out=[]
        for m in models:
            z=m['hit']['bias']+sum(i*j for i,j in zip(m['hit']['weights'],x))
            p=1/(1+math.exp(-max(-30.,min(30.,z))))
            ev=m['ev']['bias']+sum(i*j for i,j in zip(m['ev']['weights'],x))
            if m['gap']==.02 or p>=.85:out.append((ev,-m['gap'],m['gap']))
        return max(out)[2]
    return .02
class Book(base.Book):
    def __init__(self,p,t):
        super().__init__(p,t)
        self.exit_choices={};self.tranches={};self.deadlines={};self.track={};self.mature=deque();self.sale_log=[];self.partial=0;self.forced=0;self.target_adjusted=0;self.adapt_count=0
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
        limit=int(vol*l*part/S);pending=[];cash_delta=0.;spent=0.;self.sale_log=[]
        self.advance_maturity(t)
        # Adjust resting targets before the bar. Price and fee-aware rounded target.
        for i,z in list(self.held.items()):
            b,s,q,d,n,bt=z;age=(t-bt).total_seconds()/3600
            if (rule=='target48' and age>=48) or (rule=='breakeven72' and age>=72):
                margin=.005 if rule=='target48' else 0.
                target=base.rp(d/q*(1+margin)/(1-fee),self.old,True)
                if target<s:
                    self.held[i]=(b,target,q,d,n,bt);self.target_adjusted+=1
        def sale(i,units,px,reason):
            nonlocal limit,cash_delta
            b,s,q,d,n,bt=self.held[i];fraction=units/n;sq=q*fraction;sd=d*fraction;gross=sq*px
            need=math.ceil(gross/S-1e-10)
            if gross<5000 or need>limit:return False
            net=gross*(1-fee);cash_delta+=net;self.qty-=sq;self.cost-=sd;self.units-=units;self.real+=net-sd;self.fees+=gross*fee;self.units_sold+=units;limit-=need
            self.sale_log.append((i,bt,units,px,net-sd,reason))
            if reason=='target':self.grid+=net-sd
            else:self.forced+=1
            if units<n:
                self.held[i]=(b,s,q-sq,d-sd,n-units,bt);self.partial+=1
            else:
                self.held.pop(i);self.tranches.pop(i,None);self.deadlines.pop(i,None)
                if reason=='target':self.cycles+=1
                p2=base.rp(b if reason=='target' or rule=='reuse_bid' else min(b,prior/(1+self.gap)),self.old)
                pending.append((i,p2,base.rp(p2*(1+self.gap),self.old,True)))
            return True
        # Age policy fixed at entry for adaptive timeout. All age exits decided before current bar.
        fixed=120 if rule.endswith('_120') else 72
        for i,z in sorted(self.held.items(),key=lambda a:(a[1][5],a[0])):
            bid,ask,q,d,n,bt=z;age=(t-bt).total_seconds()/3600
            units=0
            if fixed and age>=fixed:units=n
            elif rule=='adaptive_timeout' and age>=self.deadlines[i]:units=n
            elif rule in ('partial72','partial48'):
                if age>=168:units=n
                elif age>=(72 if rule=='partial72' else 48) and n>=2 and not self.tranches.get(i):
                    units=1
            if units and sale(i,units,op*.9995,'time'):
                if i in self.held:self.tranches[i]=True
        # Previously held exits only. No reuse of same-bar sale proceeds.
        for i,z in sorted(self.held.items(),key=lambda a:(a[1][1],a[0])):
            b,s,q,d,n,bt=z
            if limit<=0 or h<s*(1+strict) or h<s+base.tick(s,self.old)-1e-8:break
            if not sale(i,n,s,'target'):break
        # Update hypothetical original target hits with this completed candle; not a same-bar decision.
        if rule=='adaptive_timeout':
            for key,(bt,target,hit) in list(self.track.items()):
                if hit is None and t>bt and h>=max(target*(1+strict),target+base.tick(target,self.old)-1e-8):
                    self.track[key]=(bt,target,(t-bt).total_seconds()/3600)
        for i,n in sorted(chosen.items(),key=lambda a:(-self.idle[a[0]][0],a[0])):
            b,s=self.idle[i]
            if limit<n or l>b*(1-strict) or l>b-base.tick(b,self.old)+1e-8:break
            self.idle.pop(i);amt=S*n;d=amt*(1+fee);q=amt/b
            cash_delta-=d;spent+=d;self.qty+=q;self.cost+=d;self.units+=n;self.fees+=amt*fee;self.buys+=1;self.units_bought+=n;limit-=n
            # The admission model always uses the original 2% target; this separately chooses
            # the held sell limit at decision time, before the fill candle is observed.
            chosen_gap=self.exit_choices.get(i,.02)
            if chosen_gap!=.02:s=base.rp(b*(1+chosen_gap),self.old,True)
            self.held[i]=(b,s,q,d,n,t)
            if rule=='adaptive_timeout':
                self.deadlines[i]=self.timeout(t);self.adapt_count+=int(len(self.mature)>=8)
                self.track[i,t]=(t,s,None)
        for i,b,s in pending:self.add(i,b,s)
        assert self.units>=0 and self.units<=24 and self.qty>=-1e-6 and abs(self.cost-self.units*S*(1+fee))<1e-4
        return cash_delta,spent
def run(prep,period,rule,profile,model,coins):
    data,times,context,(phase,liq)=prep
    fee,strict,part=base.PROFILES[profile];debit=S*(1+fee);cap=216 if rule=='exit72_216' else 288 if rule=='exit72_288' else 144;cash=TOTAL;books={};marks={};prev={}
    peak=TOTAL;mdd=0.;invsum=0.;peakcost=0.;ep_units=Counter();peak_ep=0;events=[];opened={};n=6
    event_cap={'open48':48,'open72':72,'open96':96}.get(rule)
    forced_slots={};cool={};refresh=set();risk_block=0;peak_loss=0.;peak_open_episode=0;peak_aged=0;recycled=0;recycled_pnl=0.;recycle_wait=[];recycled_open=0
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
            b=books[c];b.exit_choices={}
            gap=.015 if rule=='gap15' or (rule=='adaptive_gap' and f is not None and f[1][4]<.04) else .02
            if c in refresh:
                ids=list(b.idle);b.idle={};b.gap=gap;b.ladder(ids,prev[c]);b.anchor=prev[c];b.reset_t=t;refresh.remove(c)
            b.reset(t,prev[c],gap)
            if block or (c in cool and t<cool[c]):continue
            if f is None or not gx.allow('late6',hh,c,phase,liq,context):continue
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
                if reason!='target':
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
    if events:base.g.write(f'grid_g113_events_{period}_{profile}_{rule}.csv',events)
    recycled_events=[e for e in events if e['recycled']]
    recycled=len(recycled_events);recycled_pnl=sum(e['pnl'] for e in recycled_events)
    recycled_open=sum(not e['closed'] for e in recycled_events)
    recycle_wait=st.median(e['recycle_hours'] for e in recycled_events) if recycled else -1.
    return dict(target_counts=json.dumps(target_counts),notional_turnover=notional_turnover,cap_units=cap,recycled=recycled,recycled_pnl=recycled_pnl,recycled_open=recycled_open,recycle_wait=recycle_wait,peak_gross_loss=peak_loss,risk_block=risk_block,peak_open_episode_units=peak_open_episode,peak_aged_units=peak_aged,period=period,profile=profile,rule=rule,coins=len(coins),liq_ret=100*(final/TOTAL-1),profit=final-TOTAL,mdd=100*mdd,cycles=sum(b.cycles for b in books.values()),buys=sum(b.buys for b in books.values()),forced=sum(b.forced for b in books.values()),forced_pnl=sum(e['forced_pnl'] for e in events),partial=sum(b.partial for b in books.values()),adjusted=sum(b.target_adjusted for b in books.values()),adaptive_entries=sum(b.adapt_count for b in books.values()),max_episode_units=peak_ep,episodes=len(ep_units),inventory=100*invsum/len(times),peak_cost=peakcost,ending_cost=cost,pnl_error=err,event_error=ee)
def worker(task):
    period,profile,rules=task
    prep=base.prepare(period);coins=list(base.COINS)
    m=json.loads((R/'grid_order_v4_frozen.json').read_text())['p'];m=dict(weights=m['weights'][2],bias=m['bias'][2]);out=[]
    for rule in rules:
        z=run(prep,period,rule,profile,m,coins);out.append(z)
        print('RESULT',period,profile,rule,*[round(z[k],6) for k in ['liq_ret','profit','mdd','cycles','forced','inventory','peak_cost','ending_cost','notional_turnover','cap_units']],flush=True)
        base.g.write(f'grid_g113_{period}_{profile}_{rules[0]}_partial.csv',out)
    return out
def tests():
    from datetime import datetime
    t=datetime(2026,1,1);b=Book(100000.,t);i=max(b.idle);p,s=b.idle[i]
    b.exit_choices[i]=.03
    b.bar(t,s,p*.98,1e6,{i:2},.001,.0015,.0001,100000.,100000.,'target30')
    assert b.units==2 and b.held[i][1]>=p*1.03-1e-8 and b.cycles==0
    target=b.held[i][1]
    d,_=b.bar(t+timedelta(hours=1),target*1.01,p*.95,1e6,{},.001,.0015,.0001,p*.95,p*.95,'target30')
    assert b.units==0 and b.cycles==1 and abs(b.real-(d-12012.))<1e-5
    print('TARGET_SEPARATION_TEST_PASS',flush=True)
if __name__=='__main__':
    tests();mode=sys.argv[1] if len(sys.argv)>1 else 'core'
    if mode=='core':
        tasks=[(p,'strict',r) for p in ['full450','full180'] for r in [RULES[:5],RULES[5:]]]
    else:
        tasks=[(p,'strict',['exit72','target25','target30','model_target','target30_120','exit72_216']) for p in ['expanded180','pretrain121','julaug62']]
    print('TASKS',mode,sum(len(z[-1]) for z in tasks),flush=True)
    with ProcessPoolExecutor(max_workers=min(5,len(tasks))) as e:r=[z for a in e.map(worker,tasks) for z in a]
    base.g.write(f'grid_g113_{mode}_results.csv',r)
    print('COMPLETE',mode,len(r),'PNL',max(z['pnl_error'] for z in r),'EVENT',max(z['event_error'] for z in r),flush=True)
    refs=[]
    for name in ['core','additional']:refs+=list(csv.DictReader((R/f'grid_g107_{name}_results.csv').open()))
    for z in r:
        if z['rule']=='exit72':
            a=next(q for q in refs if q['period']==z['period'] and q['rule']==z['rule'])
            assert abs(float(a['liq_ret'])-z['liq_ret'])<1e-9,(z,a)
    print('BASELINE_MATCH_PASS',flush=True)
