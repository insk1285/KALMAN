"""Balanced reservation priority. Compare with existing distance-only order."""
import math
from concurrent.futures import ProcessPoolExecutor
import grid_order_v5 as v5
import grid_order_v4 as v
import grid_cross_study as g
R=v.R
class Book(v5.Book):
    def eligible_orders(self,t,prev,f):
        a=super().eligible_orders(t,prev,f)
        if not a or f is None:return a
        if self.rule[0]=='p97_balanced':
            q=v.coeff(self.pm,f,self.cost);out=[]
            for i,dist,ev in a:
                z=max(-30.,min(30.,v.raw(q,*self.idle[i][:2])));p=1/(1+math.exp(-z))
                # Probability bonus bounded by 1% log-price distance.
                out.append((i,dist-.01*max(0.,min(1.,(p-.97)/.03)),ev))
            return out
        if self.rule[0]=='p97_roundrobin':
            return [(i,j+min(.99,dist),ev) for j,(i,dist,ev) in enumerate(sorted(a,key=lambda z:z[1]))]
        return a
def worker(rule):
    v.Book=Book;b=v5.bundle();data={c:v.prepare(c) for c in v.ALL}
    r=v.portfolio(data,'full450',4,v.ALL,rule,b,.0005,.0002,.001)
    print('PORT',rule[0],round(r['liq_ret'],6),round(r['mdd'],6),r['cycles'],round(r['inventory'],6),round(r['ending_cost']),round(r['unfunded_pct'],3),flush=True)
    return r
if __name__=='__main__':
    rules=[('p97_balanced',.02,.97,-1e9),('p97_roundrobin',.02,.97,-1e9)]
    with ProcessPoolExecutor(max_workers=2) as e:r=list(e.map(worker,rules))
    g.write('grid_order_v5_balance_results.csv',r)
    print('COMPLETE',len(r),'PNL',max(x['pnl_error'] for x in r),flush=True)

