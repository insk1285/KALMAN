from pathlib import Path
import os
r=Path(os.environ.get('KALMAN_CRYPTO_WORKDIR', str(Path(__file__).resolve().parent)))
p=r/'grid_g101.py';s=p.read_text(encoding='utf-8-sig')
a="                if i not in b.held:\n                    e.update(closed=1,exit=t.isoformat(),hours=(t-bt).total_seconds()/3600);del opened[c,i]"
b="                assert e['sold_units']<=e['units']\n                if e['sold_units']==e['units']:\n                    assert i not in b.held\n                    e.update(closed=1,exit=t.isoformat(),hours=(t-bt).total_seconds()/3600);del opened[c,i]"
assert s.count(a)==1
s=s.replace(a,b)
# Exercise two sales of the same original order within one candle.
a="    print('PARTIAL_ACCOUNTING_TEST_PASS',flush=True)"
b="""    b=Book(100000.,t);i=max(b.idle);p,s=b.idle[i]
    b.bar(t,s,p*.98,1e6,{i:2},.001,.0015,.0001,100000.,100000.,'partial72')
    d,_=b.bar(t+3*DAY,s*1.01,p*.95,1e6,{},.001,.0015,.0001,p*.95,p*.95,'partial72')
    assert len(b.sale_log)==2 and b.units==0 and abs(b.real-(d-12012.))<1e-5
    assert sum(z[2] for z in b.sale_log)==2
    print('PARTIAL_ACCOUNTING_TEST_PASS',flush=True)"""
assert s.count(a)==1
p.write_text(s.replace(a,b),encoding='utf8')
print('PATCH_PASS',flush=True)

