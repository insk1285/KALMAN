"""Bounded read-only public feed and conservative paper queue diagnostic.
No private API, account credentials, exchange order endpoints, or actual trades.
REST overlap is a coverage check, not proof of complete exchange event history."""
import csv,json,math,time,os
from pathlib import Path
from datetime import datetime,timezone,timedelta
import requests
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
COINS=['BTC','ETH','XRP','SOL','DOGE','ADA','AVAX','LINK','XLM','TRX','BCH','ETC','HBAR','SUI','DOT','ATOM','NEAR']
MARKETS=['KRW-'+c for c in COINS]
def atomic(path,obj):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf8');tmp.replace(path)
def ms():return int(time.time()*1000)
class Public:
    def __init__(self):
        self.s=requests.Session();self.last=0.
    def get(self,path,params):
        assert path in ('orderbook','trades/ticks','candles/minutes/60')
        for j in range(4):
            time.sleep(max(0,self.last+.22-time.monotonic()));self.last=time.monotonic()
            r=self.s.get('https://api.upbit.com/v1/'+path,params=params,timeout=12)
            if r.status_code in (429,500,502,503,504):time.sleep(1+j);continue
            r.raise_for_status();z=r.json();assert isinstance(z,list);return z
        raise RuntimeError('public endpoint unavailable')
    def books(self):
        a=self.get('orderbook',{'markets':','.join(MARKETS)})
        out={x['market']:x for x in a}
        assert set(out)==set(MARKETS)
        for x in a:
            u=x['orderbook_units'];assert u
            assert all(z['ask_price']>=z['bid_price']>0 and min(z['ask_size'],z['bid_size'])>=0 for z in u)
            assert all(u[i]['ask_price']<=u[i+1]['ask_price'] and u[i]['bid_price']>=u[i+1]['bid_price'] for i in range(len(u)-1))
        return out
    def ticks(self,m):
        a=self.get('trades/ticks',{'market':m,'count':500})
        assert all(x['market']==m and x['trade_price']>0 and x['trade_volume']>0 and x['ask_bid'] in ('ASK','BID') for x in a)
        assert len({x['sequential_id'] for x in a})==len(a)
        return a
    def hours(self,m,now):
        a=self.get('candles/minutes/60',{'market':m,'count':200})
        z=[]
        for x in a:
            t=datetime.fromisoformat(x['candle_date_time_utc']).replace(tzinfo=timezone.utc)
            if t+timedelta(hours=1)>now:continue
            o,h,l,c,v=[float(x[k]) for k in ['opening_price','high_price','low_price','trade_price','candle_acc_trade_volume']]
            assert 0<l<=min(o,c)<=max(o,c)<=h and v>0
            z.append([t.isoformat(),o,h,l,c,v])
        z.sort();assert all(z[i][0]<z[i+1][0] for i in range(len(z)-1))
        return z
class Queue:
    def __init__(self,market,side,price,ahead,notional=6000.):
        assert side in ('buy','sell') and price>0 and ahead>=0
        self.market=market;self.side=side;self.price=price;self.ahead=ahead;self.qty=notional/price;self.remaining=self.qty
        self.fills=[];self.valid=True
    def apply(self,x):
        if not self.valid or self.remaining<=1e-12:return
        # Only opposite-side trades exactly at resting limit price count.
        # Cancellations and prints at other prices give no credit.
        if x['ask_bid']!=('ASK' if self.side=='buy' else 'BID') or abs(x['trade_price']-self.price)>1e-9*max(1,self.price):return
        v=x['trade_volume'];debit=min(self.ahead,v);self.ahead-=debit;v-=debit
        q=min(self.remaining,v)
        if q>1e-12:
            self.remaining-=q;self.fills.append(dict(timestamp=x['timestamp'],sequential_id=str(x['sequential_id']),market=self.market,side=self.side,price=self.price,quantity=q,notional=q*self.price,fee=q*self.price*.001))
        assert self.ahead>=-1e-10 and -1e-10<=self.remaining<=self.qty+1e-10
    def report(self):
        return dict(market=self.market,side=self.side,price=self.price,remaining_ahead=self.ahead,initial_qty=self.qty,filled_qty=self.qty-self.remaining,filled_notional=(self.qty-self.remaining)*self.price,remaining_qty=self.remaining,fill_events=len(self.fills),valid=self.valid)
def tests():
    q=Queue('TEST','buy',100.,10.,6000.)
    def t(v,side='ASK',p=100.,i=1):return dict(ask_bid=side,trade_price=p,trade_volume=v,timestamp=i,sequential_id=i)
    q.apply(t(100,'BID'));q.apply(t(100,p=99.));assert q.ahead==10 and q.remaining==60
    q.apply(t(15));assert q.ahead==0 and q.remaining==55 and len(q.fills)==1
    q.apply(t(100,i=2));assert q.remaining==0 and abs(sum(x['quantity'] for x in q.fills)-60)<1e-10
    z=Queue('TEST','sell',100.,1.);z.valid=False;z.apply(t(100,'BID'));assert z.remaining==60
    print('QUEUE_SYNTHETIC_PASS',flush=True)
def run():
    tests();api=Public();start=ms();now=datetime.now(timezone.utc)
    # Fetch completed-hour data first, never feed incomplete candles to decisions.
    closed={m:api.hours(m,now) for m in MARKETS}
    atomic(R/'grid_g105_closed_hours.json',dict(as_of=now.isoformat(),candles=closed))
    print('CLOSED_HOURS',len(closed),sum(map(len,closed.values())),flush=True)
    samples=[];baseline={};last_head={};seen={m:set() for m in MARKETS};queues={};new_count=0;gap_count=0
    books=api.books();samples.append(dict(kind='book',received_ms=ms(),data=books))
    for m in MARKETS:
        a=api.ticks(m);assert a
        samples.append(dict(kind='trade_initial',market=m,received_ms=ms(),data=a))
        baseline[m]=max(x['timestamp'] for x in a)
        last_head[m]=a[0]['sequential_id'];seen[m].update(x['sequential_id'] for x in a)
        b=books[m]['orderbook_units'][0]
        queues[m]=[Queue(m,'buy',b['bid_price'],b['bid_size']),Queue(m,'sell',b['ask_price'],b['ask_size'])]
    # Mock independent passive limit orders are not an actual strategy or funded portfolio.
    # Do not give fills based on data from before the initial book/initial trade sampling.
    valid_rounds=0
    for k in range(3):
        time.sleep(1.0);b=api.books();samples.append(dict(kind='book',received_ms=ms(),data=b))
        for m in MARKETS:
            a=api.ticks(m);samples.append(dict(kind='trade_poll',round=k+1,market=m,received_ms=ms(),data=a))
            if not a or not any(x['sequential_id']==last_head[m] for x in a):
                gap_count+=1
                for q in queues[m]:q.valid=False
            fresh=[x for x in a if x['sequential_id'] not in seen[m] and x['timestamp']>max(baseline[m],books[m]['timestamp'])]
            # Equal timestamp prints at the same price are interchangeable for this isolated queue.
            for x in sorted(fresh,key=lambda z:z['timestamp']):
                for q in queues[m]:q.apply(x)
            new_count+=len(fresh);seen[m].update(x['sequential_id'] for x in a)
            if a:last_head[m]=a[0]['sequential_id']
        valid_rounds+=1;print('POLL',k+1,'new_trades',new_count,'overlap_gaps',gap_count,flush=True)
    rows=[q.report() for a in queues.values() for q in a];fills=[x for a in queues.values() for q in a for x in q.fills]
    atomic(R/'grid_g105_public_capture.json',dict(start_ms=start,end_ms=ms(),samples=samples))
    atomic(R/'grid_g106_queue_diagnostic.json',dict(paper_only=True,queue_model='Initial visible queue; same-price opposite-side prints; no cancellation credit; REST overlap required.',rows=rows,fills=fills))
    report=dict(markets=len(MARKETS),completed_hours=sum(map(len,closed.values())),rounds=valid_rounds,book_snapshots=sum(len(x['data']) for x in samples if x['kind']=='book'),new_trades=new_count,overlap_gaps=gap_count,valid_mock_orders=sum(x['valid'] for x in rows),mock_orders=len(rows),mock_orders_any_fill=sum(x['filled_qty']>1e-10 for x in rows),fill_events=len(fills),mock_filled_notional=sum(x['notional'] for x in fills),duration_sec=(ms()-start)/1000,actual_orders=0)
    atomic(R/'grid_g105_g106_summary.json',report)
    print('PUBLIC_QUEUE_DIAGNOSTIC',json.dumps(report),flush=True)
if __name__=='__main__':run()

