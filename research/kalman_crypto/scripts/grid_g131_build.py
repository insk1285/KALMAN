"""G131-135 matched holding horizon and wider target controls; no live orders."""
from pathlib import Path
import os,json
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
s=(R/'grid_g125.py').read_text(encoding='utf-8-sig')
def sub(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
sub("RULES=['target60','target70','target80','target100','target120','target80_h120','target100_h120','target120_h120','mix68','mix610']", """RULES=['target120','target150','target200','hold12','hold24','hold48','hold72','hold120','exit_decay','exit_reversal']
def horizon(rule):
    return int(rule[4:]) if rule.startswith('hold') else 72
def underlying(rule):
    return 'target120' if rule.startswith('omit') else rule""")
sub("def target_choice(rule,f,b,bid,ask,models):\n    if rule.startswith('target'):", """def target_choice(rule,f,b,bid,ask,models):
    rule=underlying(rule)
    if rule in ('exit_decay','exit_reversal'):return .12
    if rule.startswith('hold'):return .12  # placeholder; target orders disabled
    if rule.startswith('target'):""")
sub("self.exit_choices={};self.trail_peak={};","self.exit_choices={};self.prior_f=None;self.trail_peak={};")
sub("        limit=int(vol*l*part/S);pending=[];cash_delta=0.;spent=0.;self.sale_log=[]","        rule=underlying(rule)\n        limit=int(vol*l*part/S);pending=[];cash_delta=0.;spent=0.;self.sale_log=[]")
sub("            if (t-bt).total_seconds()/3600<(120 if rule.endswith('_h120') else 72):continue", """            age=(t-bt).total_seconds()/3600
            # Pre-bar decisions only; 3-hour log return from completed hourly feature.
            decay=(rule=='exit_decay' and age>=12 and prior>=b*1.04 and self.prior_f is not None and self.prior_f[1][0]<=-.015)
            reversal=(rule=='exit_reversal' and age>=6 and self.trail_peak.get(i,b)>=b*1.06 and prior<=self.trail_peak.get(i,b)*.96)
            if age<horizon(rule) and not (decay or reversal):continue""")
sub("            if i in sold_this_bar:continue","            if i in sold_this_bar or rule.startswith('hold'):continue")
sub("if is_trail or (is_split and i in self.split_done):\n                self.trail_peak", "if is_trail or rule=='exit_reversal' or (is_split and i in self.split_done):\n                self.trail_peak")
sub("b=books[c];b.exit_choices={}", "b=books[c];b.exit_choices={};b.prior_f=f")
sub("    loss_cut=None;models=", """    omit=set()
    if rule.startswith('omit'):
        d=defaultdict(float)
        with (R/'grid_g125_events_full450_strict_target120.csv').open() as fp:
            for row in csv.DictReader(fp):d[row['episode']]+=float(row['pnl'])
        ranking=sorted(d,key=d.get,reverse=True)
        omit=set(ranking[:1 if rule=='omit_top1' else 3])
    loss_cut=None;models=""")
# no current price consulted in omit (IDs from previous retrospective results).
sub("            if f is None or not gx.allow('late6',hh,c,phase,liq,context):continue", """            if f is None or not gx.allow('late6',hh,c,phase,liq,context):continue
            if ep is not None and ep.isoformat() in omit:continue""")
# record actual time exit reasons; distinguish target-less and early exits from strategy labels.
sub("return dict(trail_sales=", "return dict(omitted_episodes=len(omit),trail_sales=")
s=s.replace('grid_g125_events_','grid_g131_events_').replace('grid_g125_{period}','grid_g131_{period}')
s=s.replace("with (R/'grid_g131_events_full450_strict_target120.csv').open() as fp:","with (R/'grid_g125_events_full450_strict_target120.csv').open() as fp:")
# Add target-less and no-same-bar exit regression to old tests.
sub("    print('TRAIL_CAUSAL_SPLIT_TEST_PASS',flush=True)", """    b=Book(100000.,t);i=max(b.idle);p,s=b.idle[i];b.exit_choices[i]=.12
    b.bar(t,p*1.2,p*.98,1e6,{i:2},.001,.0015,.0001,p,p,'hold24')
    b.bar(t+timedelta(hours=1),p*1.3,p*.98,1e6,{},.001,.0015,.0001,p,p,'hold24')
    assert b.units==2 and b.cycles==0
    d,_=b.bar(t+timedelta(hours=24),p*1.3,p*.98,1e6,{},.001,.0015,.0001,p*1.1,p,'hold24')
    assert b.units==0 and b.forced==1 and abs(b.real-(d-12012.))<1e-5
    print('HOLD_ONLY_AND_CAUSAL_EXIT_TEST_PASS',flush=True)""")
s=s[:s.index("if __name__=='__main__':")]+'''if __name__=='__main__':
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
'''
(R/'grid_g131.py').write_text(s,encoding='utf8')
(R/'grid_g131_protocol.json').write_text(json.dumps(dict(rules=['12/15/20% fixed with 72h exit','12/24/48/72/120h time-only','previous-completed-bar reversal','retrospective top1/top3 omission'],notes='Time exits at first eligible bar open under same completed-candle volume cap; no same-bar reuse; no prospective holdout. No target orders for hold policies.'),indent=2))
print('BUILD_PASS',flush=True)

