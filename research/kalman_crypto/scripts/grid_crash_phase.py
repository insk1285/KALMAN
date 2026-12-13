"""Causal crash episodes, market lead and lagged liquidity; historical research."""
import csv,json,math,statistics as st
from datetime import datetime,timedelta
from collections import defaultdict,deque
import grid_crash_context as ctx
import grid_order_v4 as v
import grid_cross_study as g
R=v.R;H=timedelta(hours=1);DAY=timedelta(days=1);THRESH=(.4,.6,.8)
def phase(context):
    hs,m=context;out={};last={q:None for q in THRESH};first=last.copy()
    btc_on=alt_on=None;prev_btc=prev_alt=False;prev_t=None
    for t,k in sorted(m.items()):
        b24,b3,med24,med3,n=k
        bt=hs['BTC'].get(t)
        alts=[hs[c][t] for c in ctx.CORE if c!='BTC' and t in hs[c]]
        if bt is None or len(alts)<13:continue
        if prev_t is None or t-prev_t>H:prev_btc=prev_alt=False
        b=bt[1]<=-.05 or bt[0]<=-.02
        a=sum(z[1]<=-.05 for z in alts)/len(alts)>=.6 or sum(z[0]<=-.02 for z in alts)/len(alts)>=.6
        if b and not prev_btc:btc_on=t
        if a and not prev_alt:alt_on=t
        lead='unresolved'
        if btc_on and alt_on and abs(btc_on-alt_on)<=DAY and t-max(btc_on,alt_on)<=DAY and b and a:
            lead='btc_first' if btc_on<alt_on else 'alt_first' if alt_on<btc_on else 'same_hour'
        rel=bt[1]-st.median(z[1] for z in alts)
        reltype='btc_deeper' if rel<=-.02 else 'alt_deeper' if rel>=.02 else 'similar'
        d=dict(lead=lead,reltype=reltype,breadth=max(b24,b3),btc_rel=rel)
        for q in THRESH:
            active=max(b24,b3)>=q
            if active:
                if last[q] is None or t-last[q]>DAY:first[q]=t
                last[q]=t
            age=(t-first[q]).total_seconds()/3600 if first[q] else None
            since=(t-last[q]).total_seconds()/3600 if last[q] else None
            d[q]=(active,first[q],age,since)
        out[t]=d;prev_btc=b;prev_alt=a;prev_t=t
    return out
def liquidity(c):
    a=ctx.raw(c);q=deque();total=0.;out={}
    for t,o,h,l,p,vol in a:
        # At candle completion, use only data through this bar.
        amount=p*vol;q.append((t,amount,p));total+=amount
        while q and t-q[0][0]>=14*DAY:
            total-=q.popleft()[1]
        if len(q)>=int(14*24*.95) and t-q[0][0]>=timedelta(days=13,hours=22):
            out[t+H]=(total/14,p/q[0][2]-1,len(q))
    return out
def build(context,coins,need_liq):
    p=phase(context);l={c:liquidity(c) for c in coins} if need_liq else {}
    return p,l
def allow(rule,t,c,p,l):
    x=p.get(t)
    if x is None:return False
    q=.4 if rule=='breadth40' else .8 if rule=='breadth80' else .6
    active,ep,age,since=x[q]
    if rule=='post6':return not active and since is not None and 0<since<=6
    if not active:return False
    if rule=='early6':return age<6
    if rule=='late6':return age>=6
    if rule in ('btc_first','alt_first'):return x['lead']==rule
    if rule in ('liquid','liquid_guard'):
        z=l.get(c,{}).get(t)
        return z is not None and z[0]>=1e9 and (rule!='liquid_guard' or z[1]>=-.25)
    return True
def audit():
    context=ctx.build(ctx.CORE);p=phase(context);start=v.END-450*DAY
    for q in THRESH:
        a=[(t,x[q]) for t,x in p.items() if start<=t<v.END and x[q][0]]
        ids={x[1] for t,x in a}
        print('BREADTH',q,len(a),'episodes',len(ids),flush=True)
    out=[]
    for period in ['full450','full180']:
        for profile in ['base','strict']:
            path=R/f'grid_crash_inverse_events_{period}_6_{profile}_systemic_only.csv'
            for z in csv.DictReader(path.open()):
                t=datetime.fromisoformat(z['entry']);x=p.get(t)
                if x is None or not x[.6][0]:continue
                ep=x[.6][1];age=x[.6][2]
                out.append(dict(z,episode=ep.isoformat(),age=age,lead=x['lead'],reltype=x['reltype'],breadth=x['breadth']))
    g.write('grid_crash_phase_audit.csv',out)
    for period in ['full450','full180']:
        a=[z for z in out if z['period']==period and z['profile']=='strict']
        print('AUDIT',period,len(a),'pnl',round(sum(float(z['pnl']) for z in a),2),flush=True)
        for mode in ['age','lead','reltype','breadth','episode']:
            groups=defaultdict(list)
            for z in a:
                if mode=='age':k='0-6h' if z['age']<6 else '6-24h' if z['age']<24 else '24h+'
                elif mode=='breadth':k='60-80' if z['breadth']<.8 else '80+'
                else:k=z[mode]
                groups[k].append(z)
            if mode=='episode':
                vals=sorted((sum(float(z['pnl']) for z in a),k,len(a)) for k,a in groups.items())
                tot=sum(z[0] for z in vals)
                print('EPISODES',period,len(vals),'positive',sum(z[0]>0 for z in vals),'median',round(st.median(z[0] for z in vals),2),'max',vals[-1],'min',vals[0],'ex_top1',round(tot-vals[-1][0],2),'ex_top3',round(tot-sum(z[0] for z in vals[-3:]),2),flush=True)
            else:
                for k,z in sorted(groups.items()):
                    valid=[a for a in z if int(a['closed']) or float(a['hours'])>=168]
                    hit=sum(int(a['closed']) and float(a['hours'])<=168 for a in valid)
                    print('GROUP',period,mode,k,len(z),'hit7',round(hit/max(1,len(valid)),5),'pnl',round(sum(float(a['pnl']) for a in z),2),'mean',round(st.mean(float(a['pnl']) for a in z),2),'median_hours',round(st.median(float(a['hours']) for a in z),2),flush=True)
    # End-of-episode market rebound: retrospective endpoint, next 24/72h core median price change.
    raw={c:{z[0]+H:z[4] for z in ctx.raw(c)} for c in ctx.CORE}
    groups=defaultdict(list)
    for t,z in p.items():
        if t>=start and t<v.END and z[.6][0]:groups[z[.6][1]].append(t)
    ev=[]
    for ep,ts in sorted(groups.items()):
        end=max(ts)
        # Exclude last episode if the subsequent 72h is not fully observed.
        if end+72*H>v.END:continue
        r=[]
        for h in [24,72]:
            a=[raw[c][end+h*H]/raw[c][end]-1 for c in ctx.CORE if end in raw[c] and end+h*H in raw[c]]
            if len(a)<14:break
            r.append(st.median(a))
        if len(r)==2:ev.append(dict(episode=ep.isoformat(),last_active=end.isoformat(),hours=len(ts),r24=r[0],r72=r[1],both_positive=int(min(r)>0)))
    g.write('grid_crash_episode_rebound.csv',ev)
    print('EPISODE_REBOUND',len(ev),'positive24',sum(z['r24']>0 for z in ev),'positive72',sum(z['r72']>0 for z in ev),'both',sum(z['both_positive'] for z in ev),'median24',round(st.median(z['r24'] for z in ev),5),'median72',round(st.median(z['r72'] for z in ev),5),flush=True)
if __name__=='__main__':ctx.tests();audit()

