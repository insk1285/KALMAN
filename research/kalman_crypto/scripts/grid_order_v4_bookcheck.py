"""Public order-book snapshot diagnostics only; no private API or orders."""
import csv,json,os
from pathlib import Path
from datetime import datetime,timezone
import requests
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
coins=['BTC','ETH','XRP','SOL','DOGE','ADA','AVAX','LINK','XLM','TRX','BCH','ETC','HBAR','SUI','DOT','ATOM','NEAR']
resp=requests.get('https://api.upbit.com/v1/orderbook',params={'markets':','.join('KRW-'+c for c in coins)},timeout=20)
resp.raise_for_status();data=resp.json();assert isinstance(data,list)
(R/'grid_order_v4_orderbook_snapshot.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
out=[]
for z in data:
    a=z['orderbook_units'];ask=a[0]['ask_price'];bid=a[0]['bid_price'];assert ask>=bid>0
    cash=6000.;qty=0.
    for level in a:
        q=min(cash/level['ask_price'],level['ask_size'])
        qty+=q;cash-=q*level['ask_price']
        if cash<1e-8:break
    qrem=qty;proceeds=0.
    for level in a:
        q=min(qrem,level['bid_size']);proceeds+=q*level['bid_price'];qrem-=q
        if qrem<1e-12:break
    stamp=datetime.fromtimestamp(z['timestamp']/1000,timezone.utc).isoformat()
    out.append(dict(market=z['market'],timestamp_utc=stamp,best_ask=ask,best_bid=bid,spread_bps=10000*(ask-bid)/((ask+bid)/2),ask_depth_best=ask*a[0]['ask_size'],bid_depth_best=bid*a[0]['bid_size'],buy_vwap=(6000-cash)/qty if qty else 0,buy_fully_visible=cash<1e-6,sell_fully_visible=qrem<1e-8,estimated_immediate_roundtrip_pnl=proceeds*.9995-6000*1.0005 if cash<1e-6 and qrem<1e-8 else None))
with (R/'grid_order_v4_orderbook_diagnostic.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=out[0].keys());w.writeheader();w.writerows(out)
print('SNAPSHOTS',len(out),flush=True)
for x in out:print(x['market'],x['timestamp_utc'],round(x['spread_bps'],3),round(x['ask_depth_best']),round(x['bid_depth_best']),x['buy_fully_visible'],x['sell_fully_visible'],round(x['estimated_immediate_roundtrip_pnl'],3) if x['estimated_immediate_roundtrip_pnl'] is not None else None,flush=True)

