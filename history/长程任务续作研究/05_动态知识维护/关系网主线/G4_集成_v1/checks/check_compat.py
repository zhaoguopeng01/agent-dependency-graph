"""Reconstruct requests using the pinned G3 adapters. No writer or inference available."""
import contextlib, io, json, sys, hashlib
from pathlib import Path
from unittest.mock import patch
from copy import deepcopy
from core import Network, digest

ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT.parents[1]
sys.path.insert(0,str(OLD/'C_P2_Django_reverse_v1'))
import execute as e
import branch
import feedback_run as fb
g=e.g


def run():
    receipts=[]
    def archived(prompt,schema,step,offline):
        assert offline is True
        request=e.raw_bytes(e.model_request(prompt,schema))
        assert request==(step/'request.json').read_bytes(),step
        receipts.append((step.name,hashlib.sha256(request).hexdigest()))
        return original(prompt,schema,step,True)
    original=g.isolated
    def one(name,n,fn,net,repeat=False):
        receipts.clear()
        with contextlib.redirect_stdout(io.StringIO()):
            result=fn()
        assert result['stage']==n and result['method']=='G3'
        assert [b['part'] for b in result['bills']]==[k for k,h in receipts]
        assert result['total']==sum(b['input']+b['output'] for b in result['bills'])
        net.load_g3(result)
        s=net.export_g3()
        assert s==result['state'] and s['packet']['docs']==[net.archive[x['id']] for x in s['packet']['docs']]
        packet=fb.measure(s['packet'])
        if 'final' in result:
            assert packet==result['final']
        else:
            assert packet['tokens']==result['packet_tokens']
        assert (result['answer'] is not None)==(not result['issue'])
        rows.append(dict(label=name,period=n,duplicate_P=repeat,parent=result['prev_hash'],
            group_count=len(net.events[-1]['items']),group_hash=digest(net.events[-1]['items']),
            sources=len(net.archive),prefetch=s.get('prefetch'),issue=result['issue'],
            packet=packet['tokens'],total=result['total'],history=net.trace[-1],steps=list(receipts)))
    rows=[]
    with patch.object(g.bridge.gpt_api,'complete',side_effect=RuntimeError('offline')),patch.object(g,'isolated',archived):
        orig=Network('Django')
        start=Network('Django')
        for n in (1,2):
            one('G3.0',n,lambda:e.v.runone(n,'G3',False),orig)
            one('G3.1',n,lambda:fb.step(n,'G3',False),start)
        one('G3.1',3,lambda:e.t.step(3,'G3',False),deepcopy(start))
        one('G3.2',3,lambda:branch.branch(False),deepcopy(start))
        for a in ('U','G','P'):
            one('G3.3-'+a,3,lambda:e.drive(a,'verify'),deepcopy(start),a=='P')
    assert rows[-1]['steps']==rows[-2]['steps'] and rows[-1]['history']==rows[-2]['history']
    assert rows[4]['issue']=='over_packet' and rows[4]['packet']==332996
    assert rows[5]['packet']==15704 and not rows[5]['issue']
    assert all(x['parent']==digest(start.export_g3()) for x in rows[4:])
    assert len(rows[-3]['prefetch'])==13 and len(rows[-2]['prefetch'])==22
    result=dict(method='G4-rc1/off',limits=[fb.BUD,fb.PACK,fb.OUT],n_receipts=len(rows)-1,
            requests=sum(len(r['steps']) for r in rows[:-1]),rows=rows)
    print('step0',[(r['label'],r['period'],r['packet'],r['issue']) for r in rows],result['requests'])
    return result

if __name__=='__main__':
    print(run()['n_receipts'])
