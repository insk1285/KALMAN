"""Regression of isolated frozen paper branches on previously studied data.
Does not advance or overwrite the fresh paper states."""
import csv,json
import grid_g130_paper as p
import grid_g125 as s
R=p.R
def main():
    data,times,context,(phase,liq)=p.g.prepare('full180')
    m=json.loads((R/'grid_order_v4_frozen.json').read_text())['p'];model=dict(weights=m['weights'][2],bias=m['bias'][2])
    refs=list(csv.DictReader((R/'grid_g125_core_results.csv').open()))
    results=[]
    for rule in ['target60','target80']:
        a=p.Paper(p.g.COINS,model,rule=rule);tested=False
        for j,t in enumerate(times):
            a.step(t,{c:data[c][t] for c in a.coins if t in data[c]},context,phase,liq)
            if not tested and a.ledger and a.summary()['held_units']>0:
                path=R/f'grid_g130_{rule}_regression_checkpoint.json';a.save(path);z=a.summary();a=p.Paper.load(path,model);assert a.summary()==z
                assert all(s0>=b*(1+(.06 if rule=='target60' else .08))-1e-8 for book in a.books.values() for b,s0,q,d,n,bt in book.held.values())
                tested=True
        z=a.summary();ref=next(x for x in refs if x['rule']==rule and x['period']=='full180')
        assert tested and abs(z['liq_ret']-float(ref['liq_ret']))<1e-9 and z['cycles']==int(ref['cycles']),(z,ref)
        results.append(dict(rule=rule,active_restart=tested,replay_match=True,**z))
        print('PAPER_REGRESSION',rule,z['liq_ret'],z['cycles'],z['ledger_n'],flush=True)
    p.atomic(R/'grid_g130_regression.json',results)
    print('ALL_MATCH',len(results),flush=True)
if __name__=='__main__':main()

