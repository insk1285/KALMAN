"""Offline paper engine: restartable, no exchange order or private API.
Completed candles are injected one at a time; all order decisions use prior features.
Historical replay validates state/accounting, not actual queue priority."""
import csv,json,math,hashlib
from pathlib import Path
from collections import defaultdict,Counter
from datetime import datetime,timedelta
import grid_g96 as g
import grid_g96_context as gx
R=g.R;TOTAL=g.TOTAL;B=g.B;S=g.S
def atomic(path,obj):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,sort_keys=True,ensure_ascii=False,allow_nan=False),encoding='utf8');tmp.replace(path)
def digest(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).hexdigest()
class Paper:
    def __init__(self,coins,model,n=6,rule='late6',profile='strict'):
        self.coins=list(coins);self.model=model;self.n=n;self.rule=rule;self.profile=profile
        self.fee,self.strict,self.part=g.PROFILES[profile];self.debit=S*(1+self.fee);self.cap=n*24
        self.reserve=TOTAL-n*B;self.cash=n*B;self.books={};self.prev={};self.marks={};self.last=None;self.ledger=[];self.trace=[];self.peak=TOTAL;self.mdd=0.;self.nav=TOTAL;self.bars=0
        self.protocol=digest(dict(coins=self.coins,model=model,n=n,rule=rule,profile=profile,paper=True))
    def step(self,t,rows,context,phase,liq):
        if self.last is not None and t<=self.last:raise ValueError('duplicate or out-of-order candle')
        if not rows:raise ValueError('empty bar')
        held_units=sum(b.units for b in self.books.values())
        hh=t.replace(minute=0,second=0,microsecond=0)
        candidates=[];new=set();probs={}
        for c in self.coins:
            if c not in rows:continue
            tt,op,h,l,p,vol,f=rows[c];assert tt==t
            if c not in self.books:
                self.books[c]=g.Book(op,t);self.prev[c]=op;self.marks[c]=p;new.add(c);continue
            b=self.books[c];b.reset(t,self.prev[c],.02)
            if f is None or not gx.allow(self.rule,hh,c,phase,liq,context):continue
            coef=g.v.coeff(self.model,f,b.cost)
            cut=math.log(.97/.03)
            for i,(bid,ask) in b.idle.items():
                z=g.v.raw(coef,bid,ask)
                if z<cut:continue
                prob=1/(1+math.exp(-max(-30.,min(30.,z))))
                m=2 if prob>=.98 else 1
                candidates.append((max(0.,math.log(self.prev[c]/bid)),c,i,m));probs[c,i]=prob
        rem=self.cap-held_units;chosen=defaultdict(dict);coin_reserved=Counter();funds=0.
        for dist,c,i,m in sorted(candidates):
            if rem<=0:break
            room=24-self.books[c].units-coin_reserved[c]
            if m>room or m>rem:continue
            extra=m*self.debit+(B*.2 if not chosen[c] else 0.)
            if funds+extra>self.cash+1e-6:continue
            chosen[c][i]=m;coin_reserved[c]+=m;funds+=extra;rem-=m
        assert held_units+sum(coin_reserved.values())<=self.cap and funds<=self.cash+1e-5
        net=spent=0.;stamp=t.isoformat()
        for c in self.coins:
            if c not in rows:continue
            _,op,h,l,p,vol,f=rows[c];b=self.books[c];prev=self.prev[c];self.prev[c]=p;self.marks[c]=p
            if c in new:continue
            prior=b.held.copy()
            dd,ss=b.bar(t,h,l,vol,chosen[c],self.fee,self.strict,self.part,op,prev,self.rule);net+=dd;spent+=ss
            for i,z in prior.items():
                if i in b.held:continue
                bid,ask,q,d,n,bt=z;px,reason=b.exit_log[i];credit=q*px*(1-self.fee)
                self.ledger.append(dict(time=stamp,coin=c,slot=i,side='sell',units=n,price=px,qty=q,cash_delta=credit,pnl=credit-d,reason=reason,entry=bt.isoformat()))
            for i in chosen[c]:
                if i not in b.held or i in prior:continue
                bid,ask,q,d,n,bt=b.held[i]
                self.ledger.append(dict(time=stamp,coin=c,slot=i,side='buy',units=n,price=bid,qty=q,cash_delta=-d,pnl=0.,reason='model_admission',entry=stamp,prob=probs[c,i]))
        assert spent<=sum(coin_reserved.values())*self.debit+1e-4
        self.cash+=net;assert self.cash>=-1e-4
        units=sum(b.units for b in self.books.values());cost=sum(b.cost for b in self.books.values());assert units<=self.cap and abs(cost-units*self.debit)<1e-3
        inv=sum(b.qty*self.marks[c] for c,b in self.books.items());self.nav=self.reserve+self.cash+inv
        real=sum(b.real for b in self.books.values());assert abs(self.nav-TOTAL-real-(inv-cost))<1e-4
        self.peak=max(self.peak,self.nav);self.mdd=min(self.mdd,self.nav/self.peak-1)
        self.last=t;self.bars+=1
        self.trace.append(dict(time=stamp,nav=self.nav,cash=self.reserve+self.cash,held_cost=cost,held_units=units,reserved_units=sum(coin_reserved.values()),reserved_cash=funds))
    def summary(self):
        inv=sum(b.qty*self.marks[c] for c,b in self.books.items());liq=self.reserve+self.cash+inv*.9995*(1-self.fee)
        return dict(paper_only=True,bars=self.bars,coins=len(self.coins),last=self.last.isoformat() if self.last else None,nav=self.nav,liq_nav=liq,liq_ret=100*(liq/TOTAL-1),mdd=100*self.mdd,buys=sum(b.buys for b in self.books.values()),cycles=sum(b.cycles for b in self.books.values()),ledger_n=len(self.ledger),held_units=sum(b.units for b in self.books.values()),cash=self.reserve+self.cash,protocol=self.protocol)
    def save(self,path):
        books={}
        for c,b in self.books.items():
            d={k:v for k,v in vars(b).items() if k not in ('idle','held','reset_t','exit_log')}
            d['reset_t']=b.reset_t.isoformat();d['idle']={str(i):list(z) for i,z in b.idle.items()}
            d['held']={str(i):list(z[:-1])+[z[-1].isoformat()] for i,z in b.held.items()}
            books[c]=d
        payload=dict(protocol=self.protocol,coins=self.coins,n=self.n,rule=self.rule,profile=self.profile,books=books,prev=self.prev,marks=self.marks,cash=self.cash,last=self.last.isoformat(),ledger=self.ledger,trace=self.trace,peak=self.peak,mdd=self.mdd,nav=self.nav,bars=self.bars)
        atomic(path,dict(payload=payload,checksum=digest(payload)))
    @classmethod
    def load(cls,path,model):
        wrapper=json.loads(path.read_text(encoding='utf8'));d=wrapper['payload']
        if digest(d)!=wrapper['checksum']:raise ValueError('checkpoint checksum mismatch')
        a=cls(d['coins'],model,d['n'],d['rule'],d['profile'])
        if a.protocol!=d['protocol']:raise ValueError('model or config mismatch')
        for c,b0 in d['books'].items():
            b=g.Book.__new__(g.Book);b.__dict__.update(b0)
            b.reset_t=datetime.fromisoformat(b0['reset_t']);b.idle={int(i):tuple(z) for i,z in b0['idle'].items()}
            b.held={int(i):tuple(z[:-1])+ (datetime.fromisoformat(z[-1]),) for i,z in b0['held'].items()}
            a.books[c]=b
        for k in ['prev','marks','cash','ledger','trace','peak','mdd','nav','bars']:setattr(a,k,d[k])
        a.last=datetime.fromisoformat(d['last']);return a
def main():
    prep=g.prepare('full180');data,times,context,ph=prep;phase,liq=ph
    m=json.loads((R/'grid_order_v4_frozen.json').read_text())['p'];model=dict(weights=m['weights'][2],bias=m['bias'][2])
    a=Paper(g.COINS,model);checkpoint=R/'grid_paper_checkpoint.json';split=len(times)//2
    for j,t in enumerate(times):
        rows={c:data[c][t] for c in g.COINS if t in data[c]}
        a.step(t,rows,context,phase,liq)
        if j==split:
            a.save(checkpoint);s=a.summary();a=Paper.load(checkpoint,model);assert a.summary()==s
            try:a.step(t,rows,context,phase,liq)
            except ValueError:pass
            else:raise AssertionError('duplicate not rejected')
            print('RESTART_PASS',j+1,len(a.ledger),flush=True)
    a.save(checkpoint);z=a.summary()
    # Compare complete replay to independent previously stored phase engine result.
    ref=next(x for x in csv.DictReader((R/'grid_phase_results.csv').open()) if x['period']=='full180' and x['rule']=='late6' and x['profile']=='strict')
    assert abs(z['liq_ret']-float(ref['liq_ret']))<1e-9 and abs(z['mdd']-float(ref['mdd']))<1e-9 and z['cycles']==int(ref['cycles']),(z,ref)
    assert abs(sum(e['cash_delta'] for e in a.ledger)+TOTAL-z['cash'])<1e-4
    # Use consistent schema for both sides.
    fields=['time','coin','slot','side','units','price','qty','cash_delta','pnl','reason','entry','prob']
    with (R/'grid_paper_ledger.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(a.ledger)
    g.g.write('grid_paper_equity.csv',a.trace)
    atomic(R/'grid_paper_summary.json',z)
    print('PAPER_MATCH_PASS',json.dumps(z),flush=True)
    print('NO_LIVE_ORDERS',flush=True)
if __name__=='__main__':main()

