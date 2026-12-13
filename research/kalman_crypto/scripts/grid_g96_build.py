"""Causal phase/exit tests, preserve prior versions. Research only."""
import os,json
from pathlib import Path
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
s=(R/'grid_phase_replay.py').read_text(encoding='utf-8-sig')
def sub(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
sub('import grid_crash_phase as ph','import grid_crash_phase as ph\nimport grid_g96_context as gx')
sub('    def bar(self,t,h,l,vol,chosen,fee,strict,part):','    def bar(self,t,h,l,vol,chosen,fee,strict,part,op=None,prior=None,rule="late6"):')
sub('        limit=int(vol*l*part/S);pending=[];cash_delta=0.;notional_buys=0.', '''        limit=int(vol*l*part/S);pending=[];cash_delta=0.;notional_buys=0.
        self.exit_log={}
        maxage={'exit72':72,'exit168':168}.get(rule)
        if op is not None and (maxage or rule=='stop10'):
            # Time stop is known at bar start; loss trigger uses PREVIOUS close only.
            # Liquidate at open with slippage, subject to volume/minimum notional.
            for i,z in sorted(self.held.items(),key=lambda a:(a[1][5],a[0])):
                bid,ask,q,d,n,bt=z
                age=(t-bt).total_seconds()/3600
                if not ((maxage and age>=maxage) or (rule=='stop10' and prior is not None and prior<=bid*.90)):continue
                px=op*.9995;gross=q*px;need=math.ceil(gross/S-1e-10)
                if gross<5000 or need>limit:continue
                self.held.pop(i);net=gross*(1-fee);cash_delta+=net
                self.qty-=q;self.cost-=d;self.units-=n;self.real+=net-d;self.fees+=gross*fee;self.units_sold+=n;limit-=need
                self.exit_log[i]=(px,'time' if maxage else 'loss')
                p2=rp(min(bid,prior/(1+self.gap)),self.old);pending.append((i,p2,rp(p2*(1+self.gap),self.old,True)))''')
sub('self.held.pop(i);net=gross*(1-fee);cash_delta+=net\n            self.qty-=q;', 'self.held.pop(i);net=gross*(1-fee);cash_delta+=net\n            self.exit_log[i]=(s,"target")\n            self.qty-=q;')
sub('    if period in (\'expanded90\',\'core90\',\'recent21m\'):','''    if period in ('expanded180','pretrain121'):
        from datetime import datetime
        if period=='expanded180':
            extra=sorted(x.name.split('_')[0] for x in R.glob('*_grid_long195_60m.csv'))
            COINS=v.ALL+extra;start=END-180*DAY;end=END
            files={c:(v.fn(c) if c in v.ALL else 'grid_long195_60m') for c in COINS}
        else:
            COINS=[c for c in v.ALL if (R/f'{c}_grid_pretrain195_60m.csv').exists()]
            assert len(COINS)>=14 and 'BTC' in COINS,('insufficient pretrain coverage',len(COINS))
            start=datetime(2023,8,1);end=datetime(2023,12,15)
            files={c:'grid_pretrain195_60m' for c in COINS}
        a={c:v.o.prep(c,(files[c],start,end,False,period,60,files[c])) for c in COINS}
    elif period in ('expanded90','core90','recent21m'):''')
sub("    if period=='julaug62':\n        hs={}", """    if period in ('expanded180','pretrain121'):
        context=gx.context_files(files,COINS)
    elif period=='julaug62':
        hs={}""")
sub("    return data,times,context,ph.build(context,COINS,period=='expanded90')","    return data,times,context,gx.build(context,COINS,files if period in ('expanded180','pretrain121') else None,period)")
sub('not ph.allow(rule,hh,c,phases,liqs)','not gx.allow(rule,hh,c,phases,liqs,context)')
sub('prior=b.held.copy();pre_cost=b.cost;pre_global=held_units;oldprev=prev[c]\n            dd,ss=b.bar(t,h,l,vol,chosen[c],fee,strict,part);net+=dd;spent+=ss','prior=b.held.copy();pre_cost=b.cost;pre_global=held_units;oldprev=prev[c]\n            dd,ss=b.bar(t,h,l,vol,chosen[c],fee,strict,part,op,prior_prices[c],rule);net+=dd;spent+=ss')
sub('        net=0.;spent=0.\n        for c,z in current.items():','        net=0.;spent=0.;prior_prices=prev.copy()\n        for c,z in current.items():')
sub("e.update(exit=t.isoformat(),hours=(t-bt).total_seconds()/3600,closed=1,pnl=q*ask*(1-fee)-d)","px,reason=b.exit_log[i];e.update(exit=t.isoformat(),hours=(t-bt).total_seconds()/3600,closed=1,pnl=q*px*(1-fee)-d,exit_reason=reason)")
sub("notional=S*units,entry_price=bid","notional=S*units,exit_reason='',entry_price=bid")
sub("closed=0,pnl=q*marks[c]*.9995*(1-fee)-d)","closed=0,pnl=q*marks[c]*.9995*(1-fee)-d,exit_reason='terminal_mark')")
sub("return dict(market_hours=market_hours,","return dict(forced_exits=sum(e['exit_reason'] in ('time','loss') for e in events),forced_pnl=sum(e['pnl'] for e in events if e['exit_reason'] in ('time','loss')),market_hours=market_hours,")
s=s.replace("grid_phase_events_","grid_g96_events_").replace("grid_phase_{period}","grid_g96_{period}")
s=s[:s.index("if __name__=='__main__':")]+'''if __name__=='__main__':
    import sys
    tests();ctx.tests()
    mode=sys.argv[1] if len(sys.argv)>1 else 'core'
    rules=['late6','late12','late24','late48','stabilize','exit72','exit168','stop10']
    if mode=='core':
        tasks=[(p,6,'strict',rr) for p in ['full450','full180'] for rr in [rules[:4],rules[4:]]]
    elif mode=='long':
        tasks=[('expanded180',6,'strict',rr) for rr in [['late6','late12','liquid_guard'],['late_liquid','late_liquid_exit168']]]
    else:
        tasks=[('pretrain121',6,'strict',['breadth60','late6','late12','late24','exit168'])]
    print('TASKS',mode,sum(len(t[-1]) for t in tasks),flush=True)
    with ProcessPoolExecutor(max_workers=min(5,len(tasks))) as ex:r=[x for a in ex.map(worker,tasks) for x in a]
    g.write('grid_g96_'+mode+'_results.csv',r)
    print('COMPLETE',mode,len(r),'PNL',max(x['pnl_error'] for x in r),'EVENT',max(x['event_error'] for x in r),flush=True)
'''
# add age rules for extra liquidation strategy
s=s.replace("maxage={'exit72':72,'exit168':168}.get(rule)","maxage={'exit72':72,'exit168':168,'late_liquid_exit168':168}.get(rule)")
(R/'grid_g96.py').write_text(s,encoding='utf8')
print('G96_BUILD_PASS',flush=True)

