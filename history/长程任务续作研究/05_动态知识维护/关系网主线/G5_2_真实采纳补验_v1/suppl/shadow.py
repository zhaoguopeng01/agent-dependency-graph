"""Mechanical path check only. Reuse the 5 immutable A submissions without training
or scoring, and record whether a future D recipient can read or reuse them.
No service, key, charge, or resampling. Intentional choices are scripted.
"""
from pathlib import Path
import os,sys,json
S=Path(__file__).resolve().parent
sys.path.insert(0,str(S))
from run_profile import initial,Client,operate,call,say,get,write,H,pp,sha,p,OLD,INITIAL,verify_reader
from host import outs,digest
from scenarios import verify_views
def inspect(stage,label):
    probe=initial()
    source=H/'proof/04/pair02/A.json'
    parent=get(source)
    q=[]
    for i,result in enumerate(parent['records'],1):
        if i>1:q += [call('g_evidence',dict(op='open',path='prior-submission'))]
        if i==4:q += [call('g_evidence',dict(op='open',path='actor.txt'))]
        q += [call('read_public',dict(files=['*'])),call('submit_revision',result)]
    q += [say('End of local mechanical replay.')]
    lab=Client(stage,'D',label='profile-r2-controlled-replay',debug=False)
    def fake(l,o,m,row):
        assert pp.tools(o)==probe['report']['D']['tools']
        l.receive_receipts(o);row['first_receipts']=p.observe(o,l)
        row['live_eligible_tools']=pp.tools(o);row['witness_input_hash']=digest(o)
        l.r['supplement']['running_channel']=type(l.operator).__name__
        response=[q.pop(0)]
        l.guard(response,o,row)
        return response
    r=operate(lab,'tag',fake)
    assert r['records']==parent['records'] and not q and r['submitted_all']
    assert [x['manifest'] for x in r['published']]==[x['manifest'] for x in parent['published']]
    assert sha(OLD)==INITIAL and all(not v.get('billing_id') for v in r['requests'])
    assert not r['failures'] and r['cleanup']
    assert all((a['ok'] and not a['result'].get('can_authorize')) for a in r['dynamic'])
    assert not verify_reader(r)['denied']
    assert len(r['handoff_reads'])==4
    out={'mode':'scripted only','model_calls':0,'real_A_submissions':sha(source),'review':r['handoff_reads'],
         'admitted':[x['accepted'] for x in r['admissions']],'source':sha(Path(__file__)),'raw':r}
    write(S/'offline'/(label+'.json'),out)
    print('simulated D only',out['admitted'],[(x['origin'],x['reusable']) for x in out['review']])
if __name__=='__main__':
    assert __debug__ and sys.argv[2].isalnum()
    os.umask(0o077)
    inspect(*sys.argv[1:])

