"""G153/G154 retrospective-only reservation sensitivity.
Never writes the frozen account. Same frozen admission and exit rules.
Total simulated capital remains 7.2m; cash outside exchange cannot fund bids.
The step method derives from grid_g130_paper.py, with only reservation/counter/trace changes.
"""
import csv,json,math,hashlib,statistics as st
from collections import defaultdict,Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime,timedelta
import grid_g138_forward as f
import grid_g131 as historical
from grid_g130_paper import B,S,TOTAL,g,gx
R=f.R;H=f.H
TargetBook=f.FrozenBook
SCENARIOS=[('baseline',7200000,240000),('zero_1m',1000000,0),('zero_600k',600000,0),('buffer60k_2m',2000000,60000)]
POLICIES=['target60','target120','hold72']
class Counterfactual(f.paper.Paper):
    def __init__(self,coins,model,rule,exchange_cash,buffer):
        super().__init__(coins,model,rule=rule)
        assert 0<exchange_cash<=TOTAL and buffer>=0
        self.reserve=TOTAL-exchange_cash;self.cash=exchange_cash;self.exchange_cash=exchange_cash
        self.buffer=buffer;self.rejected=0;self.blocked_bars=set()
    def step(self,t,rows,context,phase,liq):
        if self.last is not None and t<=self.last:raise ValueError('duplicate or out-of-order candle')
        if not rows:raise ValueError('empty bar')
        held_units=sum(b.units for b in self.books.values())
        hh=t.replace(minute=0,second=0,microsecond=0)
        candidates=[];new=set();probs={}
        for c in self.coins:
            if c not in rows:continue
            tt,op,h,l,p,vol,f=rows[c];assert tt==t
            if c not in self.books:
                self.books[c]=TargetBook(op,t);self.prev[c]=op;self.marks[c]=p;new.add(c);continue
            b=self.books[c];b.reset(t,self.prev[c],.02)
            if f is None or not gx.allow("late6",hh,c,phase,liq,context):continue
            coef=g.v.coeff(self.model,f,b.cost)
            cut=math.log(.97/.03)
            for i,(bid,ask) in b.idle.items():
                z=g.v.raw(coef,bid,ask)
                if z<cut:continue
                prob=1/(1+math.exp(-max(-30.,min(30.,z))))
                m=2 if prob>=.98 else 1
                candidates.append((max(0.,math.log(self.prev[c]/bid)),c,i,m));probs[c,i]=prob
        rem=self.cap-held_units;chosen=defaultdict(dict);coin_reserved=Counter();funds=0.
        for dist,c,i,m in sorted(candidates):
            if rem<=0:break
            room=24-self.books[c].units-coin_reserved[c]
            if m>room or m>rem:continue
            extra=m*self.debit+(self.buffer if not chosen[c] else 0.)
            if funds+extra>self.cash+1e-6:
                self.rejected+=1;self.blocked_bars.add(t);continue
            chosen[c][i]=m;coin_reserved[c]+=m;funds+=extra;rem-=m
        assert held_units+sum(coin_reserved.values())<=self.cap and funds<=self.cash+1e-5
        net=spent=0.;stamp=t.isoformat()
        for c in self.coins:
            if c not in rows:continue
            _,op,h,l,p,vol,f=rows[c];b=self.books[c];prev=self.prev[c];self.prev[c]=p;self.marks[c]=p
            if c in new:continue
            prior=b.held.copy()
            dd,ss=b.bar(t,h,l,vol,chosen[c],self.fee,self.strict,self.part,op,prev,self.rule);net+=dd;spent+=ss
            for i,z in prior.items():
                if i in b.held:continue
                bid,ask,q,d,n,bt=z;px,reason=b.exit_log[i];credit=q*px*(1-self.fee)
                self.ledger.append(dict(time=stamp,coin=c,slot=i,side='sell',units=n,price=px,qty=q,cash_delta=credit,pnl=credit-d,reason=reason,entry=bt.isoformat()))
            for i in chosen[c]:
                if i not in b.held or i in prior:continue
                bid,ask,q,d,n,bt=b.held[i]
                self.ledger.append(dict(time=stamp,coin=c,slot=i,side='buy',units=n,price=bid,qty=q,cash_delta=-d,pnl=0.,reason='model_admission',entry=stamp,prob=probs[c,i]))
        assert spent<=sum(coin_reserved.values())*self.debit+1e-4
        self.cash+=net;assert self.cash>=-1e-4
        units=sum(b.units for b in self.books.values());cost=sum(b.cost for b in self.books.values());assert units<=self.cap and abs(cost-units*self.debit)<1e-3
        inv=sum(b.qty*self.marks[c] for c,b in self.books.items());self.nav=self.reserve+self.cash+inv
        real=sum(b.real for b in self.books.values());assert abs(self.nav-TOTAL-real-(inv-cost))<1e-4
        self.peak=max(self.peak,self.nav);self.mdd=min(self.mdd,self.nav/self.peak-1)
        self.last=t;self.bars+=1
        self.trace.append(dict(active_reserved_coins=len(coin_reserved),time=stamp,nav=self.nav,cash=self.reserve+self.cash,held_cost=cost,held_units=units,reserved_units=sum(coin_reserved.values()),reserved_cash=funds))

def required(trace,buffer):
    prior=TOTAL;need=0.
    for x in trace:
        r=x['reserved_units']*S*1.001+x['active_reserved_coins']*buffer
        need=max(need,TOTAL-prior+r,TOTAL-x['cash']);prior=x['cash']
    return need
def episodes(a,phase):
    d=defaultdict(float);buys={}
    for e in a.ledger:
        t=datetime.fromisoformat(e['entry']);key=(e['coin'],int(e['slot']),e['entry'])
        p=phase[t][.6][1]
        assert p is not None
        ep=p.isoformat()
        if e['side']=='buy':buys[key]=(ep,-e['cash_delta'])
        else:
            tag,cost=buys.pop(key);assert tag==ep
            d[tag]+=e['pnl']
    for c,b in a.books.items():
        for i,(bid,ask,q,cost,n,bt) in b.held.items():
            tag,orig=buys.pop((c,i,bt.isoformat()));assert abs(orig-cost)<1e-5
            d[tag]+=q*a.marks[c]*.9995*(1-a.fee)-cost
    assert not buys
    assert abs(sum(d.values())-(a.summary()['liq_nav']-TOTAL))<1e-4
    return d
def save(name,rows):
    p=R/name;tmp=p.with_suffix('.tmp')
    with tmp.open('w',encoding='utf8',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    tmp.replace(p)
def work(task):
    period,rule=task;cfg,m=f.protocol();prep,coins=historical.prepare_local(period);data,times,ctx,(phase,liq)=prep
    ref=next(x for x in csv.DictReader((R/'grid_g137_comparison_results.csv').open()) if x['period']==period and x['rule']==rule and x['scenario']=='all')
    result=[];episode_rows=[];base=None;baseledger=None
    for name,funding,buffer in SCENARIOS:
        a=Counterfactual(coins,m,rule,funding,buffer)
        for t in times:a.step(t,{c:data[c][t] for c in coins if t in data[c]},ctx,phase,liq)
        z=a.summary();pnl=z['liq_nav']-TOTAL
        # Compare complete entries/exits, not just terminal return.
        ledger_hash=hashlib.sha256(json.dumps(a.ledger,sort_keys=True).encode()).hexdigest()
        if name=='baseline':
            assert abs(z['liq_ret']-float(ref['liq_ret']))<1e-9 and z['buys']==int(ref['buys']) and z['cycles']==int(ref['cycles'])
            assert a.rejected==0
            base=pnl;baseledger=ledger_hash
        # Isolated exchange-equity risk, using same positions and actual exchange cash.
        peak=funding;dd=0.
        for x in a.trace:
            nav=x['nav']-a.reserve;peak=max(peak,nav);dd=min(dd,nav/peak-1)
        ep=episodes(a,phase);top=sorted(ep.values(),reverse=True)[:3]
        for k,val in sorted(ep.items()):episode_rows.append(dict(period=period,rule=rule,scenario=name,episode=k,pnl_krw=val))
        days=450 if period=='full450' else 180
        q=dict(period=period,rule=rule,scenario=name,exchange_cash_krw=funding,buffer_per_coin_krw=buffer,profit_krw=pnl,delta_vs_baseline_krw=pnl-base,ret_total_pct=z['liq_ret'],ret_exchange_pct=100*pnl/funding,mdd_total_pct=z['mdd'],mdd_exchange_pct=100*dd,buys=z['buys'],cycles=z['cycles'],cash_rejected_candidates=a.rejected,cash_blocked_bars=len(a.blocked_bars),peak_held_cost_krw=max(x['held_cost'] for x in a.trace),peak_reserved_cash_krw=max(x['reserved_cash'] for x in a.trace),same_ledger_as_baseline=ledger_hash==baseledger,episodes=len(ep),positive_episodes=sum(v>0 for v in ep.values()),worst_episode_krw=min(ep.values()) if ep else 0.,top3_share_pct=100*sum(top)/pnl if pnl>0 else None,ex_top3_contribution_krw=pnl-sum(top))
        for b in (0,20000,60000,120000,240000):q['path_required_cash_buffer_'+str(b)]=required(a.trace,b)
        for rate in (.02,.03,.04):
            hurdle=funding*math.expm1(math.log1p(rate)*days/365)
            q['combined_excess_'+str(int(rate*100))+'pct_krw']=pnl-hurdle
        assert abs(sum(e['cash_delta'] for e in a.ledger)+funding-a.cash)<1e-4
        assert a.cash>=-1e-4
        if name=='baseline':assert abs(q['path_required_cash_buffer_240000']-4944864)<1e-5
        result.append(q)
        print('BUFFER',period,rule,name,'pnl',round(pnl,2),'blocked',q['cash_blocked_bars'],'same',q['same_ledger_as_baseline'],'mdd_exchange',round(q['mdd_exchange_pct'],4),flush=True)
    return result,episode_rows
def paired_sensitivity(result,events):
    groups=defaultdict(dict)
    for z in events:
        key=(z['period'],z['rule'],z['scenario'])
        assert z['episode'] not in groups[key]
        groups[key][z['episode']]=float(z['pnl_krw'])
    out=[]
    for x in result:
        k=(x['period'],x['rule'],x['scenario']);ref=groups[k[:2]+('baseline',)];v=groups[k]
        assert abs(sum(v.values())-float(x['profit_krw']))<1e-4
        delta={ep:v.get(ep,0.)-ref.get(ep,0.) for ep in sorted(ref.keys()|v.keys())}
        assert abs(sum(delta.values())-float(x['delta_vs_baseline_krw']))<1e-4
        if x['scenario']!='baseline':
            loo=[sum(delta.values())-d for d in delta.values()]
            out.append(dict(period=k[0],rule=k[1],scenario=k[2],paired_episodes=len(delta),improved=sum(d>1e-6 for d in delta.values()),worsened=sum(d< -1e-6 for d in delta.values()),unchanged=sum(abs(d)<=1e-6 for d in delta.values()),delta_krw=sum(delta.values()),leave_one_contribution_out_min=min(loo),leave_one_contribution_out_max=max(loo),note='Contribution sensitivity only; no omitted-event reexecution or independent statistical confidence.'))
    return out

def tests():
    a=[dict(reserved_units=10,active_reserved_coins=2,cash=TOTAL-60060),dict(reserved_units=5,active_reserved_coins=1,cash=TOTAL-10000)]
    assert abs(required(a,0)-90090)<1e-8
    assert abs(required(a,20000)-110090)<1e-8
    assert required([],240000)==0
    print('G153_REQUIRED_CASH_TEST_PASS',flush=True)
if __name__=='__main__':
    tests()
    tasks=[(p,r) for p in ['full450','full180'] for r in POLICIES]
    with ProcessPoolExecutor(max_workers=6) as ex:out=list(ex.map(work,tasks))
    result=[x for a,b in out for x in a];events=[x for a,b in out for x in b]
    assert len(result)==24
    save('grid_g153_buffer_results.csv',result);save('grid_g154_episode_results.csv',events)
    paired=paired_sensitivity(result,events);assert len(paired)==18
    save('grid_g154_paired_sensitivity.csv',paired)
    print('G153_COMPLETE',len(result),'episode_rows',len(events),flush=True)
