"""Live public API pagination check on copies of previously observed data."""
import json
from datetime import timedelta
import grid_g144_recovery as q
def main():
    api=q.f.Public();results=[]
    for c in ('BTC','ETH'):
        a=q.f.cross.read(q.R/f'{c}_g138_hourly.csv');end=a[-1][0]+q.H;start=end-451*q.H
        prior=[z for z in a if z[0]<start]
        ref={z[0]:z for z in a if start<=z[0]<end}
        assert len(ref)==451
        d,z=q.recover(api,'KRW-'+c,prior,start,end)
        assert z['added']==451 and all(q.same(d[t],ref[t]) for t in ref)
        results.append(dict(coin=c,restored_hours=451,matched_hours=451,**z))
        print('PUBLIC_PAGINATION_PASS',c,z,flush=True)
    q.f.paper.atomic(q.R/'grid_g144_public_recovery_test.json',dict(test='withheld historical tail in memory; existing dataset unchanged',actual_orders=0,results=results))
if __name__=='__main__':main()
