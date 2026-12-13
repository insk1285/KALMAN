from pathlib import Path
import os
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
s=(R/'grid_crash_replay.py').read_text(encoding='utf-8-sig')
old="            info=ctx.at(t,c,context)\n            for i,(bid,ask) in b.idle.items():"
assert s.count(old)==1
s=s.replace(old,"            info=ctx.at(t,c,context)\n            if rule=='systemic_only' and not systemic:continue\n            for i,(bid,ask) in b.idle.items():")
old="                if rule!='prob12':\n                    if info is None:m=1"
assert s.count(old)==1
s=s.replace(old,"                if rule not in ('prob12','systemic_only'):\n                    if info is None:m=1\n                    elif rule=='non_systemic_size' and not systemic:m=1")
s=s.replace("f'grid_crash_events_", "f'grid_crash_inverse_events_").replace("f'grid_crash_{period}", "f'grid_crash_inverse_{period}")
s=s[:s.index("if __name__=='__main__':")]+'''if __name__=='__main__':
    tests();ctx.tests()
    tasks=[(p,6,profile,['systemic_only','non_systemic_size']) for p in ['full450','full180','expanded90'] for profile in ['base','strict']]
    print('TASKS inverse',sum(len(t[-1]) for t in tasks),flush=True)
    with ProcessPoolExecutor(max_workers=4) as ex:r=[x for a in ex.map(worker,tasks) for x in a]
    g.write('grid_crash_inverse_results.csv',r)
    print('COMPLETE inverse',len(r),'PNL',max(x['pnl_error'] for x in r),'EVENT',max(x['event_error'] for x in r),flush=True)
'''
(R/'grid_crash_inverse.py').write_text(s,encoding='utf8')
print('BUILT_INVERSE',flush=True)

