"""Synthetic pagination, partial status and recovery. No live models."""
from pathlib import Path
import sys
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
from paged_s import *
from independent_state import desk,claim
def test(save):
    opts={'seed_volume':16384,'reserve':42000}
    class Fixture:
        def __init__(self,forced=''):self.i=0;self.left=TOTAL;self.error=forced
        def can(self,q):return tokens(q)+400<self.left
        def query(self,role,q,schema,k):
            assert role=='extract' and schema==PAGED
            assert ('previous-0' in q)==(self.i>0)
            if self.error=='over' and self.i==1:return None,'over_output'
            x=[claim('previous-'+str(10*self.i+j),text='observation '+str(j),ref='20001:1') for j in range(10)]
            self.i+=1
            if self.error=='reserve':self.left=43000
            return dict(changes=x,more=self.i<3),''
    z=desk(2,{'T1':{'record.md':'A lab memo'}})
    assert span(2,z.history)==[] and span(3,{'T1':{'record.md':'old'},'T2':{}})==[2]
    a=evidence(z,{},opts)
    ans,status,pages,partial=paginate(z,{},Fixture(),opts,a)
    assert len(ans['changes'])==30 and len(pages)==3 and not partial and not status
    for m in ['H','G']:
        state,report,g=resolver(z,m,{},ans,a['current']|a['older'])
        assert not report['suspect'] and len(state['table'])==30
        seed,chosen=evidence_packet(z,state,report,g)
        assert tokens(seed)<=OPEN and '20001' in seed
    a1,e1,p1,b1=paginate(z,{},Fixture('reserve'),opts,a)
    assert b1 and not e1 and len(p1)==1 and len(a1['changes'])==10
    a2,e2,p2,b2=paginate(z,{},Fixture('over'),opts,a)
    assert b2 and e2=='over_output' and not a2['changes']
    from writer_s import apply_edits
    u={'record.md':'old'}
    for action,word in [('set','new'),('append',' more')]:
        u,e=apply_edits(u,[dict(file='record.md',before='',mode=action,text=word)])
    assert u=={'record.md':'new more'} and not e
    # An official failed round may make only committed files and the as-of archive available.
    for arm in ARMS:
        hist=history(3,arm)
        assert not hist['T2'] and recent(hist)[0]=='T1'
        docs,added,through=sources(2)
        picture,scope,gap=cover(3,docs,[],through,hist,'Lab')
        assert gap==added and not picture.new and scope.new==added
        assert set(scope.db)=={d['id'] for d in docs}
    # pressure test of a dense ledger combined with an older workfile
    stress=desk(2,{'T1':{'record.md':'memo\\n'*1500}})
    provisional=[claim("Key"+str(i),text='sample '*88,ref='20001:1') for i in range(190)]
    st,review,ng=resolver(stress,'G',{},dict(changes=provisional),{'20001':None})
    op,pick=evidence_packet(stress,st,review,ng)
    assert '记录未附全' in op and '20001' in pick and tokens(op)<=OPEN
    result=dict(fixture='non-scored',multi=pages,reserve='marked incomplete',overflow='retained failure',
                drafts='incremental',gap='original identifiers and actual last submission',
                stress_tokens=tokens(op),stress_pick=pick,upstream=pin(P/'conditions/B1.lock.json'))
    check(P/'qa/pagination.json',result,save)
    print('pagination checks OK',tokens(op))
if __name__=='__main__':test(sys.argv[1:]==['record'])

