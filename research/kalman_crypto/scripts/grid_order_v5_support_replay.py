"""Sensitivity to extrapolation. No selection on tested outcomes."""
import json,statistics as st,math
from concurrent.futures import ProcessPoolExecutor
import grid_order_v5 as v5
import grid_order_v4 as v
import grid_order_v2 as o
import grid_cross_study as g
R=v.R
RULES=[('p97_support_all',.02,.97,-1e9),('p97_support_market',.02,.97,-1e9)]
class Book(v5.Book):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.bounds=self.bundle['support']
    def eligible_orders(self,t,prev,f):
        a=super().eligible_orders(t,prev,f)
        if not a or f is None:return a
        # All rule: all 12 features. Market rule: 9 market features and bid-distance only.
        # Both retain the original 97% probability threshold.
        ks=o.FEATS if self.rule[0].endswith('all') else o.FEATS[:10]
        def allowed(z):
            x=o.vector(f,*self.idle[z[0]][:2],self.cost)
            return all(self.bounds[k][0]<=u<=self.bounds[k][1] for k,u in zip(ks,x))
        return [z for z in a if allowed(z)]
def worker(c):
    v.Book=Book;b=v5.bundle();b['support']=json.loads((R/'grid_order_v5_support_bounds.json').read_text());a=v.prepare(c);r=[]
    for rule in RULES:
        for profile,fee,strict,part in v5.PROFILES:
            z=v.single(c,a,rule,b,fee,strict,part);r.append(dict(period='full450',profile=profile,**z))
    print('SUPPORT_DONE',c,len(r),flush=True)
    return r
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=4) as e:r=[x for a in e.map(worker,v.ALL) for x in a]
    g.write('grid_order_v5_support_results.csv',r)
    print('COMPLETE',len(r),'PNL',max(x['pnl_error'] for x in r),flush=True)
    for rule in RULES:
        for group,coins in [('prior9',v.KNOWN),('new8',v.NEW),('all17',v.ALL)]:
            for profile,_,__,___ in v5.PROFILES:
                a=[x for x in r if x['rule']==rule[0] and x['coin'] in coins and x['profile']==profile]
                print('RESULT',rule[0],group,profile,len(a),*[round(st.mean(x[k] for x in a),6) for k in ['liq_ret','mdd','cycles','inventory','ending_cost']],sum(x['liq_ret']>0 for x in a),flush=True)

