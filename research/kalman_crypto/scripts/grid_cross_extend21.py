import os,csv
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
src=(ROOT/'download.py').read_text(encoding='utf-8-sig')
exec(src[:src.index("def fetch(task):")])
def extend(c):
    start=END-timedelta(days=21);f=ROOT/f'{c}_cross_21d_1m.csv'
    if f.exists():
        print('CACHED',f.name,flush=True);return
    with (ROOT/f'{c}_cross_fine_1m.csv').open() as fp:
        a={datetime.fromisoformat(x['time']):[x[k] for k in ('time','open','high','low','close','volume')] for x in csv.DictReader(fp)}
    cursor=min(a);pages=0
    with requests.Session() as s:
        while cursor>start:
            data=request(s,'https://api.upbit.com/v1/candles/minutes/1',{'market':'KRW-'+c,'count':200,'to':cursor.isoformat()+'Z'})
            if not data:break
            for x in data:
                dt=datetime.fromisoformat(x['candle_date_time_utc'])
                if start<=dt<END:a[dt]=[dt.isoformat(),x['opening_price'],x['high_price'],x['low_price'],x['trade_price'],x['candle_acc_trade_volume']]
            new=min(datetime.fromisoformat(x['candle_date_time_utc']) for x in data)
            assert new<cursor
            cursor=new;pages+=1
    assert min(a)<=start+timedelta(hours=1)
    tmp=f.with_suffix('.tmp')
    with tmp.open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow(['time','open','high','low','close','volume']);w.writerows(a[k] for k in sorted(a))
    tmp.replace(f);print('DATA',c,len(a),min(a),max(a),pages,flush=True)
with ThreadPoolExecutor(max_workers=5) as e:list(e.map(extend,['BTC','ETH','XRP','SOL','DOGE']))
print('COMPLETE_21D',flush=True)

