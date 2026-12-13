"""Current public market movement and paper holdings mark. No live orders."""
import json,math,statistics as st
from datetime import datetime,timezone,timedelta
import requests
import grid_g112 as q
R=q.R
now=datetime.now(timezone.utc)
p=q.p.Paper.load(q.PRIMARY,q.model())
markets=['KRW-'+c for c in p.coins]
r=requests.get('https://api.upbit.com/v1/ticker',params={'markets':','.join(markets)},timeout=15);r.raise_for_status()
a=r.json();assert len(a)==len(markets)
prices={x['market'][4:]:x['trade_price'] for x in a}
rows=[]
for x in a:
    c=x['market'][4:];b=p.books[c];px=prices[c]
    rows.append(dict(coin=c,price=px,day_pct=100*x['signed_change_rate'],since_paper_close_pct=100*(px/p.marks[c]-1),held_qty=b.qty,held_cost=b.cost,held_mark=b.qty*px,held_pnl=b.qty*px-b.cost,timestamp=datetime.fromtimestamp(x['timestamp']/1000,timezone.utc).isoformat(),age_sec=now.timestamp()-x['timestamp']/1000))
rows.sort(key=lambda x:x['day_pct'],reverse=True)
inv=sum(x['held_mark'] for x in rows);nav=p.reserve+p.cash+inv
report=dict(asof=now.isoformat(),positive_day=sum(x['day_pct']>0 for x in rows),positive_since_close=sum(x['since_paper_close_pct']>0 for x in rows),median_day=st.median(x['day_pct'] for x in rows),paper_nav=nav,paper_gain=nav-q.p.TOTAL,change_from_saved=nav-p.nav,held_unrealized=sum(x['held_pnl'] for x in rows),paper_cash=p.reserve+p.cash,last_paper=p.last.isoformat(),rows=rows)
q.p.atomic(R/'grid_g113_market_check.json',report)
print('MARKET_CHECK',json.dumps(report),flush=True)

