import os, time, json, csv, threading, requests
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
ROOT.mkdir(exist_ok=True)
END=datetime.fromisoformat('2026-12-13T08:00:00')
lock=threading.Lock(); last=0.0
def request(s, url, params):
    global last
    for tries in range(8):
        with lock:
            time.sleep(max(0,last+0.19-time.monotonic()));last=time.monotonic()
        try:
            r=s.get(url,params=params,timeout=12)
            if r.status_code==200:return r.json()
            if r.status_code not in (429,500,502,503,504):r.raise_for_status()
        except requests.RequestException as e:
            if tries==7:raise
        time.sleep(min(8,1.5**tries))
    raise RuntimeError('API retry exhausted')
def fetch(task):
    coin, unit, days=task
    file=ROOT/f'{coin}_{unit}m.csv'
    start=END-timedelta(days=days+3)
    if file.exists():return str(file)
    cursor=END; result={}; pages=0
    with requests.Session() as s:
        while cursor>start:
            data=request(s,f'https://api.upbit.com/v1/candles/minutes/{unit}',{'market':'KRW-'+coin,'count':200,'to':cursor.isoformat()+'Z'})
            if not data:break
            for d in data:
                dt=datetime.fromisoformat(d['candle_date_time_utc'])
                if start<=dt<END:
                    result[dt]=(dt.isoformat(),d['opening_price'],d['high_price'],d['low_price'],d['trade_price'],d['candle_acc_trade_volume'])
            new=min(datetime.fromisoformat(d['candle_date_time_utc']) for d in data)
            if new>=cursor:raise RuntimeError('cursor not moving')
            cursor=new;pages+=1
        if not result:raise RuntimeError('no candles')
        temp=file.with_suffix('.tmp')
        with temp.open('w',newline='') as f:
            w=csv.writer(f);w.writerow(['time','open','high','low','close','volume']);w.writerows(result[k] for k in sorted(result))
        temp.replace(file)
    print(json.dumps({'coin':coin,'unit':unit,'days':days,'rows':len(result),'first':min(result).isoformat(),'last':max(result).isoformat(),'pages':pages}),flush=True)
    return str(file)
coins=['BTC','ETH','XRP','SOL','DOGE']
tasks=[(coin,5,30) for coin in coins]+[(coin,60,180) for coin in coins]
with ThreadPoolExecutor(max_workers=6) as ex:
    for _ in ex.map(fetch,tasks):pass
print('DOWNLOAD_COMPLETE',str(ROOT),flush=True)

