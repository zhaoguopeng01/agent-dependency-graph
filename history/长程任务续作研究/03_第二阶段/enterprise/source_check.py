"""Local consistency checks for the written, post hoc source review. These are NOT new scores."""
from independent import D,A,read,save,f
from mechanism import base,counter
import re,sqlite3,hashlib
CHECK={
    411:(93847,{59:'30%',95:'<0.1%'}),
    415:(239103,{57:'num_beams'}),
    417:(212115,{38:'Sigstore/cosign'}),
    422:(337558,{51:'Legal Hold',135:'requester identity',136:'export job id'}),
    424:(314704,{47:'128'}),
    425:(82906,{59:'integrity_ref',149:'sha256-only'}),
    426:(328309,{77:'0.3%',78:'3%',79:'4%',109:'30%',110:'50%'}),
    427:(464069,{53:'PO_LINE_UUID'}),
    428:(499198,{97:'250k'}),
    430:(297517,{87:'select regions'}),
    431:(511062,{44:'configured to auto-advance'}),
    440:(22076,{21:'Customer-Sensitive Metadata',26:'TLS 1.2'}),
    441:(457575,{28:'N-1',163:'#eng-releases'}),
    444:(468939,{50:'Suite A'}),
    445:(43922,{2:'minimum SLOs',44:'-15% absolute'})
}
def sha(s):return hashlib.sha256(s.encode()).hexdigest()
def check():
    db=sqlite3.connect((D/'assets/office.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True)
    plan=read('allocation.json')['tasks']
    data=read('analysis/results.json')
    rows={(r['id'],r['arm']):r for r in read('analysis/items.json')+read('reminder/items.json')}
    notes={}
    for n,(idx,test) in CHECK.items():
        k=f'qst_{n:04d}'
        t=plan[k];assert idx in t['packet']
        txt=db.execute('select raw from docs where id=?',(idx,)).fetchone()[0].replace('\\n','\n').replace('\r\n','\n').replace('\r','\n')
        assert txt in read(base(k,'evidence')/'turn-001/request.json')['messages'][0]['content']
        lines=txt.split('\n')
        for ln,stmt in test.items():assert stmt in lines[ln-1],(n,idx,ln)
        notes[k]=dict(record=f(idx),displayed_content_sha256=sha(txt),line_hashes={str(ln):sha(lines[ln-1]) for ln in test})
    examples={417:('v1.8','cosign'),426:('0.3','4%'),430:('add-on',),440:('TLS 1.2',),441:('#eng-releases',),445:('READY_FOR_PROD',)}
    screened=sorted(k for g in ('update','process')for k in data[g]['stable_candidates'])
    assert screened==sorted(f'qst_{n:04d}'for n in examples)
    for n,markers in examples.items():
        k=f'qst_{n:04d}';i=CHECK[n][0];regs=notes[k];regs['views']={}
        for a in ('full','repeat','evidence','reminder'):
            d=base(k,a)
            z=read(d/'final.json');msg=read(d/f"turn-{z['turns']:03d}"/'request.json')['messages'][0]['content']
            views=set().union(*(tr['seen']for tr in z['trace']))
            answer=z['answer']['memo']+'\n'+z['answer']['action']
            regs['views'][a]=dict(returns=len(views),search_batches=len(z['trace']),markers=list(markers),
                   marker_in_final=[x.casefold() in msg.casefold() for x in markers],
                   marker_in_answer=[x.casefold() in answer.casefold() for x in markers],
                   strict=rows[k,a]['ok'])
            if a in ('full','repeat'):
                assert f(i) not in views and f(i)in rows[k,a]['new_absent']
                assert not all(regs['views'][a]['marker_in_answer'])
            if a=='evidence':assert all(regs['views'][a]['marker_in_answer'])
    for a in ('full','evidence'):
        assert '0.1%' in read(base('qst_0411',a)/'action.json')['action']
        for j in (0,1):
            v=read(counter('qst_0411',a,j)/'review.json')
            assert '0.1%' in v['reason'] and v['errors']and v['failed']==[4]
    assert 'no concurrent high-risk' in db.execute('select raw from docs where id=129205').fetchone()[0].lower()
    assert any('F129205' in tr['seen'] for tr in read(base('qst_0441','full')/'final.json')['trace'])
    assert 'F129205'not in rows['qst_0441','full']['new_absent']
    assert 'F129205'in rows['qst_0441','repeat']['new_absent']
    assert all(rows['qst_0417',a]['exposed']==n for a,n in [('full',37),('repeat',66)])
    db.close()
    save('analysis/source_checks.json',notes)
    print('Source checks passed',len(notes),'cases,',len(examples),'screened cases')
if __name__=='__main__':check()
