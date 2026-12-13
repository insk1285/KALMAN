"""G107-110: controlled cash recycling and concurrent risk tests.
Uses the previous frozen model and 72-hour exit. No live orders."""
from pathlib import Path
import os
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
s=(R/'grid_g101.py').read_text(encoding='utf-8-sig')
def sub(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
sub("RULES=['late6','exit24','exit48','exit72','exit120','exit168','partial72','partial48','target48','breakeven72','adaptive_timeout','episode48','episode72','episode96']", "RULES=['exit72','cool6','cool24','reuse_bid','recenter','loss18','loss36','loss_scale','open48','open72','open96','gap15','adaptive_gap']")
sub("p2=base.rp(b if reason=='target' else min(b,prior/(1+self.gap)),self.old)","p2=base.rp(b if reason=='target' or rule=='reuse_bid' else min(b,prior/(1+self.gap)),self.old)")
sub("fixed={'exit24':24,'exit48':48,'exit72':72,'exit120':120,'exit168':168}.get(rule)", "fixed=72")
sub("        self.advance_maturity(t)","        self.advance_maturity(t)")
sub("event_cap={'episode48':48,'episode72':72,'episode96':96}.get(rule)", """event_cap={'open48':48,'open72':72,'open96':96}.get(rule)
    forced_slots={};cool={};refresh=set();risk_block=0;peak_loss=0.;peak_open_episode=0;peak_aged=0;recycled=0;recycled_pnl=0.;recycle_wait=[];recycled_open=0
    loss_cut={'loss18':18000.,'loss36':36000.}.get(rule)""")
sub("        candidates=[];new=set();probs={}", """        # Prior marks only: no current-bar prices enter the reservation decision.
        loss=sum(max(0.,z[3]-z[2]*marks[c]*.9995*(1-fee)) for c,b in books.items() for z in b.held.values())
        peak_loss=max(peak_loss,loss)
        block=bool(loss_cut is not None and loss>=loss_cut) or (rule=='loss_scale' and loss>=36000.)
        risk_block+=int(block and ep is not None)
        ep_live=sum(e['units']-e['sold_units'] for e in opened.values() if ep is not None and e['episode']==ep.isoformat())
        candidates=[];new=set();probs={}""")
sub("if c not in books:books[c]=Book(op,t);new.add(c);prev[c]=op;marks[c]=price;continue", """if c not in books:
                books[c]=Book(op,t);new.add(c);prev[c]=op;marks[c]=price;continue""")
sub("b=books[c];b.reset(t,prev[c],.02)", """b=books[c]
            gap=.015 if rule=='gap15' or (rule=='adaptive_gap' and f is not None and f[1][4]<.04) else .02
            if c in refresh:
                ids=list(b.idle);b.idle={};b.gap=gap;b.ladder(ids,prev[c]);b.anchor=prev[c];b.reset_t=t;refresh.remove(c)
            b.reset(t,prev[c],gap)
            if block or (c in cool and t<cool[c]):continue""")
sub("prob=1/(1+math.exp(-max(-30.,min(30.,zz))));m=2 if prob>=.98 else 1","""prob=1/(1+math.exp(-max(-30.,min(30.,zz))));m=2 if prob>=.98 else 1
                if rule=='loss_scale' and loss>=18000.:m=1""")
sub("if event_cap is not None and ep is not None:rem=min(rem,max(0,event_cap-ep_units[ep]))","if event_cap is not None and ep is not None:rem=min(rem,max(0,event_cap-ep_live))")
sub("assert held+sum(cr.values())<=cap and funds<=cash+1e-5","""assert held+sum(cr.values())<=cap and funds<=cash+1e-5
        if event_cap is not None and ep is not None:assert ep_live+sum(cr.values())<=event_cap""")
sub("if reason!='target':e['forced_units']+=units;e['forced_pnl']+=pnl","""if reason!='target':
                    e['forced_units']+=units;e['forced_pnl']+=pnl
                    if i not in b.held:
                        forced_slots[c,i]=t
                        if rule in ('cool6','cool24'):cool[c]=t+timedelta(hours=6 if rule=='cool6' else 24)
                        if rule=='recenter':refresh.add(c)""")
sub("events.append(e);opened[c,i]=e;filled+=m","""last=forced_slots.pop((c,i),None)
                e['recycled']=int(last is not None);e['recycle_hours']=(t-last).total_seconds()/3600 if last is not None else -1.
                if last is not None:assert t>last
                events.append(e);opened[c,i]=e;filled+=m""")
sub("if event_cap is not None:assert ep_units[ep]<=event_cap","""if event_cap is not None:
                live=sum(e['units']-e['sold_units'] for e in opened.values() if e['episode']==ep.isoformat())
                assert live<=event_cap
            live=sum(e['units']-e['sold_units'] for e in opened.values() if e['episode']==ep.isoformat())
            peak_open_episode=max(peak_open_episode,live)""")
sub("peak=max(peak,nav);mdd=min(mdd,nav/peak-1);invsum+=inv/nav;peakcost=max(peakcost,cost)","""peak=max(peak,nav);mdd=min(mdd,nav/peak-1);invsum+=inv/nav;peakcost=max(peakcost,cost)
        peak_aged=max(peak_aged,sum(z[4] for b in books.values() for z in b.held.values() if t-z[5]>=72*timedelta(hours=1)))""")
sub("if events:base.g.write(f'grid_g101_events_{period}_{profile}_{rule}.csv',events)","""if events:base.g.write(f'grid_g107_events_{period}_{profile}_{rule}.csv',events)
    recycled_events=[e for e in events if e['recycled']]
    recycled=len(recycled_events);recycled_pnl=sum(e['pnl'] for e in recycled_events)
    recycled_open=sum(not e['closed'] for e in recycled_events)
    recycle_wait=st.median(e['recycle_hours'] for e in recycled_events) if recycled else -1.""")
sub("return dict(period=period,profile=profile,rule=rule,coins=len(coins),","return dict(recycled=recycled,recycled_pnl=recycled_pnl,recycled_open=recycled_open,recycle_wait=recycle_wait,peak_gross_loss=peak_loss,risk_block=risk_block,peak_open_episode_units=peak_open_episode,peak_aged_units=peak_aged,period=period,profile=profile,rule=rule,coins=len(coins),")
sub("['liq_ret','profit','mdd','cycles','forced','forced_pnl','partial','adjusted','adaptive_entries','max_episode_units','ending_cost']","['liq_ret','profit','mdd','cycles','forced','recycled','recycled_pnl','recycle_wait','peak_gross_loss','peak_open_episode_units','risk_block','ending_cost']")
s=s.replace("grid_g101_{period}","grid_g107_{period}")
s=s[:s.index("def tests():")]+'''def tests():
    from datetime import datetime
    t=datetime(2026,1,1);b=Book(100000.,t);i=max(b.idle);p,s=b.idle[i]
    b.bar(t,s,p*.98,1e6,{i:2},.001,.0015,.0001,100000.,100000.,'exit72')
    assert b.units==2
    d,_=b.bar(t+3*DAY,s*.95,p*.95,1e6,{},.001,.0015,.0001,p*.95,p*.95,'exit72')
    assert b.units==0 and b.forced==1 and abs(b.real-(d-12012.))<1e-5
    assert b.sale_log[0][-1]=='time'
    print('EXIT72_REGRESSION_PASS',flush=True)
if __name__=='__main__':
    tests();mode=sys.argv[1] if len(sys.argv)>1 else 'core'
    if mode=='core':
        tasks=[(p,'strict',r) for p in ['full450','full180'] for r in [RULES[:5],RULES[5:11],RULES[11:]]]
    else:
        tasks=[(p,'strict',['exit72','cool24','loss_scale','open72','gap15','adaptive_gap']) for p in ['expanded180','pretrain121','julaug62']]
    print('TASKS',mode,sum(len(z[-1]) for z in tasks),flush=True)
    with ProcessPoolExecutor(max_workers=min(6,len(tasks))) as e:r=[z for a in e.map(worker,tasks) for z in a]
    base.g.write(f'grid_g107_{mode}_results.csv',r)
    print('COMPLETE',mode,len(r),'PNL',max(z['pnl_error'] for z in r),'EVENT',max(z['event_error'] for z in r),flush=True)
    refs=[]
    for name in ['core','additional']:refs+=list(csv.DictReader((R/f'grid_g101_{name}_results.csv').open()))
    for z in r:
        if z['rule']=='exit72':
            a=next(q for q in refs if q['period']==z['period'] and q['rule']==z['rule'])
            assert abs(float(a['liq_ret'])-z['liq_ret'])<1e-9,(z,a)
    print('BASELINE_MATCH_PASS',flush=True)
'''
(R/'grid_g107.py').write_text(s,encoding='utf8')
print('BUILD_PASS',flush=True)

