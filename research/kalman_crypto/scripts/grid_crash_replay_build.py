"""Versioned causal crash controls with unchanged notional risk cap."""
import os
from pathlib import Path
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
s=(R/'grid_adaptive_v2.py').read_text(encoding='utf-8-sig')
def sub(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
sub("import grid_cross_study as g","import grid_cross_study as g\nimport grid_crash_context as ctx")
sub("RULES=['fixed6','prob_size','prob12','rare_large','rebound12','guarded']","RULES=['prob12','systemic_size','systemic_cap','volume_guard','isolated_size','joint']")
sub('    return data,times','    return data,times,ctx.build(COINS)')
sub("    data,times=prep;fee,strict,part=PROFILES[profile]","    data,times,context=prep;fee,strict,part=PROFILES[profile]")
sub('    for t in times:\n        current=', '''    market_hours=0;risk_block_hours=0
    for t in times:
        hh=t.replace(minute=0,second=0,microsecond=0);mk=context[1].get(hh)
        systemic=bool(mk and (mk[0]>=.6 or mk[1]>=.6))
        market_hours+=int(systemic)
        market_cap=48 if systemic and rule in ('systemic_cap','joint') else cap
        if held_units>=market_cap and market_cap<cap:risk_block_hours+=1
        current=''')
sub("            for i,(bid,ask) in b.idle.items():","            info=ctx.at(t,c,context)\n            for i,(bid,ask) in b.idle.items():")
sub('                m=size_for(rule,pscore,r,b.units,held_units,cap,f)','''                m=2 if pscore>=.98 else 1
                if rule!='prob12':
                    if info is None:m=1
                    elif rule in ('systemic_size','systemic_cap') and systemic:m=1
                    elif rule=='volume_guard' and info['vr']>=2 and info['r3_ctx']<-.02:m=1
                    elif rule=='isolated_size' and not(info['rel24']<=-.03 and not systemic):m=1
                    elif rule=='joint':
                        if systemic or (info['vr']>=2 and info['r3_ctx']<-.02) or r=='sharp_up':m=1''')
sub('eligible+=len(candidates);rem=cap-held_units;','eligible+=len(candidates);rem=max(0,market_cap-held_units);')
sub('r3=f[1][0],r24=f[1][1],r168=f[1][3],rv24=f[1][4])','r3=f[1][0],r24=f[1][1],r168=f[1][3],rv24=f[1][4],systemic=int(systemic))')
sub("f'grid_adaptive_v2_events_{period}_{n}_{profile}_{rule}.csv'","f'grid_crash_events_{period}_{n}_{profile}_{rule}.csv'")
sub('return dict(event_error=event_error,','return dict(market_hours=market_hours,risk_block_hours=risk_block_hours,universe=len(COINS),event_error=event_error,')
sub("f'grid_adaptive_v2_{period}_{n}_{profile}_partial.csv'","f'grid_crash_{period}_{n}_{profile}_partial.csv'")
# Additional periods use identical frozen model and historical coverage.
sub("    if period=='julaug62':","""    global COINS
    if period in ('expanded90','core90','recent21m'):
        from datetime import datetime
        if period=='expanded90':
            extra=json.loads((R/'grid_crash_expanded_protocol.json').read_text())['assets']
            COINS=v.ALL+[c for c in extra if (R/f'{c}_crash_expand_60m.csv').exists()]
        elif period=='recent21m':COINS=v.o.COINS
        else:COINS=v.ALL
        a={}
        for c in COINS:
            if period=='recent21m':
                a[c]=v.o.prep(c,('cross_21d_1m',END-21*DAY,END,False,period,1,'60m_465d'))
            else:
                fn=v.fn(c) if c in v.ALL else 'crash_expand_60m'
                a[c]=v.o.prep(c,(fn,END-90*DAY,END,False,period,60,fn))
    elif period=='julaug62':""")
s=s[:s.index("if __name__=='__main__':")]+'''if __name__=='__main__':
    import sys
    tests();ctx.tests()
    if '--expanded' in sys.argv:
        tasks=[(p,6,profile,['prob12','systemic_size','systemic_cap','joint']) for p in ['core90','expanded90'] for profile in ['base','strict']]
        name='expanded'
    elif '--minute' in sys.argv:
        tasks=[('recent21m',6,p,['prob12','systemic_cap','joint']) for p in ['base','strict']]
        name='minute'
    else:
        tasks=[(p,6,profile,RULES) for p in ['full450','full180'] for profile in ['base','strict']]
        name='core'
    print('TASKS',name,sum(len(t[-1]) for t in tasks),flush=True)
    with ProcessPoolExecutor(max_workers=4) as ex:r=[x for a in ex.map(worker,tasks) for x in a]
    g.write('grid_crash_'+name+'_results.csv',r)
    print('COMPLETE',name,len(r),'PNL',max(x['pnl_error'] for x in r),'EVENT',max(x['event_error'] for x in r),flush=True)
'''
(R/'grid_crash_replay.py').write_text(s,encoding='utf8')
print('BUILD_PASS',flush=True)

