"""Bounded public WebSocket collection and isolated passive queue diagnostics.
No private API, authentication, order submission or live account. Restart invalidates queue state."""
import sys,json,time,os,math,uuid,statistics as st
from pathlib import Path
from collections import Counter
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
sys.path.insert(0,str(R/'ws_deps'))
import websocket
from grid_g105_g106 import Queue,MARKETS,atomic,ms
def run():
    counters=Counter();seen=set();sessions=[];allfills=[];allqueues=[];lat=[]
    dest=R/'grid_g111_ws_capture.jsonl'
    with dest.open('w',encoding='utf8') as f:
        for attempt in range(1,3):
            ws=None;queues={};codes=Counter();valid=0;errors=[];begin=ms()
            try:
                ws=websocket.create_connection('wss://api.upbit.com/websocket/v1',timeout=5)
                ws.send(json.dumps([{'ticket':str(uuid.uuid4())},{'type':'orderbook','codes':MARKETS},{'type':'trade','codes':MARKETS,'is_only_realtime':True},{'format':'DEFAULT'}]))
                ws.settimeout(1.0);deadline=time.monotonic()+12
                while time.monotonic()<deadline and valid<4000:
                    try:raw=ws.recv()
                    except websocket.WebSocketTimeoutException:continue
                    if not raw:raise RuntimeError('empty or closed stream')
                    z=json.loads(raw);rx=ms();typ=z.get('type');m=z.get('code')
                    if 'error' in z:raise RuntimeError(str(z['error']))
                    if typ not in ('trade','orderbook') or m not in MARKETS:continue
                    if typ=='orderbook':
                        u=z['orderbook_units'];assert u and all(x['ask_price']>=x['bid_price']>0 and min(x['ask_size'],x['bid_size'])>=0 for x in u)
                        codes[m]+=1;counters['orderbook']+=1
                        # Isolated diagnostic: start once per market per connection. Never carry queue after reconnect.
                        if m not in queues and -1000<=rx-int(z['timestamp'])<=5000:
                            b=u[0]
                            queues[m]=(int(z['timestamp']),[Queue(m,'buy',b['bid_price'],b['bid_size']),Queue(m,'sell',b['ask_price'],b['ask_size'])])
                        lat.append(rx-int(z['timestamp']))
                    else:
                        assert z['trade_price']>0 and z['trade_volume']>0 and z['ask_bid'] in ('ASK','BID')
                        key=(m,str(z['sequential_id']))
                        if key in seen:counters['duplicate_trade']+=1;continue
                        seen.add(key);counters['trade']+=1
                        # IDs only deduplicate, not order. A trade before snapshot time is ineligible.
                        if m in queues:
                            stamp,qs=queues[m]
                            if int(z['trade_timestamp'])>stamp:
                                for q in qs:q.apply(dict(z,timestamp=z['trade_timestamp']))
                    f.write(json.dumps(dict(session=attempt,received_ms=rx,data=z),ensure_ascii=False)+'\n');valid+=1
            except Exception as e:errors.append(type(e).__name__+': '+str(e))
            finally:
                if ws is not None:
                    try:ws.close(timeout=1)
                    except Exception:pass
                f.flush()
                for m,(stamp,qs) in queues.items():
                    for q in qs:
                        allqueues.append(dict(q.report(),session=attempt,ended_on_disconnect=True))
                        allfills.extend(dict(a,session=attempt) for a in q.fills)
                sessions.append(dict(session=attempt,connected=valid>0,events=valid,markets_with_books=len(codes),queue_markets=len(queues),errors=errors,duration_s=(ms()-begin)/1000))
                print('SESSION',json.dumps(sessions[-1]),flush=True)
                time.sleep(.3)
    summary=dict(paper_only=True,sessions=sessions,counts=dict(counters),unique_trade_ids=len(seen),book_latency_median_ms=st.median(lat) if lat else None,book_latency_max_ms=max(lat) if lat else None,independent_mock_orders=len(allqueues),mock_orders_filled=sum(q['filled_qty']>1e-12 for q in allqueues),mock_fill_events=len(allfills),actual_orders=0,limitations='Reconnect gaps not backfilled; no queue state carried across reconnect. Observed trades only, no cancellation credit or proof of complete coverage.')
    atomic(R/'grid_g111_ws_summary.json',summary);atomic(R/'grid_g111_queue_diagnostic.json',dict(rows=allqueues,fills=allfills))
    print('WS_SUMMARY',json.dumps(summary),flush=True)
    assert all(z['connected'] for z in sessions),'connection incomplete'
if __name__=='__main__':run()

