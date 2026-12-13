"""Reconcile previous public orderbook shadow fills in an isolated branch.
Never modify the candle-ledger checkpoint or send orders. This branch is not a live account."""
import json,math,hashlib
from datetime import datetime,timezone,timedelta
import grid_g112 as q
R=q.R;src=q.PRIMARY;raw=src.read_bytes();source_hash=hashlib.sha256(raw).hexdigest()
a=q.p.Paper.load(src,q.model());s=json.loads((R/'grid_g118_shadow_summary.json').read_text())
assert s['paper_only'] and s['actual_orders']==0 and s['authoritative_unchanged']
positions={}
for c,b in a.books.items():
    for i,(bid,target,qty,cost,n,bt) in b.held.items():
        positions[c,i]=dict(coin=c,slot=i,qty=qty,cost=cost,entry=bt.isoformat(),target=target)
initial_cost=sum(z['cost'] for z in positions.values());cash=a.reserve+a.cash
journal=[];seen=set();cutoff=(a.last+timedelta(hours=1)).replace(tzinfo=timezone.utc).timestamp()*1000
for f in s['fill_detail']:
    k=(f['coin'],f['slot']);assert k in positions
    z=positions[k];n=f['qty'];px=f['price']
    assert f['timestamp']>=cutoff and n>0 and n<=z['qty']+1e-10
    uid=hashlib.sha256(json.dumps(f,sort_keys=True).encode()).hexdigest();assert uid not in seen;seen.add(uid)
    c=z['cost']*min(1.,n/z['qty']);net=n*px*(1-a.fee)
    assert abs(f['net']-net)<1e-7 and abs(f['pnl']-(net-c))<1e-7
    z['cost']-=c;z['qty']-=n;cash+=net
    journal.append(dict(id=uid,coin=k[0],slot=k[1],quantity=n,price=px,net=net,cost=c,pnl=net-c,timestamp=f['timestamp'],reason='public_depth_shadow'))
rest=[z for z in positions.values() if z['qty']>1e-10]
real=sum(j['pnl'] for j in journal);left=sum(z['cost'] for z in rest)
assert abs(initial_cost-left-sum(j['cost'] for j in journal))<1e-6
assert abs(cash-(a.reserve+a.cash)-sum(j['net'] for j in journal))<1e-6
assert abs(real-s['shadow_pnl'])<1e-6
assert hashlib.sha256(src.read_bytes()).hexdigest()==source_hash
out=dict(paper_only=True,actual_orders=0,source_checkpoint_sha256=source_hash,source_last=a.last.isoformat(),quote_timestamp_min=datetime.fromtimestamp(min(f['timestamp'] for f in journal)/1000,timezone.utc).isoformat(),starting_cash=a.reserve+a.cash,starting_cost=initial_cost,net_proceeds=sum(j['net'] for j in journal),realized_shadow_pnl=real,ending_cash=cash,remaining_cost=left,remaining_positions=rest,ledger=journal,source_unchanged=True,independent_branch=True)
dest=R/'grid_g122_shadow_reconciled.json'
if dest.exists():
    prior=json.loads(dest.read_text());assert prior==out,'existing branch differs'
else:q.p.atomic(dest,out)
print('RECONCILED',json.dumps({k:v for k,v in out.items() if k!='ledger'}),flush=True)

