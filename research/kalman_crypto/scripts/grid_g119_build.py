"""G119-124: fixed wider exits, causal trailing and split exit replay. No exchange orders."""
from pathlib import Path
import os
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
s=(R/'grid_g113.py').read_text(encoding='utf-8-sig')
def sub(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
a=s.index('RULES=')
b=s.index('class Book(',a)
s=s[:a]+'''RULES=['target30','target40','target50','target60','trail3_15','trail3_25','trail4_20','split3_15','split3_25','split3_15_partial_time','mix35']
def target_choice(rule,f,b,bid,ask,models):
    if rule.startswith('target40'):return .04
    if rule.startswith('target50'):return .05
    if rule.startswith('target60'):return .06
    if rule=='mix35':return .05 if f[1][4]>=.07 and f[1][3]<=-.08 else .03
    return .03
'''+s[b:]
sub('self.exit_choices={};self.tranches={};','self.exit_choices={};self.trail_peak={};self.split_done=set();self.trail_sales=0;self.split_sales=0;self.time_partials=0;self.tranches={};')
a=s.index('    def bar(self,t,h,l,vol,chosen,fee,strict,part,op,prior,rule):')
b=s.index('def run(',a)
s=s[:a]+'''    def bar(self,t,h,l,vol,chosen,fee,strict,part,op,prior,rule):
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
            if (t-bt).total_seconds()/3600<72:continue
            if not sale(i,n,op*.9995,'time') and rule.endswith('partial_time') and n>=2:
                sale(i,1,op*.9995,'time')
        # Trailing levels use ONLY highs from prior completed candles. The fill candle
        # cannot arm or raise the stop; no same-bar target and trailing exit on one lot.
        for i,z in sorted(list(self.held.items()),key=lambda a:(a[1][1],a[0])):
            if i in sold_this_bar:continue
            b,s,q,d,n,bt=z
            follow=is_trail or (is_split and i in self.split_done)
            if not follow:
                if h<s*(1+strict) or h<s+base.tick(s,self.old)-1e-8:continue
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
            if is_trail or (is_split and i in self.split_done):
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
'''+s[b:]
# Preserve fixed 3% baseline: original target loop breaks if first ascending target not hit.
sub("if h<s*(1+strict) or h<s+base.tick(s,self.old)-1e-8:continue","if h<s*(1+strict) or h<s+base.tick(s,self.old)-1e-8:\n                    if not is_split:break\n                    continue")
sub("if reason!='target':\n                    e['forced_units']+=units;e['forced_pnl']+=pnl","if reason=='time':\n                    e['forced_units']+=units;e['forced_pnl']+=pnl")
sub("return dict(target_counts=json.dumps(target_counts),","return dict(trail_sales=sum(b.trail_sales for b in books.values()),split_sales=sum(b.split_sales for b in books.values()),time_partials=sum(b.time_partials for b in books.values()),target_counts=json.dumps(target_counts),")
s=s.replace('grid_g113_events_','grid_g119_events_').replace('grid_g113_{period}','grid_g119_{period}')
s=s.replace("['liq_ret','profit','mdd','cycles','forced','inventory','peak_cost','ending_cost','notional_turnover','cap_units']","['liq_ret','profit','mdd','cycles','forced','trail_sales','split_sales','time_partials','ending_cost','inventory']")
s=s[:s.index('def tests():')]+'''def tests():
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
    print('TRAIL_CAUSAL_SPLIT_TEST_PASS',flush=True)
if __name__=='__main__':
    tests();mode=sys.argv[1] if len(sys.argv)>1 else 'core'
    if mode=='core':
        tasks=[(p,'strict',r) for p in ['full450','full180'] for r in [RULES[:4],RULES[4:8],RULES[8:]]]
    else:
        tasks=[(p,'strict',['target30','target40','target50','target60','trail3_15','split3_15','split3_15_partial_time']) for p in ['expanded180','pretrain121','julaug62']]
    print('TASKS',mode,sum(len(z[-1]) for z in tasks),flush=True)
    with ProcessPoolExecutor(max_workers=min(6,len(tasks))) as e:r=[z for a in e.map(worker,tasks) for z in a]
    base.g.write(f'grid_g119_{mode}_results.csv',r)
    print('COMPLETE',mode,len(r),'PNL',max(z['pnl_error'] for z in r),'EVENT',max(z['event_error'] for z in r),flush=True)
    refs=[]
    for name in ['core','additional']:refs+=list(csv.DictReader((R/f'grid_g113_{name}_results.csv').open()))
    for z in r:
        if z['rule']=='target30':
            a=next(q for q in refs if q['period']==z['period'] and q['rule']==z['rule'])
            assert abs(float(a['liq_ret'])-z['liq_ret'])<1e-9,(z,a)
    print('BASELINE_MATCH_PASS',flush=True)
'''
(R/'grid_g119.py').write_text(s,encoding='utf8')
print('G119_BUILD_PASS',flush=True)

