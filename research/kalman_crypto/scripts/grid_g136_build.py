"""Extend separate paper comparison to a 12% target. Preserve previous states."""
from pathlib import Path
import os
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
s=(R/'grid_g130_paper.py').read_text(encoding='utf-8-sig')
assert s.count("gap={'target60':.06,'target80':.08}[rule]")==1
s=s.replace("gap={'target60':.06,'target80':.08}[rule]","gap={'target60':.06,'target80':.08,'target120':.12}[rule]")
assert s.count("for rule in ['target60','target80']:")==1
s=s.replace("for rule in ['target60','target80']:","for rule in ['target120']:")
s=s.replace('grid_g130_{rule}_checkpoint.json','grid_g136_{rule}_checkpoint.json').replace('grid_g130_comparison.json','grid_g136_target120_summary.json')
(R/'grid_g136_paper.py').write_text(s,encoding='utf8')
s=(R/'grid_g130_regression.py').read_text(encoding='utf-8-sig')
s=s.replace('import grid_g130_paper as p','import grid_g136_paper as p').replace("for rule in ['target60','target80']:","for rule in ['target120']:").replace("(.06 if rule=='target60' else .08)",".12").replace('grid_g130_{rule}_regression_checkpoint.json','grid_g136_{rule}_regression_checkpoint.json').replace('grid_g130_regression.json','grid_g136_regression.json')
(R/'grid_g136_regression.py').write_text(s,encoding='utf8')
print('BUILD_136_PASS',flush=True)

