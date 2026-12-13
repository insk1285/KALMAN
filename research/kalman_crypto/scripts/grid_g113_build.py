"""G113-117: target-specific forecasts and matched take-profit/timeout replay."""
from pathlib import Path
import os
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
s=(R/'grid_g107.py').read_text(encoding='utf-8-sig')
def sub(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
sub("RULES=['exit72','cool6','cool24','reuse_bid','recenter','loss18','loss36','loss_scale','open48','open72','open96','gap15','adaptive_gap']", """RULES=['exit72','target25','target30','vol_target','model_target','target25_120','target30_120','exit72_216','exit72_288']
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
    return .02""")
sub("        fixed=72","        fixed=120 if rule.endswith('_120') else 72")
sub("            self.held[i]=(b,s,q,d,n,t)\n            if rule=='adaptive_timeout':", """            # The admission model always uses the original 2% target; this separately chooses
            # the held sell limit at decision time, before the fill candle is observed.
            chosen_gap=self.exit_choices.get(i,.02)
            if chosen_gap!=.02:s=base.rp(b*(1+chosen_gap),self.old,True)
            self.held[i]=(b,s,q,d,n,t)
            if rule=='adaptive_timeout':""")
sub("self.tranches={};self.deadlines={};","self.exit_choices={};self.tranches={};self.deadlines={};")
sub("cap=144;cash=TOTAL;","cap=216 if rule=='exit72_216' else 288 if rule=='exit72_288' else 144;cash=TOTAL;")
sub("    loss_cut={'loss18':18000.,'loss36':36000.}.get(rule)","    loss_cut=None;models=json.loads((R/'grid_g113_target_model.json').read_text())['models'];target_counts=Counter();notional_turnover=0.")
sub("b=books[c]\n            gap=", "b=books[c];b.exit_choices={}\n            gap=")
sub("candidates.append((max(0.,math.log(prev[c]/bid)),c,i,m));probs[c,i]=prob","""candidates.append((max(0.,math.log(prev[c]/bid)),c,i,m));probs[c,i]=prob
                b.exit_choices[i]=target_choice(rule,f,b,bid,ask,models)""")
sub("e['recycled']=int(last is not None);e['recycle_hours']=", """bid,ask,qty,d,nn,bt=b.held[i]
                e.update(entry_price=bid,target_price=ask,target_gap=b.exit_choices.get(i,.02),entry_distance=math.log(oldprev/bid),rv24=f[1][4],r24=f[1][1],r168=f[1][3])
                target_counts[str(e['target_gap'])]+=1;notional_turnover+=S*m
                e['recycled']=int(last is not None);e['recycle_hours']=""")
sub("return dict(recycled=recycled,","return dict(target_counts=json.dumps(target_counts),notional_turnover=notional_turnover,cap_units=cap,recycled=recycled,")
s=s.replace('grid_g107_events_','grid_g113_events_').replace('grid_g107_{period}','grid_g113_{period}')
s=s.replace("['liq_ret','profit','mdd','cycles','forced','recycled','recycled_pnl','recycle_wait','peak_gross_loss','peak_open_episode_units','risk_block','ending_cost']","['liq_ret','profit','mdd','cycles','forced','inventory','peak_cost','ending_cost','notional_turnover','cap_units']")
s=s[:s.index("def tests():")]+'''def tests():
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
'''
(R/'grid_g113.py').write_text(s,encoding='utf8')
print('G113_BUILD_PASS',flush=True)

