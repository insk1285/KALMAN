"""21-day minute-bar research. Volume-limited, price-through fill sensitivity; not an order-book replay."""
import csv,json,statistics as st,math
from datetime import timedelta
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import grid_cross_study as g
import grid_cross_fine as fine
R=g.R;END=g.END;B=g.B;DAY=timedelta(days=1);START=END-21*DAY
PROFILES={'base':(.0005,.0002,.001),'fee_stress':(.001,.0005,.001),'strict_fill':(.001,.0015,.0001)}
GAPS=[.008,.01,.015,.02]
def simulate(rows,prev,gap,mode,profile):
    fee,strict,participation=PROFILES[profile]
    b=g.CrossBook(rows[0][1],rows[0][0],gap,'reset',mode,False,fee,strict)
    peak=B;mdd=0.;invsum=0.;maxinv=0.
    for j,(t,o,h,l,c,v) in enumerate(rows):
        if j:
            limit=int(v*l*participation/g.g.SIZE)
            b.bar(t,o,h,l,c,prev,limit,(True,))
        nav=b.cash+b.qty*c;inv=b.qty*c/nav
        peak=max(peak,nav);mdd=min(mdd,nav/peak-1);invsum+=inv;maxinv=max(maxinv,inv);prev=c
    unreal=b.qty*c-b.cost;err=abs(nav-B-b.real-unreal);assert err<1e-5
    liq=b.cash+b.qty*c*.9995*(1-fee)
    return dict(gap=gap,mode=mode,profile=profile,fee=fee,strict=strict,participation=participation,ret=100*(nav/B-1),liq_ret=100*(liq/B-1),nav=nav,liq_nav=liq,mdd=100*mdd,realized=b.real,unrealized=unreal,grid=b.grid,fees=b.fees,cycles=b.cycles,buys=b.buys,turnover=b.buys*g.g.SIZE/B,avg_inventory=100*invsum/len(rows),max_inventory=100*maxinv,paired=b.started,recovered=b.closed,clean_loss=b.clean_loss,clean_count=b.clean_count,pnl_error=err)
def worker(c):
    hour=g.read(R/f'{c}_60m_465d.csv');five=g.read(R/f'{c}_5m.csv');minute=g.read(R/f'{c}_cross_21d_1m.csv')
    data={1:minute,5:[z for z in five if START<=z[0]<END],60:[z for z in hour if START<=z[0]<END]}
    quality={u:fine.compare(data[1],data[u],u) for u in [5,60]}
    print('QUALITY',c,len(minute),'absent_minute_buckets',21*1440-len(minute),json.dumps(quality),flush=True)
    out=[]
    for period,start,end in [('full21',START,END)]+[(f'week{i+1}',START+7*i*DAY,START+7*(i+1)*DAY) for i in range(3)]:
        prev=[z for z in hour if z[0]<start][-1][4]
        for u,a in data.items():
            rows=[z for z in a if start<=z[0]<end]
            assert rows
            for gap in GAPS:
                for profile in ['base','fee_stress']:
                    out.append(dict(coin=c,period=period,unit=u,start=start.isoformat(),end=end.isoformat(),**simulate(rows,prev,gap,'pair_clean',profile)))
                if period=='full21' and u==1:
                    out.append(dict(coin=c,period=period,unit=u,start=start.isoformat(),end=end.isoformat(),**simulate(rows,prev,gap,'pair_clean','strict_fill')))
                    if gap in [.01,.015]:
                        for mode in ['plain','pair']:
                            out.append(dict(coin=c,period=period,unit=u,start=start.isoformat(),end=end.isoformat(),**simulate(rows,prev,gap,mode,'base')))
    print('DONE',c,len(out),flush=True);return out
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=5) as e:r=[x for a in e.map(worker,g.COINS) for x in a]
    g.write('grid_cross_21d_results.csv',r)
    print('COMPLETE',len(r),'PNL_ERR',max(x['pnl_error'] for x in r),flush=True)
    for u in [60,5,1]:
        for gap in GAPS:
            for profile in PROFILES:
                v=[x for x in r if x['period']=='full21' and x['unit']==u and x['gap']==gap and x['profile']==profile and x['mode']=='pair_clean']
                if not v:continue
                print('FULL21',u,gap,profile,'ret',round(st.mean(x['liq_ret'] for x in v),5),'pos',sum(x['liq_ret']>0 for x in v),'cycles',round(st.mean(x['cycles'] for x in v),2),'mdd',round(st.mean(x['mdd'] for x in v),5),'paired',sum(x['paired'] for x in v),'recovered',sum(x['recovered'] for x in v),flush=True)
    for gap in GAPS:
        for profile in ['base','fee_stress']:
            v=[x for x in r if x['period']!='full21' and x['unit']==1 and x['gap']==gap and x['profile']==profile and x['mode']=='pair_clean']
            print('WEEKLY',gap,profile,'N',len(v),'ret',round(st.mean(x['liq_ret'] for x in v),5),'pos',sum(x['liq_ret']>0 for x in v),flush=True)
    for gap in [.01,.015]:
        for mode in ['plain','pair','pair_clean']:
            v=[x for x in r if x['period']=='full21' and x['unit']==1 and x['gap']==gap and x['profile']=='base' and x['mode']==mode]
            print('RECOVERY',gap,mode,'ret',round(st.mean(x['liq_ret'] for x in v),5),'pos',sum(x['liq_ret']>0 for x in v),'cycles',round(st.mean(x['cycles'] for x in v),2),'paired',sum(x['paired'] for x in v),'recovered',sum(x['recovered'] for x in v),flush=True)

