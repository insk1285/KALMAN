"""Test fallback on dedicated copies; never corrupt the operational checkpoint."""
import shutil,json,csv
import grid_g112 as q
R=q.R;m=q.model()
original=q.p.Paper.load(q.PRIMARY,m);backup=q.p.Paper.load(q.BACKUP,m)
test_primary=R/'grid_g112_test_primary.json';test_backup=R/'grid_g112_test_backup.json'
shutil.copyfile(q.BACKUP,test_backup);test_primary.write_text('{"payload":{}}',encoding='utf8')
q.PRIMARY=test_primary;q.BACKUP=test_backup
a,source=q.restore(m)
assert source=='verified_backup' and a.summary()==backup.summary() and a.ledger==backup.ledger
assert q.p.Paper.load(test_primary,m).summary()==backup.summary()
assert q.restore(m)[1]=='primary'
result=dict(fallback_pass=True,source=source,restored_last=a.last.isoformat(),restored_held=a.summary()['held_units'],restored_ledger=a.summary()['ledger_n'],original_last=original.last.isoformat(),test_copies_only=True)
q.p.atomic(R/'grid_g112_fallback_test.json',result)
print('FALLBACK_PASS',json.dumps(result),flush=True)

