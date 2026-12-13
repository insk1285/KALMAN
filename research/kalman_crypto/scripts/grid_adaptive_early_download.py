"""Adaptive size sensitivity and causal order-lifetime audit."""
import os,csv,json
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
src=(ROOT/'download.py').read_text(encoding='utf-8-sig')
exec(src[:src.index("def fetch(task):")])
coins=['ADA','AVAX','LINK','XLM','TRX','BCH','ETC','HBAR','SUI','DOT','ATOM','NEAR']
start=datetime(2025,6,16);end=datetime(2025,9,1)
def get(c):
    path=ROOT/f'{c}_adaptive_early_60m.csv'
    if path.exists():print('CACHED',c,flush=True);return
    cursor=end;a={}
    try:
        with requests.Session() as s:
            while cursor>start:
                r=request(s,'https://api.upbit.com/v1/candles/minutes/60',{'market':'KRW-'+c,'count':200,'to':cursor.isoformat()+'Z'})
                if not r:break
                for x in r:
                    t=datetime.fromisoformat(x['candle_date_time_utc'])
                    if start<=t<end:a[t]=[t.isoformat(),x['opening_price'],x['high_price'],x['low_price'],x['trade_price'],x['candle_acc_trade_volume']]
                new=min(datetime.fromisoformat(x['candle_date_time_utc']) for x in r)
                assert new<cursor;cursor=new
        assert a and min(a)<=start+timedelta(hours=24)
        tmp=path.with_suffix('.tmp')
        with tmp.open('w',newline='') as f:
            w=csv.writer(f);w.writerow(['time','open','high','low','close','volume']);w.writerows(a[t] for t in sorted(a))
        tmp.replace(path);print('DATA',c,len(a),min(a),max(a),flush=True)
    except Exception as e:print('FAILED',c,type(e).__name__,str(e),flush=True)
with ThreadPoolExecutor(max_workers=5) as e:list(e.map(get,coins))
print('END_EARLY_DOWNLOAD',flush=True)

