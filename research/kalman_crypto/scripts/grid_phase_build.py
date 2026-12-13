"""Patch the existing accounting-checked inverse engine for phase rules."""
from pathlib import Path
import os
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
s=(R/'grid_crash_inverse.py').read_text(encoding='utf-8-sig')
def sub(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
sub('import grid_crash_context as ctx','import grid_crash_context as ctx\nimport grid_crash_phase as ph\nimport statistics as st')
sub('    return data,times,ctx.build(COINS)', '''    if period=='julaug62':
        hs={}
        for c in COINS:
            fn='cross_holdout_60m' if c in v.o.COINS else 'adaptive_early_60m'
            hs[c]=ctx.features(g.read(R/f'{c}_{fn}.csv'))
        market={}
        for t in sorted({t for c in COINS for t in hs[c]}):
            x=[hs[c][t] for c in COINS if t in hs[c]]
            if len(x)>=14:
                market[t]=(sum(z[1]<=-.05 for z in x)/len(x),sum(z[0]<=-.02 for z in x)/len(x),st.median(z[1] for z in x),st.median(z[0] for z in x),len(x))
        context=(hs,market)
    else:
        context=ctx.build(COINS)
    return data,times,context,ph.build(context,COINS,period=='expanded90')''')
sub('data,times,context=prep;fee,strict,part=PROFILES[profile]','data,times,context,phaseprep=prep;phases,liqs=phaseprep;fee,strict,part=PROFILES[profile]')
sub("            if f is None or cutoff(rule,r)>=1.:continue","            if f is None or not ph.allow(rule,hh,c,phases,liqs):continue")
# Remove obsolete sizing logic and only apply the phase admission policy.
a=s.index('            info=ctx.at(t,c,context)')
b=s.index('                candidates.append(',a)
s=s[:a]+'''            for i,(bid,ask) in b.idle.items():
                zscore=v.raw(coef,bid,ask)
                if zscore<cut:continue
                pscore=1/(1+math.exp(-max(-30.,min(30.,zscore))))
                m=2 if pscore>=.98 else 1
'''+s[b:]
sub("systemic=int(systemic))","systemic=int(systemic),phase_age=phases[hh][.6][2],phase_lead=phases[hh]['lead'],phase_breadth=phases[hh]['breadth'])")
sub("f'grid_crash_inverse_events_{period}_{n}_{profile}_{rule}.csv'","f'grid_phase_events_{period}_{n}_{profile}_{rule}.csv'")
sub("f'grid_crash_inverse_{period}_{n}_{profile}_partial.csv'","f'grid_phase_{period}_{n}_{profile}_{rules[0]}_partial.csv'")
# Keep phase candidates frozen, run 29 matched experiments.
s=s[:s.index("if __name__=='__main__':")]+'''if __name__=='__main__':
    tests();ctx.tests()
    rules=['breadth40','breadth60','breadth80','early6','late6','post6','btc_first','alt_first']
    tasks=[('full450',6,'strict',rules[:4]),('full450',6,'strict',rules[4:]),('full180',6,'strict',rules[:4]),('full180',6,'strict',rules[4:]),('expanded90',6,'strict',['breadth40','breadth60','breadth80','liquid','liquid_guard']),('julaug62',6,'strict',['breadth40','breadth60','breadth80']),('full450',6,'base',['breadth40','breadth60','breadth80'])]
    print('TASKS',sum(len(t[-1]) for t in tasks),flush=True)
    with ProcessPoolExecutor(max_workers=7) as ex:r=[x for a in ex.map(worker,tasks) for x in a]
    g.write('grid_phase_results.csv',r)
    print('COMPLETE',len(r),'PNL',max(x['pnl_error'] for x in r),'EVENT',max(x['event_error'] for x in r),flush=True)
'''
(R/'grid_phase_replay.py').write_text(s,encoding='utf8')
print('BUILD_PASS',flush=True)

