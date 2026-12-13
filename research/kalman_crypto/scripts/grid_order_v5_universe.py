"""Public KRW market universe diagnostic. No private APIs or orders."""
import requests,csv,json,math,statistics as st,os,time
from pathlib import Path
from datetime import datetime,timezone
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
def get(path,params):
    for attempt in range(4):
        r=requests.get('https://api.upbit.com/v1/'+path,params=params,timeout=20)
        if r.status_code==429:time.sleep(2);continue
        r.raise_for_status();return r.json()
    raise RuntimeError('rate limited')
markets=[z for z in get('market/all',{'is_details':'true'}) if z['market'].startswith('KRW-')]
names=[z['market'] for z in markets];info={z['market']:z for z in markets}
books={};ticker={}
for i in range(0,len(names),30):
    part=','.join(names[i:i+30])
    for z in get('orderbook',{'markets':part}):books[z['market']]=z
    for z in get('ticker',{'markets':part}):ticker[z['market']]=z
    time.sleep(.25)
rows=[]
for name in names:
    if name not in books or name not in ticker:continue
    b=books[name];q=ticker[name];a=b['orderbook_units'];ask=a[0]['ask_price'];bid=a[0]['bid_price']
    spread=10000*(ask-bid)/((ask+bid)/2)
    askdepth=ask*a[0]['ask_size'];biddepth=bid*a[0]['bid_size']
    turnover=q.get('acc_trade_price_24h',0)
    event=info[name].get('market_event') or {}
    warning=bool(event.get('warning',False) or info[name].get('market_warning')=='CAUTION' or any((event.get('caution') or {}).values()))
    ok=not warning and turnover>=1e9 and spread<=30 and min(askdepth,biddepth)>=60000
    rows.append(dict(market=name,warning=warning,volume_24h_krw=turnover,spread_bps=spread,ask_best_krw=askdepth,bid_best_krw=biddepth,pass_snapshot=ok,ts_utc=datetime.fromtimestamp(b['timestamp']/1000,timezone.utc).isoformat()))
rows.sort(key=lambda x:(not x['pass_snapshot'],-x['volume_24h_krw']))
with (R/'grid_order_v5_market_universe.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
(R/'grid_order_v5_market_snapshot.json').write_text(json.dumps(dict(markets=markets,books=books,ticker=ticker),ensure_ascii=False),encoding='utf8')
print('UNIVERSE',len(names),'COVERED',len(rows),'PASS',sum(x['pass_snapshot'] for x in rows),'WARN',sum(x['warning'] for x in rows),flush=True)
print('FILTERS','volume>=1e9',sum(x['volume_24h_krw']>=1e9 for x in rows),'spread<=30bps',sum(x['spread_bps']<=30 for x in rows),'depth>=60000 both',sum(min(x['ask_best_krw'],x['bid_best_krw'])>=60000 for x in rows),'median spread',round(st.median(x['spread_bps'] for x in rows),3),flush=True)
for x in rows[:20]:print('TOP',x['market'],int(x['volume_24h_krw']),round(x['spread_bps'],2),x['pass_snapshot'],flush=True)

