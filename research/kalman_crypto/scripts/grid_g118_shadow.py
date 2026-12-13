"""G118: connect verified paper holdings to an isolated public WS shadow sell ledger.
No orders transmitted, no authoritative account mutations, no double counting candles and ticks."""
import sys,json,time,math,uuid
from collections import defaultdict,Counter
from datetime import datetime,timezone
import grid_g112 as q
from grid_g105_g106 import ms
R=q.R;sys.path.insert(0,str(R/'ws_deps'))
import websocket
def main():
    a=q.p.Paper.load(q.PRIMARY,q.model());before=a.summary();fee=a.fee
    markets=[];orders={};fills=[];now=datetime.now(timezone.utc)
    for c,b in a.books.items():
        if not b.held:continue
        markets.append('KRW-'+c)
        orders[c]=[]
        for i,(bid,target,qty,cost,units,bt) in sorted(b.held.items(),key=lambda x:(x[1][1],x[0])):
            age=(now.replace(tzinfo=None)-bt).total_seconds()/3600
            orders[c].append(dict(coin=c,slot=i,bid=bid,target=target,qty=qty,remaining=qty,cost=cost,age_hours=age,forced=age>=72,status='awaiting_book',proceeds=0.,filled_cost=0.))
    assert markets
    seen=set();snapshot={};levels={};groups={};events=Counter()
    def fill(o,price,qty,reason,stamp):
        qty=min(qty,o['remaining'])
        if qty<=1e-12:return
        o['remaining']-=qty;credit=qty*price*(1-fee);cost=o['cost']*qty/o['qty']
        o['proceeds']+=credit;o['filled_cost']+=cost
        fills.append(dict(coin=o['coin'],slot=o['slot'],price=price,qty=qty,net=credit,pnl=credit-cost,reason=reason,timestamp=stamp))
        o['status']='filled' if o['remaining']<1e-12 else 'partial'
    ws=websocket.create_connection('wss://api.upbit.com/websocket/v1',timeout=5)
    try:
        ws.send(json.dumps([{'ticket':str(uuid.uuid4())},{'type':'orderbook','codes':markets},{'type':'trade','codes':markets,'is_only_realtime':True},{'format':'DEFAULT'}]))
        ws.settimeout(1.0);deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            try:raw=ws.recv()
            except websocket.WebSocketTimeoutException:continue
            if not raw:break
            z=json.loads(raw);rx=ms();typ=z.get('type');c=z.get('code','')[4:]
            if c not in orders or typ not in ('trade','orderbook'):continue
            events[typ]+=1
            if typ=='orderbook' and c not in snapshot:
                stamp=int(z['timestamp'])
                if not -1000<=rx-stamp<=5000:continue
                u=z['orderbook_units'];assert u and all(x['ask_price']>=x['bid_price']>0 and min(x['ask_size'],x['bid_size'])>=0 for x in u)
                snapshot[c]=dict(ts=stamp,received=rx,bid=u[0]['bid_price'],ask=u[0]['ask_price'])
                bid_levels=[[x['bid_price'],x['bid_size']] for x in u]
                # Time exits first; then existing marketable sell limits. Shared visible depth.
                for o in sorted(orders[c],key=lambda x:(not x['forced'],x['target'],x['slot'])):
                    minimum=0. if o['forced'] else o['target']
                    ref=u[0]['bid_price'] if o['forced'] else o['target']
                    if o['qty']*ref<5000:o['status']='below_minimum';continue
                    if o['forced'] or o['target']<=u[0]['bid_price']:
                        available=sum(px*amount for px,amount in bid_levels if px>=minimum)
                        if available<5000:o['status']='insufficient_visible_depth';continue
                        for level in bid_levels:
                            if level[0]<minimum or o['remaining']<=1e-12:break
                            amt=min(level[1],o['remaining'])
                            fill(o,level[0],amt,'time_shadow' if o['forced'] else 'marketable_limit_shadow',stamp);level[1]-=amt
                        if o['remaining']>1e-12 and o['status']!='partial':o['status']='insufficient_visible_depth'
                    else:
                        target=o['target']
                        if target>u[-1]['ask_price']:o['status']='outside_visible_ask_depth';continue
                        key=(c,target)
                        if key not in groups:groups[key]=[sum(x['ask_size'] for x in u if x['ask_price']==target),[]]
                        groups[key][1].append(o);o['status']='passive_shadow'
            elif typ=='trade' and c in snapshot:
                key=(c,str(z['sequential_id']))
                if key in seen:continue
                seen.add(key)
                if z['ask_bid']!='BID' or int(z['trade_timestamp'])<=snapshot[c]['ts']:continue
                group=groups.get((c,z['trade_price']))
                if group is None:continue
                vol=z['trade_volume'];used=min(group[0],vol);group[0]-=used;vol-=used
                for o in group[1]:
                    amount=min(vol,o['remaining'])
                    fill(o,z['trade_price'],amount,'passive_shadow',z['trade_timestamp']);vol-=amount
                    if vol<=1e-12:break
    finally:ws.close(timeout=1)
    flat=[o for oo in orders.values() for o in oo]
    for o in flat:assert -1e-9<=o['remaining']<=o['qty']+1e-9
    after=q.p.Paper.load(q.PRIMARY,q.model()).summary();assert before==after
    summary=dict(paper_only=True,market_count=len(markets),snapshot_count=len(snapshot),orders=len(flat),events=dict(events),fills=len(fills),fully_filled=sum(o['remaining']<1e-12 for o in flat),partial=sum(1e-12<o['remaining']<o['qty']-1e-12 for o in flat),shadow_pnl=sum(f['pnl'] for f in fills),shadow_net=sum(f['net'] for f in fills),by_reason=dict(Counter(f['reason'] for f in fills)),statuses=dict(Counter(o['status'] for o in flat)),authoritative_unchanged=True,actual_orders=0,snapshots=snapshot,orders_detail=flat,fill_detail=fills)
    q.p.atomic(R/'grid_g118_shadow_summary.json',summary);print('SHADOW',json.dumps(summary),flush=True)
if __name__=='__main__':main()

