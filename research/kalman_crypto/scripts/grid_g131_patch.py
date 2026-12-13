from pathlib import Path
import os
R=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
p=R/'grid_g131.py';s=p.read_text(encoding='utf-8-sig')
a="        from collections import defaultdict\n        d=defaultdict(float)"
assert s.count(a)==1
s=s.replace(a,"        d=defaultdict(float)")
a="with (R/'grid_g131_events_full450_strict_target120.csv').open() as fp:"
assert s.count(a)==1
s=s.replace(a,"with (R/'grid_g125_events_full450_strict_target120.csv').open() as fp:")
p.write_text(s,encoding='utf8')
# Fix the builder as well so the patch is reproducible.
p=R/'grid_g131_build.py';s=p.read_text(encoding='utf-8-sig')
s=s.replace("        from collections import defaultdict\n        d=defaultdict(float)","        d=defaultdict(float)")
a="s=s.replace('grid_g125_events_','grid_g131_events_').replace('grid_g125_{period}','grid_g131_{period}')"
assert s.count(a)==1
s=s.replace(a,a+"\ns=s.replace(\"with (R/'grid_g131_events_full450_strict_target120.csv').open() as fp:\",\"with (R/'grid_g125_events_full450_strict_target120.csv').open() as fp:\")")
p.write_text(s,encoding='utf8')
print('PATCH_PASS',flush=True)

