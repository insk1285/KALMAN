import math,json
from datetime import timedelta
import grid_g112 as q
import grid_cross_study as g
a=q.p.Paper.load(q.PRIMARY,q.model())
for c,b in a.books.items():
    if not b.held:continue
    h=g.read(q.R/f'{c}_g112_public_merge_60m.csv')
    for i,(bid,s,qty,cost,n,bt) in b.held.items():
        z=[x for x in h if bt+timedelta(hours=72)<=x[0]<=a.last]
        avail=[int(x[5]*x[3]*a.part/6000) for x in z]
        eligible=sum(int(x[5]*x[3]*a.part/6000)>=math.ceil(qty*x[1]*.9995/6000-1e-10) and qty*x[1]*.9995>=5000 for x in z)
        print('STALE',c,i,'bars',len(z),'max_units',max(avail,default=-1),'individually_eligible',eligible,'part',a.part)
print('HOLD_AUDIT_COMPLETE')

