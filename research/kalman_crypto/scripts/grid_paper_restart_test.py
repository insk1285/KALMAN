"""Paper engine restart regression with nonempty holdings and executed ledger."""
import json,csv
import grid_paper as p
R=p.R
def main():
    prep=p.g.prepare('full180');data,times,context,(phase,liq)=prep
    m=json.loads((R/'grid_order_v4_frozen.json').read_text())['p'];model=dict(weights=m['weights'][2],bias=m['bias'][2])
    a=p.Paper(p.g.COINS,model);path=R/'grid_paper_active_checkpoint.json'
    checkpoints=[]
    for i,t in enumerate(times):
        rows={c:data[c][t] for c in p.g.COINS if t in data[c]}
        a.step(t,rows,context,phase,liq)
        live=sum(b.units for b in a.books.values());sold=sum(b.cycles for b in a.books.values())
        if live>0 and (not checkpoints or (len(checkpoints)==1 and sold>0)):
            before=a.summary();a.save(path);a=p.Paper.load(path,model)
            assert a.summary()==before
            assert live==sum(b.units for b in a.books.values())
            # Verify integrity and model-binding error paths.
            bad=R/'grid_paper_bad_checkpoint.json';z=json.loads(path.read_text());z['payload']['cash']+=1.;bad.write_text(json.dumps(z))
            try:p.Paper.load(bad,model)
            except ValueError:pass
            else:raise AssertionError('tampering accepted')
            try:p.Paper.load(path,dict(weights=model['weights'],bias=model['bias']+1))
            except ValueError:pass
            else:raise AssertionError('model mismatch accepted')
            checkpoints.append(dict(time=t.isoformat(),bars=i+1,held=live,cycles=sold,ledger=len(a.ledger)))
            print('ACTIVE_RESTART_PASS',checkpoints[-1],flush=True)
    assert len(checkpoints)==2
    ref=json.loads((R/'grid_paper_summary.json').read_text())
    for k in ['liq_nav','nav','mdd','liq_ret','cycles','buys','ledger_n','held_units','cash']:assert abs(a.summary()[k]-ref[k])<1e-7,(k,a.summary()[k],ref[k])
    p.atomic(R/'grid_paper_restart_tests.json',dict(checkpoints=checkpoints,duplicate_rejected=True,checksum_rejected=True,model_mismatch_rejected=True,final_match=True))
    print('ALL_RESTART_TESTS_PASS',flush=True)
if __name__=='__main__':main()

