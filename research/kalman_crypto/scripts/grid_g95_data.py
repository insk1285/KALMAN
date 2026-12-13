"""Public hourly candle extension. Preserve previous files; validate coverage."""
import csv,os,json
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
src=(ROOT/'download.py').read_text(encoding='utf-8-sig')
exec(src[:src.index("def fetch(task):")])
core=['BTC','ETH','XRP','SOL','DOGE','ADA','AVAX','LINK','XLM','TRX','BCH','ETC','HBAR','SUI','DOT','ATOM','NEAR']
extras=sorted(x.name.split('_')[0] for x in ROOT.glob('*_crash_expand_60m.csv'))
early_start=datetime(2023,7,17);early_end=datetime(2023,12,15)
def get(task):
    c,kind=task
    start,end=(END-timedelta(days=195),END) if kind=='long' else (early_start,early_end)
    f=ROOT/f'{c}_grid_{kind}195_60m.csv'
    if f.exists():print('CACHE',c,kind,flush=True);return
    a={};cursor=end
    if kind=='long':
        with (ROOT/f'{c}_crash_expand_60m.csv').open() as fp:
            for x in csv.DictReader(fp):
                t=datetime.fromisoformat(x['time']);a[t]=[x[k] for k in ('time','open','high','low','close','volume')]
        cursor=min(a)
    pages=0
    try:
        with requests.Session() as s:
            while cursor>start:
                data=request(s,'https://api.upbit.com/v1/candles/minutes/60',{'market':'KRW-'+c,'count':200,'to':cursor.isoformat()+'Z'})
                if not data:break
                for x in data:
                    t=datetime.fromisoformat(x['candle_date_time_utc'])
                    if start<=t<end:a[t]=[t.isoformat(),x['opening_price'],x['high_price'],x['low_price'],x['trade_price'],x['candle_acc_trade_volume']]
                new=min(datetime.fromisoformat(x['candle_date_time_utc']) for x in data)
                assert new<cursor;cursor=new;pages+=1
        expected=int((end-start).total_seconds()/3600)
        if not a or min(a)>start+timedelta(hours=24) or len(a)<expected*.97:
            print('COVERAGE_EXCLUDE',c,kind,len(a),expected,flush=True);return
        tmp=f.with_suffix('.tmp')
        with tmp.open('w',newline='') as fp:
            w=csv.writer(fp);w.writerow(['time','open','high','low','close','volume']);w.writerows(a[t] for t in sorted(a))
        tmp.replace(f);print('DATA',kind,c,len(a),'missing',expected-len(a),'new_pages',pages,flush=True)
    except Exception as e:print('FAIL',c,kind,type(e).__name__,str(e),flush=True)
with ThreadPoolExecutor(max_workers=6) as e:list(e.map(get,[(c,'long') for c in extras]+[(c,'pretrain') for c in core]))
print('DOWNLOAD_END',flush=True)

