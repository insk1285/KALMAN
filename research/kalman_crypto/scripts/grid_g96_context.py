"""Causal context extension, fixed core basket with available-history screening."""
import math,statistics as st
from collections import deque
from datetime import timedelta
import grid_crash_context as ctx
import grid_crash_phase as ph
import grid_order_v4 as v
import grid_cross_study as g
R=v.R;H=timedelta(hours=1);DAY=timedelta(days=1)
def context_files(files,coins):
    hs={c:ctx.features(g.read(R/f'{c}_{files[c]}.csv')) for c in coins}
    core=[c for c in v.ALL if c in hs];m={}
    for t in sorted({t for c in core for t in hs[c]}):
        z=[hs[c][t] for c in core if t in hs[c]]
        if len(z)<14:continue
        m[t]=(sum(x[1]<=-.05 for x in z)/len(z),sum(x[0]<=-.02 for x in z)/len(z),st.median(x[1] for x in z),st.median(x[0] for x in z),len(z))
    return hs,m
def liquid(a):
    q=deque();total=0.;out={}
    for t,o,h,l,p,vol in a:
        val=p*vol;q.append((t,val,p));total+=val
        while q and t-q[0][0]>=14*DAY:total-=q.popleft()[1]
        if len(q)>=int(14*24*.95) and t-q[0][0]>=timedelta(days=13,hours=22):out[t+H]=(total/14,p/q[0][2]-1,len(q))
    return out
def build(context,coins,files,period):
    # Existing phase implementation expects complete 17-asset dictionary; use empty maps for unavailable assets.
    hs,m=context
    for c in v.ALL:hs.setdefault(c,{})
    p=ph.phase(context)
    l={}
    if period=='expanded180':
        l={c:liquid(g.read(R/f'{c}_{files[c]}.csv')) for c in coins}
    return p,l
def allow(rule,t,c,p,l,context):
    x=p.get(t)
    if x is None or not x[.6][0]:return False
    age=x[.6][2]
    if rule=='breadth60':return True
    if rule=='liquid_guard':
        z=l.get(c,{}).get(t);return z is not None and z[0]>=1e9 and z[1]>=-.25
    required={'late6':6,'late12':12,'late24':24,'late48':48,'stabilize':6,'exit72':6,'exit168':6,'stop10':6,'late_liquid':6,'late_liquid_exit168':6}[rule]
    if age<required:return False
    if rule=='stabilize':
        k=context[1][t];return k[3]>=-.01 and k[2]<=-.03
    if rule in ('late_liquid','late_liquid_exit168'):
        z=l.get(c,{}).get(t);return z is not None and z[0]>=1e9 and z[1]>=-.25
    return True

