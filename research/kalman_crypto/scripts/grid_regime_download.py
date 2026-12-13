import os,csv
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
src=(ROOT/'download.py').read_text(encoding='utf-8-sig')
exec(src[:src.index("def fetch(task):")])
blocks={'unseen_2024':(datetime(2023,12,15),datetime(2024,9,1)), 'unseen_2025Q2':(datetime(2025,3,15),datetime(2025,7,1))}
def fetch_old(task):
    coin,name=task;start,end=blocks[name];file=ROOT/f'{coin}_{name}_60m.csv'
    if file.exists():
        print('CACHED',coin,name,flush=True);return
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
    assert a and min(a)<=start+timedelta(hours=24),(coin,name,min(a) if a else None)
    tmp=file.with_suffix('.tmp')
    with tmp.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['time','open','high','low','close','volume']);w.writerows(a[k] for k in sorted(a))
    tmp.replace(file)
    print('DATA',coin,name,len(a),min(a),max(a),pages,flush=True)
with ThreadPoolExecutor(max_workers=5) as e:list(e.map(fetch_old,[(c,n) for n in blocks for c in ['BTC','ETH','XRP','SOL','DOGE']]))
print('UNSEEN_COMPLETE',flush=True)

