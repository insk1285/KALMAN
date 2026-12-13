"""Regime-conditioned grid research; no live orders or credentials."""
import csv, math, statistics as st, json, sys
from pathlib import Path
from collections import defaultdict
from bisect import bisect_right
from datetime import datetime,timedelta
from concurrent.futures import ProcessPoolExecutor
import grid_recovery as g
import grid_pair_v2 as pair
import grid_profit_cleanup as cl
R=g.ROOT; COINS=['BTC','ETH','XRP','SOL','DOGE']
# Rule tuple: name, anchor policy, buy slots per batch, maximum batches, gate.
RULES=[]
for mode in ['fixed','up']:
    for gate in ['none','ema','er','adx','bb','kalman','rebound']:
        RULES.append((f'{mode}160_b6_{gate}',mode,160,6,gate))
for levels in [24,48]:
    for gate in ['none','er','adx','bb','kalman','rebound']:
        RULES.append((f'both{levels}_b6_{gate}','both',levels,6,gate))
for gate in ['none','ema','er','adx','bb','kalman','rebound']:
    RULES.append((f'fixed160_b1_{gate}','fixed',160,1,gate))
for gate in ['none','er','adx','bb','kalman','rebound']:
    RULES.append((f'both24_b1_{gate}','both',24,1,gate))
SEEN=['2024Q4','2025Q1','hist_A','hist_B','dev150','recent30_5m']
ALL_SEEN=SEEN+['full180','full450']
UNSEEN=['2024Q1','2024Q2','2024JulAug','2025Q2']
MAP={r[0]:r for r in RULES}
def features(hour):
    out=[];logs=[];changes=[];P=1.;x=ema1=ema7=math.log(hour[0][4]);prev=hour[0][4];ph=hour[0][2];pl=hour[0][3]
    tr=plus=minus=adx=0.;ks=[]
    for j,(t,o,h,l,c,v) in enumerate(hour):
        y=math.log(c);d=y-(logs[-1] if logs else y)
        logs.append(y);changes.append(d);ema1+=(y-ema1)*2/25;ema7+=(y-ema7)*2/169
        P+=.00001/24;k=P/(P+.0001);x+=k*(y-x);P*=1-k;ks.append(x)
        true_range=max(h-l,abs(h-prev),abs(l-prev));up=h-ph;dn=pl-l
        tr+=(true_range-tr)/24;plus+=((up if up>max(0.,dn) else 0.)-plus)/24;minus+=((dn if dn>max(0.,up) else 0.)-minus)/24
        dx=100*abs(plus-minus)/max(plus+minus,1e-20);adx+=(dx-adx)/24
        prev=c;ph=h;pl=l
        if j<168:out.append(None);continue
        w=logs[j-71:j+1];dr=changes[j-71:j+1];er=abs(y-logs[j-72])/max(sum(abs(z) for z in dr),1e-12)
        ret7=math.expm1(y-logs[j-168]);ret24=math.expm1(y-logs[j-24]);vol=math.sqrt(sum(z*z for z in changes[j-23:j+1]))
        mu=sum(w)/len(w);sd=math.sqrt(sum((u-mu)**2 for u in w)/len(w));z=(y-mu)/max(sd,1e-12);bounce=math.expm1(y-min(w));slope=ks[j]-ks[j-24]
        out.append((ema1>=ema7,er,ret7,ret24,vol,adx,z,bounce,slope))
    return out
def allow(gate,f):
    if gate=='none':return True
    if f is None:return False
    ema,er,r7,r24,vol,adx,z,bounce,slope=f
    liquid=.007<=vol<=.08
    if gate=='ema':return ema
    if gate=='er':return liquid and er<=.22 and r7>=-.06
    if gate=='adx':return liquid and adx<=22 and r7>=-.06
    if gate=='bb':return liquid and abs(z)<=1.5 and abs(r7)<=.12
    if gate=='kalman':return liquid and er<=.35 and slope>=0 and r7>=-.08
    if gate=='rebound':return liquid and r24>=0 and bounce>=.015 and r7>=-.08
    raise ValueError(gate)
def align_rows(rows,hour,pre=None):
    times,ff=pre if pre is not None else ([x[0]+timedelta(hours=1) for x in hour],features(hour))
    # Features use only fully closed 1h bars; missing bars are not synthesized.
    out=[]
    for t,o,h,l,c,v,prev,_ in rows:
        j=bisect_right(times,t)-1
        f=ff[j] if j>=0 and t-times[j]<=timedelta(hours=3) else None
        out.append((t,o,h,l,c,v,prev,f))
    return out
def readfile(path):
    with path.open() as f:a=[(datetime.fromisoformat(x['time']),*[float(x[k]) for k in ['open','high','low','close','volume']]) for x in csv.DictReader(f)]
    assert a and all(a[i][0]>a[i-1][0] for i in range(1,len(a)))
    assert all(0<l<=min(o,c)<=max(o,c)<=h and v>0 for _,o,h,l,c,v in a)
    return a
def prepare(coin,unseen=False):
    if not unseen:
        hour=g.read(coin,'hour');old=g.read(coin,'old')
        cache={True:([x[0]+timedelta(hours=1) for x in old],features(old)),False:([x[0]+timedelta(hours=1) for x in hour],features(hour))}
        return [(p,align_rows(rows,old if older else hour,cache[older]),older) for p,rows,older in g.prepare(coin) if p in ALL_SEEN]
    out=[]
    for name,periods in [('unseen_2024',[('2024Q1',datetime(2024,1,1),datetime(2024,4,1)),('2024Q2',datetime(2024,4,1),datetime(2024,7,1)),('2024JulAug',datetime(2024,7,1),datetime(2024,9,1))]),('unseen_2025Q2',[('2025Q2',datetime(2025,4,1),datetime(2025,7,1))])]:
        a=readfile(R/f'{coin}_{name}_60m.csv')
        miss=sum(max(0,round((a[i][0]-a[i-1][0]).total_seconds()/3600)-1) for i in range(1,len(a)))
        print('UNSEEN_DATA',coin,name,len(a),'missing',miss,flush=True)
        rows=[(*z,a[max(0,i-1)][4],None) for i,z in enumerate(a)]
        aligned=align_rows(rows,a)
        for p,start,end in periods:out.append((p,[z for z in aligned if start<=z[0]<end],True))
    return out
class RegimeBook(cl.CleanupBook):
    def __init__(self,p,t,rule,old,fee=.0005,strict=.0002):
        self.rule=rule;self.permit=True
        _,policy,levels,batches,gate=rule
        self.levels=levels;self.anchor_policy=policy
        # CleanupBook performs pairing and profit-funded cleaning. Gate only the ordinary purchases.
        pair.POLICY=(0,'near');cl.CLEAN=(.5,7,.05)
        cfg=(.01,0,batches-1,7,.05,.2,fee,strict,'fixed','ema')
        super().__init__(p,t,cfg,old)
    def ladder(self,ids,p):
        super().ladder(sorted(ids,reverse=True)[:self.levels],p)
    def reset(self,t,prev):
        if self.anchor_policy=='fixed' or not self.permit or (t-self.reset_t).total_seconds()<86400:return
        if self.anchor_policy=='up' and prev<self.anchor*1.02:return
        if self.anchor_policy=='both' and abs(prev/self.anchor-1)<.02:return
        ids=list(self.idle);self.idle={};self.buy=[];self.ladder(ids,prev);self.anchor=prev;self.reset_t=t;self.resets+=1
    def bar(self,t,o,h,l,c,prev,limit,f):
        self.permit=allow(self.rule[-1],f)
        return super().bar(t,o,h,l,c,prev,limit,(self.permit,))
def run(rows,old,rule,fee=.0005,strict=.0002):
    name,policy,levels,maxb,gate=rule
    books=[];idle=g.TOTAL;lastadd=None;armed=False;peak=g.TOTAL;mdd=0.;avg=0.;maxinv=0.;openbars=0;first=rows[0][1];start=None
    for t,o,h,l,c,v,prev,f in rows:
        permit=allow(gate,f);openbars+=int(permit)
        if books and prev<=lastadd*.9:armed=True
        activate=permit and (not books or (len(books)<maxb and armed))
        limit=int(v*l*.001/g.SIZE)
        for b in books:limit=b.bar(t,o,h,l,c,prev,limit,f)
        if activate:
            books.append(RegimeBook(o,t,rule,old,fee,strict));idle-=g.B;lastadd=o;armed=False
            if start is None:start=t
        cash=idle+sum(b.cash for b in books);q=sum(b.qty for b in books);nav=cash+q*c
        peak=max(peak,nav);mdd=min(mdd,nav/peak-1);inv=q*c/nav;avg+=inv;maxinv=max(maxinv,inv);assert cash>=-1e-5
    real=sum(b.real for b in books);unreal=q*c-sum(b.cost for b in books)
    assert abs(nav-g.TOTAL-real-unreal)<1e-4
    liq=cash+q*c*(1-.0005)*(1-fee)
    return dict(rule=name,policy=policy,levels=levels,max_batches=maxb,gate=gate,fee=fee,strict=strict,ret=100*(nav/g.TOTAL-1),liq_ret=100*(liq/g.TOTAL-1),mdd=100*mdd,nav=nav,realized=real,unrealized=unreal,grid=sum(b.grid for b in books),fees=sum(b.fees for b in books),cycles=sum(b.cycles for b in books),resets=sum(b.resets for b in books),batches=len(books),gate_open=100*openbars/len(rows),avg_inventory=100*avg/len(rows),max_inventory=100*maxinv,clean_loss=sum(b.clean_loss for b in books),clean_count=sum(b.clean_count for b in books),paired=sum(b.started for b in books),recovered=sum(b.closed for b in books),hold=100*(c/first/((1+fee)*1.0005)-1),bars=len(rows),start=str(start or ''))
def tests():
    # No look-ahead: perturb a candle and ensure preceding features remain unchanged.
    t=datetime(2026,1,1)
    a=[(t+timedelta(hours=i),100.,101.,99.,100.,100.) for i in range(200)]
    b=list(a);b[-1]=(b[-1][0],100.,150.,99.,150.,100.)
    assert features(a)[:-1]==features(b)[:-1]
    assert not allow('er',None)
    rule=MAP['both24_b1_none'];book=RegimeBook(100000,t,rule,False)
    assert len(book.idle)==24
    book.reset(t+timedelta(days=1),103000)
    assert len(book.idle)==24 and book.resets==1
    fixed=RegimeBook(100000,t,MAP['fixed160_b6_none'],False)
    fixed.reset(t+timedelta(days=2),110000)
    assert fixed.anchor==100000 and fixed.resets==0 and fixed.policy=='near'
    up=RegimeBook(100000,t,MAP['up160_b6_none'],False)
    up.reset(t+timedelta(days=1),90000);assert up.resets==0
    up.reset(t+timedelta(days=2),103000);assert up.resets==1 and up.anchor==103000
    book.reset(t+timedelta(days=2),95000);assert book.resets==2 and book.anchor==95000
    print('TESTS_PASS_FIXED_UP_BOTH',flush=True)
def write(name,rows):
    with (R/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
def worker(arg):
    coin,unseen,names=arg
    out=[]
    for p,rows,old in prepare(coin,unseen):
        for name in names:
            rule=MAP[name]
            out.append(dict(coin=coin,period=p,**run(rows,old,rule)))
            if unseen:out.append(dict(coin=coin,period=p,**run(rows,old,rule,fee=.001,strict=.0005)))
        print('DONE',coin,p,len(names)*(2 if unseen else 1),flush=True)
        write(f'regime_v2_{"unseen" if unseen else "seen"}_{coin}_partial.csv',out)
    return out
def summary(rows,periods,names,fee=.0005):
    v=[x for x in rows if x['fee']==fee]
    gr=defaultdict(list)
    for x in v:gr[x['rule'],x['period']].append(x)
    out=[]
    for name in names:
        z=[x for x in v if x['rule']==name and x['period'] in periods]
        per=[st.mean(x['ret'] for x in gr[name,p]) for p in periods]
        a=lambda k:round(st.mean(x[k] for x in z),5)
        out.append(dict(name=name,n=len(z),ret=a('ret'),mdd=a('mdd'),worst_period=round(min(per),5),positive_periods=sum(x>0 for x in per),positive=sum(x['ret']>0 for x in z),trading=sum(x['cycles']>0 for x in z),cycles=a('cycles'),inventory=a('avg_inventory'),gate=a('gate_open'),batches=a('batches'),full450=round(st.mean(x['ret'] for x in gr[name,'full450']),5) if gr[name,'full450'] else None,per=[round(x,5) for x in per]))
    return out
def main():
    tests()
    unseen='--unseen' in sys.argv
    if unseen:
        names=json.loads((R/'grid_regime_v2_frozen.json').read_text())['candidates']
    else:names=list(MAP)
    print('RUNS',len(names)*5*(8 if not unseen else 4*2),'MODE','UNSEEN' if unseen else 'SEEN',flush=True)
    with ProcessPoolExecutor(max_workers=5) as ex:rows=[x for a in ex.map(worker,[(coin,unseen,names) for coin in COINS]) for x in a]
    write('grid_regime_v2_unseen_results.csv' if unseen else 'grid_regime_v2_seen_results.csv',rows)
    print('COMPLETE',len(rows),'PNL_ERROR',max(abs(x['nav']-g.TOTAL-x['realized']-x['unrealized']) for x in rows),flush=True)
    if not unseen:
        sums=summary(rows,SEEN,names)
        for x in sorted(sums,key=lambda x:x['ret'],reverse=True):print('RANK',json.dumps(x),flush=True)
        # Lock 3 candidates across independent geometry families, plus matched unfiltered controls.
        # No selection on unseen files. At least 24/30 nonzero-cycle results, >=30 mean cycles.
        candidates=[]
        for family in [('fixed',160,6),('up',160,6),('both',24,6),('both',48,6),('fixed',160,1),('both',24,1)]:
            z=[x for x in sums if MAP[x['name']][1:4]==family and MAP[x['name']][-1]!='none' and x['trading']>=24 and x['cycles']>=30]
            if z:
                best=max(z,key=lambda x:(x['ret'],x['worst_period']))
                candidates.extend([best['name'],f'{family[0]}{family[1]}_b{family[2]}_none'])
        candidates=list(dict.fromkeys(candidates))
        if not candidates:candidates=['fixed160_b6_none','fixed160_b1_none','both24_b6_none']
        frozen=dict(selection='Top mean total return among active gated rules per geometry; minimum 24/30 traded and >=30 avg cycles; include paired control; no unseen outcomes accessed',candidates=candidates)
        (R/'grid_regime_v2_frozen.json').write_text(json.dumps(frozen,indent=2))
        print('FROZEN',json.dumps(frozen),flush=True)
    else:
        for fee in [.0005,.001]:
            for x in summary(rows,UNSEEN,names,fee):print('HOLDOUT',fee,json.dumps(x),flush=True)
if __name__=='__main__':main()

