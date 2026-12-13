import os,time,json,csv
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
# Reuse the previously verified public API pacing/retry logic without starting its original tasks.
src=(ROOT/'download.py').read_text(encoding='utf-8-sig')
exec(src[:src.index("def fetch(task):")])
start=END-timedelta(days=465)
def extend(coin):
    file=ROOT/f'{coin}_60m_465d.csv'
    if file.exists():return
    with (ROOT/f'{coin}_60m.csv').open() as f:
        rr=list(csv.DictReader(f))
    a={datetime.fromisoformat(x['time']):[x[k] for k in ['time','open','high','low','close','volume']] for x in rr}
    cursor=min(a)
    pages=0
    with requests.Session() as s:
        while cursor>start:
            data=request(s,'https://api.upbit.com/v1/candles/minutes/60',{'market':'KRW-'+coin,'count':200,'to':cursor.isoformat()+'Z'})
            if not data:break
            for x in data:
                dt=datetime.fromisoformat(x['candle_date_time_utc'])
                if start<=dt<END:a[dt]=[dt.isoformat(),x['opening_price'],x['high_price'],x['low_price'],x['trade_price'],x['candle_acc_trade_volume']]
            new=min(datetime.fromisoformat(x['candle_date_time_utc']) for x in data)
            if new>=cursor:raise RuntimeError('cursor')
            cursor=new;pages+=1
    assert min(a)<=start+timedelta(hours=24),min(a)
    tmp=file.with_suffix('.tmp')
    with tmp.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['time','open','high','low','close','volume']);w.writerows(a[k] for k in sorted(a))
    tmp.replace(file)
    print(coin,len(a),min(a),max(a),'new pages',pages,flush=True)
with ThreadPoolExecutor(max_workers=5) as e:list(e.map(extend,['BTC','ETH','XRP','SOL','DOGE']))
print('EXTENSION_COMPLETE',flush=True)

