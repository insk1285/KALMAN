"""Frozen ridge prediction from early data; later replay is chronological.
No live trading, no external dependencies beyond numpy."""
import csv,json,math,statistics as st
from collections import defaultdict
import numpy as np
import grid_cross_report as cr
import grid_cross_study as g
R=g.R
FEATURES=['rv','er','drift','range','daily_range','cross05','cross1','cross2','revisit1']
def vector(x):
    return [math.log1p(x[k]) if k.startswith('cross') else x[k] for k in FEATURES]
def prior(x):return {k:x['pre_'+k] for k in FEATURES}
def fit(rows,target,alpha=.1):
    X=np.array([vector(prior(x)) for x in rows],float);y=np.array([target(x) for x in rows])
    mu=X.mean(axis=0);sd=X.std(axis=0);sd=np.maximum(sd,1e-8)
    Z=(X-mu)/sd
    coef=np.linalg.solve(Z.T@Z+len(Z)*alpha*np.eye(Z.shape[1]),Z.T@(y-y.mean()))
    return dict(mu=mu.tolist(),sd=sd.tolist(),coef=coef.tolist(),intercept=float(y.mean()),alpha=alpha)
def pred(m,x):
    return float(m['intercept']+sum((a-b)/s*c for a,b,s,c in zip(vector(x),m['mu'],m['sd'],m['coef'])))
def scores(f,m):
    cross=max(0.,math.expm1(min(12.,pred(m['cross'],f))))
    down=min(1.,max(0.,pred(m['down'],f)))
    return {'raw_cross':f['cross1'],'vol':f['rv'],'ridge_cross':cross,'ridge_risk':cross*(1-down),'ridge_net':pred(m['net'],f),'pred_down':down}
def data():
    a=cr.read('grid_cross_seen_results.csv')+cr.read('grid_cross_holdout_results.csv')
    return [x for x in a if x['policy']=='reset' and x['mode']=='pair_clean' and x['gap']==.015]
def main():
    a=data();dev=[x for x in a if x['split']=='dev']
    assert max(x['end'] for x in dev)<='2025-07-01T00:00:00'
    M={'cross':fit(dev,lambda x:math.log1p(x['during_cross1'])),'down':fit(dev,lambda x:float(x['during_drift']<-.03)),'net':fit(dev,lambda x:x['liq_ret'])}
    frozen=dict(features=FEATURES,train_n=len(dev),train_end=max(x['end'] for x in dev),models=M,down_threshold=-.03,gap=.015,alpha=.1,selection='Fixed models, no fit on later rows; chronological historical replay; later periods already examined in prior research')
    (R/'grid_cross_predict_frozen.json').write_text(json.dumps(frozen,indent=2))
    print('FROZEN',len(dev),frozen['train_end'],flush=True)
    out=[]
    for x in a:
        sc=scores(prior(x),M);out.append(dict(coin=x['coin'],split=x['split'],start=x['start'],end=x['end'],actual_cross=x['during_cross1'],actual_down=int(x['during_drift']<-.03),actual_drift=x['during_drift'],actual_net=x['liq_ret'],cycles=x['cycles'],mdd=x['mdd'],**sc))
    g.write('grid_cross_prediction_results.csv',out)
    for split in ['dev','retro','holdout']:
        v=[x for x in out if x['split']==split];n=len(v)
        baseline_cross=st.mean(x['during_cross1'] for x in dev);pdown=st.mean(x['during_drift']<-.03 for x in dev)
        print('PRED',split,n,'cross_actual',round(st.mean(x['actual_cross'] for x in v),4),'naive_mae',round(st.mean(abs(x['raw_cross']-x['actual_cross']) for x in v),4),'ridge_mae',round(st.mean(abs(x['ridge_cross']-x['actual_cross']) for x in v),4),'const_mae',round(st.mean(abs(baseline_cross-x['actual_cross']) for x in v),4),'down_actual',round(st.mean(x['actual_down'] for x in v),4),'brier',round(st.mean((x['pred_down']-x['actual_down'])**2 for x in v),5),'const_brier',round(st.mean((pdown-x['actual_down'])**2 for x in v),5),flush=True)
        for k in ['raw_cross','vol','ridge_cross','ridge_risk','ridge_net','pred_down']:
            print('CORR',split,k,'cross',cr.corr(v,k,'actual_cross'),'net',cr.corr(v,k,'actual_net'),'down',cr.corr(v,k,'actual_down'),flush=True)
        by=defaultdict(list)
        for x in v:by[x['start']].append(x)
        plans=defaultdict(list)
        for t,z in sorted(by.items()):
            if len(z)!=5:continue
            plans['random4'].append(sum(x['actual_net'] for x in z)*.8/6)
            plans['fixed4'].append(sum(x['actual_net'] for x in z if x['coin']!='DOGE')/6)
            for k in ['raw_cross','vol','ridge_cross','ridge_risk','ridge_net']:
                zz=sorted(z,key=lambda x:(x[k],x['coin']),reverse=True)[:4]
                plans[k].append(sum(x['actual_net'] for x in zz)/6)
        for k,z in plans.items():print('ALLOC',split,k,len(z),round(st.mean(z),5),'positive',sum(x>0 for x in z),'delta',round(st.mean(x-y for x,y in zip(z,plans['random4'])),5),flush=True)
    print('COMPLETE',len(out),flush=True)
if __name__=='__main__':main()

