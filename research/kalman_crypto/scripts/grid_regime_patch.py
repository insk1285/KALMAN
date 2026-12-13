import os
from pathlib import Path
d=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
p=d/'grid_regime.py';s=p.read_text(encoding='utf-8-sig')
assert s.count('self.policy=policy')==1
s=s.replace('self.policy=policy','self.anchor_policy=policy').replace("self.policy=='fixed'","self.anchor_policy=='fixed'").replace("self.policy=='up'","self.anchor_policy=='up'").replace("self.policy=='both'","self.anchor_policy=='both'")
s=s.replace('mu=st.mean(w);sd=st.pstdev(w);','mu=sum(w)/len(w);sd=math.sqrt(sum((u-mu)**2 for u in w)/len(w));')
s=s.replace('def align_rows(rows,hour):\n    times=[x[0]+timedelta(hours=1) for x in hour];ff=features(hour)','def align_rows(rows,hour,pre=None):\n    times,ff=pre if pre is not None else ([x[0]+timedelta(hours=1) for x in hour],features(hour))')
s=s.replace("return [(p,align_rows(rows,old if older else hour),older) for p,rows,older in g.prepare(coin) if p in ALL_SEEN]","cache={True:([x[0]+timedelta(hours=1) for x in old],features(old)),False:([x[0]+timedelta(hours=1) for x in hour],features(hour))}\n        return [(p,align_rows(rows,old if older else hour,cache[older]),older) for p,rows,older in g.prepare(coin) if p in ALL_SEEN]")
s=s.replace("print('TESTS_PASS',flush=True)","fixed=RegimeBook(100000,t,MAP['fixed160_b6_none'],False)\n    fixed.reset(t+timedelta(days=2),110000)\n    assert fixed.anchor==100000 and fixed.resets==0 and fixed.policy=='near'\n    up=RegimeBook(100000,t,MAP['up160_b6_none'],False)\n    up.reset(t+timedelta(days=1),90000);assert up.resets==0\n    up.reset(t+timedelta(days=2),103000);assert up.resets==1 and up.anchor==103000\n    book.reset(t+timedelta(days=2),95000);assert book.resets==2 and book.anchor==95000\n    print('TESTS_PASS_FIXED_UP_BOTH',flush=True)")
s=s.replace('grid_regime_frozen.json','grid_regime_v2_frozen.json').replace('grid_regime_unseen_results.csv','grid_regime_v2_unseen_results.csv').replace('grid_regime_seen_results.csv','grid_regime_v2_seen_results.csv').replace("f'regime_","f'regime_v2_")
assert 'anchor_policy' in s and 'cache[older]' in s
(d/'grid_regime_v2.py').write_text(s,encoding='utf-8')
p=d/'grid_regime_portfolio.py';s=p.read_text(encoding='utf-8-sig').replace('import grid_regime as rg','import grid_regime_v2 as rg').replace('grid_regime_portfolio_results.csv','grid_regime_v2_portfolio_results.csv')
(d/'grid_regime_v2_portfolio.py').write_text(s,encoding='utf-8')
(d/'grid_regime_invalidated.txt').write_text('Initial grid_regime.py and grid_regime_portfolio.py output invalid for anchor-policy comparison: PairBook.policy overwrote RegimeBook.policy. Corrected in grid_regime_v2.py using anchor_policy. Do not promote initial results.',encoding='utf-8')
print('PATCHED_AND_ARCHIVED',flush=True)

