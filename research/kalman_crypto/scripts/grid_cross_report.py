"""Crossing study analysis. Freeze gap choices from early historical development data."""
import csv,statistics as st,math,json,sys
from collections import defaultdict
import grid_cross_study as g
R=g.R
def read(fn):
    with (R/fn).open() as f:a=list(csv.DictReader(f))
    for x in a:
        for k,v in list(x.items()):
            if k not in ('coin','split','start','end','policy','mode'):x[k]=float(v)
    return a
def avg(v,k):return st.mean(x[k] for x in v)
def pct(v):return 100*sum(x['liq_ret']>0 for x in v)/len(v)
def desc(v):
    return dict(n=len(v),mean=round(avg(v,'liq_ret'),4),median=round(st.median(x['liq_ret'] for x in v),4),positive=round(pct(v),2),cycles=round(avg(v,'cycles'),2),turnover=round(avg(v,'turnover'),4),mdd=round(avg(v,'mdd'),4),inventory=round(avg(v,'avg_inventory'),4),worst=round(min(x['liq_ret'] for x in v),4),best=round(max(x['liq_ret'] for x in v),4))
def rank(a):
    order=sorted(range(len(a)),key=a.__getitem__);r=[0.]*len(a);i=0
    while i<len(a):
        j=i+1
        while j<len(a) and a[order[j]]==a[order[i]]:j+=1
        for q in order[i:j]:r[q]=(i+j-1)/2
        i=j
    return r
def corr(v,x,y):
    a=rank([z[x] for z in v]);b=rank([z[y] for z in v]);ma=st.mean(a);mb=st.mean(b)
    da=[x-ma for x in a];db=[x-mb for x in b];den=math.sqrt(sum(x*x for x in da)*sum(x*x for x in db))
    return round(sum(x*y for x,y in zip(da,db))/den,4) if den else 0.
def key(x):return(x['coin'],x['start'])
def base(a):return [x for x in a if x['policy']=='reset' and x['mode']=='pair_clean' and x['gap']==.01]
def group(rv,cut):return 0 if rv<=cut[0] else 1 if rv<=cut[1] else 2
def learn(a):
    d=[x for x in a if x['split']=='dev'];b=base(d)
    cut=st.quantiles([x['pre_rv'] for x in b],n=3,method='inclusive')
    gaps=[x for x in d if x['policy']=='reset' and x['mode']=='pair_clean']
    best=max(g.GAPS,key=lambda p:avg([x for x in gaps if x['gap']==p],'liq_ret'))
    mapping=[]
    for i in range(3):
        z=[x for x in gaps if group(x['pre_rv'],cut)==i]
        mapping.append(max(g.GAPS,key=lambda p:avg([x for x in z if x['gap']==p],'liq_ret')))
    frozen=dict(selection='Early historical periods ending before July 2025 only; max mean liquidation return within reset/pair_clean family; 14-day windows; no July-August 2025 outcomes inspected',rv_cuts=cut,gap_map=mapping,fixed_gap=best,pre_cross_median=st.median(x['pre_cross1'] for x in b),during_rv_median=st.median(x['during_rv'] for x in b),during_cross_median=st.median(x['during_cross1'] for x in b),pre_score_median=st.median(x['pre_score'] for x in b))
    (R/'grid_cross_frozen.json').write_text(json.dumps(frozen,indent=2))
    print('FROZEN',json.dumps(frozen),flush=True);return frozen
def evaluate(a,F):
    for split in sorted({x['split'] for x in a}):
        s=[x for x in a if x['split']==split];b=base(s)
        print('SPLIT',split,'WINDOWS',len(b),'RULE_RUNS',len(s),flush=True)
        print('BASE',json.dumps(desc(b)),flush=True)
        for metric in ['during_rv','during_cross1','during_er','during_drift','during_revisit1','pre_rv','pre_cross1','pre_er','pre_drift','pre_score']:
            print('CORR',split,metric,'cycles',corr(b,metric,'cycles'),'net',corr(b,metric,'liq_ret'),flush=True)
        for typ in ['during_rv','during_cross1','pre_cross1','pre_score']:
            cutoff=F[typ.replace('cross1','cross')+'_median']
            for h in [False,True]:
                z=[x for x in b if (x[typ]>=cutoff)==h]
                if z:print('BIN',split,typ,'high' if h else 'low',json.dumps(desc(z)),flush=True)
        for trend in ['down','flat','up']:
            for hi in [False,True]:
                def t(x):return 'down' if x['during_drift']<-.03 else 'up' if x['during_drift']>.03 else 'flat'
                z=[x for x in b if t(x)==trend and (x['during_cross1']>=F['during_cross_median'])==hi]
                if z:print('TREND_CROSS',split,trend,'high' if hi else 'low',json.dumps(desc(z)),flush=True)
        for pol in ['fixed','reset']:
            for mode in ['plain','pair_clean','pair']:
                for gap in g.GAPS:
                    z=[x for x in s if x['policy']==pol and x['mode']==mode and x['gap']==gap]
                    if z:print('GAP',split,pol,mode,gap,json.dumps(desc(z)),flush=True)
        # Compare frozen dynamic gap to fixed 1% and development-best fixed gap.
        ix={(x['coin'],x['start'],x['gap']):x for x in s if x['policy']=='reset' and x['mode']=='pair_clean'}
        adaptive=[ix[x['coin'],x['start'],F['gap_map'][group(x['pre_rv'],F['rv_cuts'])]] for x in b]
        fixed=[ix[x['coin'],x['start'],F['fixed_gap']] for x in b]
        for name,z in [('fixed_1',b),('dev_best_fixed',fixed),('vol_adapt',adaptive)]:
            print('FROZEN_RESULT',split,name,json.dumps(desc(z)),flush=True)
        # Coin selection at window start, same number of sleeves. All liquidated at day 14.
        for label,rr in [('gap1',b),('adaptive',adaptive)]:
            periods=defaultdict(list)
            for x in rr:periods[x['start']].append(x)
            out=defaultdict(list)
            for t,v in sorted(periods.items()):
                if len(v)!=5:continue
                fixed4=[x for x in v if x['coin']!='DOGE']
                choices={'fixed4':fixed4,'vol4':sorted(v,key=lambda x:x['pre_rv'],reverse=True)[:4],'cross4':sorted(v,key=lambda x:x['pre_cross1'],reverse=True)[:4],'score4':sorted(v,key=lambda x:x['pre_score'],reverse=True)[:4]}
                # All strategies have the same 7.2m budget; 4 sleeves of 1.2m.
                out['mean_random4'].append(sum(x['liq_ret'] for x in v)*.8/6)
                for name,zz in choices.items():out[name].append(sum(x['liq_ret'] for x in zz)/6)
            for name,z in out.items():
                print('ALLOC',split,label,name,json.dumps(dict(n=len(z),mean=round(st.mean(z),5),positive=sum(x>0 for x in z),worst=round(min(z),5),best=round(max(z),5),delta_vs_random4=round(st.mean(a-b for a,b in zip(z,out['mean_random4'])),5))),flush=True)
        for coin in g.COINS:
            z=[x for x in b if x['coin']==coin];print('COIN',split,coin,json.dumps(desc(z)),flush=True)
if __name__=='__main__':
    a=read('grid_cross_seen_results.csv')
    if '--holdout' in sys.argv:
        F=json.loads((R/'grid_cross_frozen.json').read_text());evaluate(read('grid_cross_holdout_results.csv'),F)
    else:
        F=learn(a);evaluate(a,F)


