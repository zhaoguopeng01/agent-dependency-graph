"""Only artificial exercise plus read-only checks of supplier, clock and upstream integrity."""
from pathlib import Path
import sys,subprocess,random
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
from experiment_s import *
from state_s import *
import writer_s as w
from independent_state import desk,claim
def exercise():
    hist={};h=g={};tests=[]
    for i in range(1,7):
        z=desk(i,hist)
        demo=dict(changes=[claim('test',ref=str(i)+'0001:1',text='lab value '+str(i))])
        allaccess={k:None for k in z.db}
        assert set(z.new).isdisjoint(z.old)
        packets=[]
        for m,old in [('G',g),('H',h)]:
            rec,meta,net=resolver(z,m,json.loads(fmt(old)),demo,allaccess)
            op,pick=evidence_packet(z,rec,meta,net)
            assert tokens(op)<=OPEN and 'Data '+str(i)+'-1' in op
            packets.append(op)
            cases=Session(z,op,dict(notes=''))
            assert cases.step(dict(submit=False,edits=[],ops=['READ *','FIND sample','HISTORY *']),TOTAL)=='next'
            assert 'Data 1-1' in cases.make(TOTAL)
            base=dict(file='record.md',mode='set',before='',text='Test '+str(i)+'0001')
            assert cases.step(dict(submit=False,edits=[base],ops=['DRAFT']),TOTAL)=='next'
            assert cases.step(dict(submit=True,edits=[dict(base,mode='replace',before='Test',text='Lab')],ops=[]),TOTAL)=='submitted'
            assert cases.draft=={'record.md':'Lab '+str(i)+'0001'}
            bind(net,rec,z,cases.draft)
            if m=='G':g=rec
            else:h=rec
        assert packets[0]==packets[1] and h['table']==g['table']
        hist[tag(i)]=cases.draft
        tests.append(dict(t=i,file_hash=fp(cases.draft),packet=fp(packets[0]),count=tokens(op)))
    v='nº é 1\n开→\n'*500
    original=v;whole=''
    while v:
        piece,v=w.get_page(v,93);assert piece and tokens(piece)<=93
        whole+=piece
    assert original==whole
    q=desk(1);s=Session(q,'synthetic',dict(notes=''))
    class Refusal:
        def can(self,q):return False
        left=9
    assert s.run(Refusal())==('insufficient_for_next',{})
    assert s.step(dict(submit=True,edits=[],ops=[]),12000)=='missing'
    # Redirection/path syntax is never interpreted as a filesystem operation.
    assert '无通报' in q.s.run(['READ ../../other'])
    return tests
def main(record):
    assert __debug__
    runs=[P/'qa/test_library.py',P/'qa/independent_state.py',P/'preflight.py',P/'split.py',G/'G4_rc8_环境补查_v1/verify.py']
    seen={}
    for f in runs:
        cmd=[sys.executable,'-B',str(f)]
        if f.name=='verify.py':cmd.append('--fast')
        a=subprocess.run(cmd,capture_output=True,text=True)
        if a.returncode:raise RuntimeError((f,a.stdout[-400:],a.stderr[-700:]))
        seen[f.name]=pin(f)
    check(P/'qa/preflight.json',dict(model=tr.identity(),probe=read(P/'qa/probe/usage.json'),tests=exercise(),files=seen),record)
    print('PASS - synthetic workbench, clock, supplier, materials, state, tools')
if __name__=='__main__':main(sys.argv[1:]==['record'])
