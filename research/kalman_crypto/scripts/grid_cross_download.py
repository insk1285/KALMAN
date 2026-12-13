import os,csv
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
src=(ROOT/'download.py').read_text(encoding='utf-8-sig')
exec(src[:src.index("def fetch(task):")])
def fetch_window(task):
    coin,name,unit,start,end=task
    f=ROOT/f'{coin}_{name}_{unit}m.csv'
    if f.exists():print('CACHED',f.name,flush=True);return
    cursor=end;a={};pages=0
    with requests.Session() as s:
        while cursor>start:
            data=request(s,f'https://api.upbit.com/v1/candles/minutes/{unit}',{'market':'KRW-'+coin,'count':200,'to':cursor.isoformat()+'Z'})
            if not data:break
            for x in data:
                dt=datetime.fromisoformat(x['candle_date_time_utc'])
                if start<=dt<end:a[dt]=[dt.isoformat(),x['opening_price'],x['high_price'],x['low_price'],x['trade_price'],x['candle_acc_trade_volume']]
            new=min(datetime.fromisoformat(x['candle_date_time_utc']) for x in data)
            if new>=cursor:raise RuntimeError('cursor stalled')
            cursor=new;pages+=1
    assert a and min(a)<=start+timedelta(hours=24)
    tmp=f.with_suffix('.tmp')
    with tmp.open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow(['time','open','high','low','close','volume']);w.writerows(a[k] for k in sorted(a))
    tmp.replace(f);print('DATA',coin,name,unit,len(a),min(a),max(a),'pages',pages,flush=True)
coins=['BTC','ETH','XRP','SOL','DOGE']
tasks=[(c,'cross_holdout',60,datetime(2025,6,16),datetime(2025,9,1)) for c in coins]+[(c,'cross_fine',1,END-timedelta(days=7),END) for c in coins]
with ThreadPoolExecutor(max_workers=5) as e:list(e.map(fetch_window,tasks))
print('DOWNLOAD_COMPLETE',flush=True)

