import csv,os,json
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
src=(ROOT/'download.py').read_text(encoding='utf-8-sig')
exec(src[:src.index("def fetch(task):")])
coins=['KAIA','IOTX','CTC','ENS','UNI','PEPE','SHIB','AAVE','CFX','ALGO','ARB','STX','FIL','JUP','SEI','APT','SAND','POL','GRT','OP','CHZ','INJ','IMX','ASTR','WLD','ONDO','PYTH','XTZ','AXS']
start=END-timedelta(days=105)
(ROOT/'grid_crash_expanded_protocol.json').write_text(json.dumps(dict(assets=coins,window_days=90,warmup_days=15,selection='Established non-stable assets from previously captured current KRW market list. Not a survivorship-free historical universe. No selection on backtest outcomes.'),indent=2))
def get(c):
    f=ROOT/f'{c}_crash_expand_60m.csv'
    if f.exists():print('CACHED',c,flush=True);return
    a={};cursor=END
    try:
        with requests.Session() as s:
            while cursor>start:
                data=request(s,'https://api.upbit.com/v1/candles/minutes/60',{'market':'KRW-'+c,'count':200,'to':cursor.isoformat()+'Z'})
                if not data:break
                for x in data:
                    t=datetime.fromisoformat(x['candle_date_time_utc'])
                    if start<=t<END:a[t]=[t.isoformat(),x['opening_price'],x['high_price'],x['low_price'],x['trade_price'],x['candle_acc_trade_volume']]
                new=min(datetime.fromisoformat(x['candle_date_time_utc']) for x in data)
                assert new<cursor;cursor=new
        if len(a)<105*24*.97 or min(a)>start+timedelta(hours=24):
            print('EXCLUDED_COVERAGE',c,len(a),flush=True);return
        tmp=f.with_suffix('.tmp')
        with tmp.open('w',newline='') as fp:
            w=csv.writer(fp);w.writerow(['time','open','high','low','close','volume']);w.writerows(a[t] for t in sorted(a))
        tmp.replace(f);print('DATA',c,len(a),min(a),max(a),flush=True)
    except Exception as e:print('FAILED',c,type(e).__name__,str(e),flush=True)
with ThreadPoolExecutor(max_workers=5) as e:list(e.map(get,coins))
print('DOWNLOAD_COMPLETE',flush=True)


