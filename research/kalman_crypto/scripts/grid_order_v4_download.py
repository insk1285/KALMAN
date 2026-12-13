import csv,os
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
src=(ROOT/'download.py').read_text(encoding='utf-8-sig')
exec(src[:src.index("def fetch(task):")])
coins=['TRX','BCH','ETC','HBAR','SUI','DOT','ATOM','NEAR']
start=END-timedelta(days=465)
def fetch(c):
    file=ROOT/f'{c}_order_external_60m.csv'
    if file.exists():
        print('CACHED',c,flush=True);return
    a={};cursor=END;pages=0
    try:
        with requests.Session() as s:
            while cursor>start:
                data=request(s,'https://api.upbit.com/v1/candles/minutes/60',{'market':'KRW-'+c,'count':200,'to':cursor.isoformat()+'Z'})
                if not data:break
                for x in data:
                    t=datetime.fromisoformat(x['candle_date_time_utc'])
                    if start<=t<END:a[t]=[t.isoformat(),x['opening_price'],x['high_price'],x['low_price'],x['trade_price'],x['candle_acc_trade_volume']]
                new=min(datetime.fromisoformat(x['candle_date_time_utc']) for x in data)
                assert new<cursor
                cursor=new;pages+=1
        assert a and min(a)<=start+timedelta(hours=24)
        tmp=file.with_suffix('.tmp')
        with tmp.open('w',newline='') as f:
            w=csv.writer(f);w.writerow(['time','open','high','low','close','volume']);w.writerows(a[t] for t in sorted(a))
        tmp.replace(file);print('DATA',c,len(a),min(a),max(a),pages,flush=True)
    except Exception as e:print('FAILED',c,type(e).__name__,str(e),flush=True)
with ThreadPoolExecutor(max_workers=5) as e:list(e.map(fetch,coins))
print('DOWNLOAD_END',flush=True)

