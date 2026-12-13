"""G130 separate frozen forward-paper candidates. Completed public candles only.
No actual order submission, no imported historical profit and no modification of old accounts."""
from pathlib import Path
import os
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
s=(R/'grid_paper.py').read_text(encoding='utf-8-sig')
def sub(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
a=s.index('class Paper:')
s=s[:a]+'''class TargetBook(g.Book):
    def bar(self,t,h,l,vol,chosen,fee,strict,part,op,prior,rule):
        before=set(self.held)
        result=super().bar(t,h,l,vol,chosen,fee,strict,part,op,prior,'exit72')
        gap={'target60':.06,'target80':.08}[rule]
        for i in set(self.held)-before:
            b,s,q,d,n,bt=self.held[i]
            self.held[i]=(b,g.rp(b*(1+gap),self.old,True),q,d,n,bt)
        return result
'''+s[a:]
sub('not gx.allow(self.rule,hh,c,phase,liq,context)','not gx.allow("late6",hh,c,phase,liq,context)')
sub('self.books[c]=g.Book(op,t)','self.books[c]=TargetBook(op,t)')
sub('b=g.Book.__new__(g.Book)','b=TargetBook.__new__(TargetBook)')
s=s[:s.index('def main():')]+'''def main():
    import grid_order_v4 as v
    import grid_crash_phase as ph
    import grid_cross_study as cross
    from datetime import timezone
    start=datetime(2026,12,13,8)
    files={c:'g112_public_merge_60m' for c in v.ALL}
    # Previously validated public capture. Do not silently forward-fill a gap.
    histories={c:cross.read(R/f'{c}_{files[c]}.csv') for c in v.ALL}
    end=min(a[-1][0] for a in histories.values())+timedelta(hours=1)
    times=[];t=start
    while t<end:times.append(t);t+=timedelta(hours=1)
    assert times
    data={}
    for c in v.ALL:
        a=v.o.prep(c,(files[c],start,end,False,'g130',60,files[c]))
        data[c]={z[0]:z for z in a};assert all(t in data[c] for t in times)
    ctx=gx.context_files(files,v.ALL);phase=ph.phase(ctx)
    m=json.loads((R/'grid_order_v4_frozen.json').read_text())['p'];model=dict(weights=m['weights'][2],bias=m['bias'][2])
    results=[]
    for rule in ['target60','target80']:
        path=R/f'grid_g130_{rule}_checkpoint.json'
        if path.exists():
            a=Paper.load(path,model);assert a.rule==rule
        else:a=Paper(v.ALL,model,rule=rule)
        for t in times:
            if a.last is not None and t<=a.last:continue
            assert t in phase
            a.step(t,{c:data[c][t] for c in a.coins},ctx,phase,{})
        a.save(path);b=Paper.load(path,model)
        assert b.summary()==a.summary() and b.ledger==a.ledger
        assert abs(sum(e['cash_delta'] for e in a.ledger)+TOTAL-a.summary()['cash'])<1e-4
        z=a.summary();results.append(dict(rule=rule,**z))
    report=dict(paper_only=True,actual_orders=0,start=start.isoformat(),end_exclusive=end.isoformat(),results=results,independent_cash=True,prior_paper_profit_imported=False,note='Previously captured hours after research cutoff, not a prospective blind test. New ledger and frozen rules; no automatic background process.')
    atomic(R/'grid_g130_comparison.json',report)
    print('FRESH_PAPER',json.dumps(report),flush=True)
if __name__=='__main__':main()
'''
(R/'grid_g130_paper.py').write_text(s,encoding='utf8')
print('PAPER_BUILD_PASS',flush=True)

