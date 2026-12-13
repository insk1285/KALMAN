import os,time,json,csv
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
src=(ROOT/'download.py').read_text(encoding='utf-8-sig')
exec(src[:src.index("def fetch(task):")])
start=datetime(2024,9,16);end=datetime(2025,4,1)
def fetch_old(coin):
    file=ROOT/f'{coin}_60m_2024Q4_2025Q1.csv'
    if file.exists():return
    cursor=end;a={};pages=0
    with requests.Session() as s:
        while cursor>start:
            data=request(s,'https://api.upbit.com/v1/candles/minutes/60',{'market':'KRW-'+coin,'count':200,'to':cursor.isoformat()+'Z'})
            if not data:break
            for x in data:
                dt=datetime.fromisoformat(x['candle_date_time_utc'])
                if start<=dt<end:a[dt]=[dt.isoformat(),x['opening_price'],x['high_price'],x['low_price'],x['trade_price'],x['candle_acc_trade_volume']]
            new=min(datetime.fromisoformat(x['candle_date_time_utc']) for x in data)
            if new>=cursor:raise RuntimeError('cursor')
            cursor=new;pages+=1
    assert min(a)<=start+timedelta(hours=24),min(a)
    tmp=file.with_suffix('.tmp')
    with tmp.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['time','open','high','low','close','volume']);w.writerows(a[k] for k in sorted(a))
    tmp.replace(file);print(coin,len(a),min(a),max(a),pages,flush=True)
with ThreadPoolExecutor(max_workers=5) as e:list(e.map(fetch_old,['BTC','ETH','XRP','SOL','DOGE']))
print('OLD_DATA_COMPLETE',flush=True)

