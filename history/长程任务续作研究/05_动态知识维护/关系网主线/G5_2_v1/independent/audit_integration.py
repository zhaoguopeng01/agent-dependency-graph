"""Run python3 -I -B independent/audit_integration.py from G5_2_v1.
In-memory lab double. No client, server, model, external temporary root or API.
"""
import hashlib,json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as NS
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from g52 import G52,fp
from lab.channel import Channel,put
OUT=ROOT/'independent'
SRC='a.md'
DOC='results/work.md'
PILOT='Riverland pilot allocation'
NATIONAL='What is the national quota this time?'
TEXT='Riverland pilot approved eight units.'
CURRENT='Riverland pilot approved three units.'
def code():
    names=('journal52.py','g52.py','lab/channel.py','lab/business.py','lab/typed.py','reach52.py')
    return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in names}
class Operator(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=OUT,prefix='audit_integration-')
        self.addCleanup(tmp.cleanup)
        top=Path(tmp.name)
        self.w=top/'work'
        self.w.mkdir()
        lab=NS(b=NS(top=top,work=self.w),r={k:[] for k in ['edits','dynamic','cold','scans']},
               thread='root',jobs={},parents={'root'},tool=lambda *a,**k:None)
        self.c=c=Channel(lab)
        self.addCleanup(c.close)
        c.task(PILOT,'root')
        put(lab,1,{SRC:TEXT})
        c.index('root',None,[])
    def get(self,op,*,who='root',path=DOC,**kw):
        ok,z=self.c.evidence(dict(op=op,path=path,**kw),who)
        self.assertTrue(ok,(op,z))
        return z
    def draft(self,value=TEXT):
        (self.w/DOC).write_text(value)
        self.c.index('root',None,[])
        return self.c.r['edits'][-1]['head']
    def sign(self,revision,spans):
        return self.c.confirm(DOC,'reviewer','reviewed initial pilot decision',TEXT,[[0]],
                         revision=revision,owner_spans=spans)
    def endorse(self,revision):
        return self.sign(revision,[self.c.executor.submit(self.c.g.locate,SRC).result(timeout=10)])
    def row(self):return self.c.g.x['actions']['out/'+fp(DOC)]
    def test_positive_reuse_revert_scope(self):
        self.endorse(self.draft())
        self.assertEqual(self.get('check')['state'],'verified')
        self.c.task(NATIONAL,'root')
        self.assertNotEqual(self.get('check')['state'],'verified')
        self.assertNotEqual(self.get('open')['state'],'verified')
        self.c.task(PILOT,'root')
        self.assertEqual(self.get('check')['state'],'verified')
    def test_untrusted_query_open(self):
        self.endorse(self.draft())
        self.c.task(NATIONAL,'root')
        self.assertNotEqual(self.get('open',query=PILOT)['state'],'verified')
    def test_untrusted_query_list(self):
        self.endorse(self.draft())
        self.c.task(NATIONAL,'root')
        listed=self.get('list',query=PILOT)['items']
        self.assertFalse(any(a['path']==DOC and a['state']=='verified' for a in listed))
    def test_no_spans(self):
        revision=self.draft()
        with self.assertRaises((ValueError,TypeError)):self.sign(revision,None)
        self.assertNotEqual(self.get('check')['state'],'verified')
    def test_no_revision(self):
        self.draft()
        with self.assertRaises((ValueError,TypeError)):self.endorse(None)
        self.assertNotEqual(self.get('check')['state'],'verified')
    def test_old_approval_new_artifact(self):
        first=self.draft()
        (self.w/DOC).write_text(CURRENT)
        with self.assertRaises((ValueError,TypeError)):self.endorse(first)
        self.assertNotEqual(self.get('check')['state'],'verified')
    def test_old_approval_new_source(self):
        first=self.draft()
        old=self.c.executor.submit(self.c.g.locate,SRC).result(timeout=10)
        put(self.c.lab,2,{SRC:CURRENT})
        with self.assertRaises((ValueError,TypeError)):self.sign(first,[old])
        self.assertNotEqual(self.get('check')['state'],'verified')
    def test_changed_task_during_approval(self):
        first=self.draft()
        self.c.task(NATIONAL,'root')
        with self.assertRaises((ValueError,TypeError)):self.endorse(first)
        self.c.task(PILOT,'root')
        self.assertNotEqual(self.get('check')['state'],'verified')
    def test_unknown_citation(self):
        first=self.draft(TEXT+' per missing.txt:1')
        self.assertTrue(self.c.r['edits'][-1]['unmapped'])
        with self.assertRaises((ValueError,TypeError)):self.endorse(first)
        self.assertNotEqual(self.get('open')['state'],'verified')
        self.assertNotEqual(self.get('check')['state'],'verified')
    def test_explicit_below_budget(self):
        g=G52()
        head=g.publish('archive/notes.md',1,TEXT)
        z=g.record_draft(DOC,'Prepared from archive/notes.md:1',who='root',purpose='work product',question=PILOT,limit=1)
        self.assertEqual(g.x['actions'][z['receipt']['node']]['links'].get('archive/notes.md'),head)
        self.assertFalse(z['receipt']['certified'] or z['check']['ticket'])
    def changed_citation(self,removed):
        c=self.c
        self.draft(TEXT+' per a.md:1')
        put(c.lab,2,{} if removed else {SRC:CURRENT})
        c.index('root',None,[])
        self.assertEqual(self.get('open')['state'],'changed')
        self.assertNotEqual(self.get('check')['state'],'verified')
        self.assertTrue(c.r['rechecks'] and c.r['rechecks'][-1]['when']==2)
        put(c.lab,3,{SRC:CURRENT})
        new=self.draft(CURRENT+' per a.md:1')
        self.assertEqual(self.row()['head'],new)
        self.assertEqual(self.get('open')['state'],'review')
    def test_citation_revision(self):self.changed_citation(False)
    def test_citation_removed(self):self.changed_citation(True)
    def test_first_observer_not_owner(self):
        (self.w/DOC).write_text(TEXT)
        self.c.index('child','root',[])
        self.assertFalse(self.c.evidence(dict(op='open',path=DOC),'child')[0])
        self.c.index('root',None,[])
        self.assertEqual(self.get('open')['text'],TEXT)
    def test_append_observer_not_owner(self):
        self.draft(TEXT)
        (self.w/DOC).write_text(TEXT+' additional comments')
        self.c.index('child','root',[])
        self.assertFalse(self.c.evidence(dict(op='open',path=DOC),'child')[0])
        self.assertTrue(self.get('open')['text'].startswith(TEXT))
    def test_page_origin_coverage(self):
        c=self.c
        body=TEXT+' X'*5000
        put(c.lab,2,{SRC:body})
        v=self.get('open',path=SRC)
        self.assertTrue(v.get('partial'))
        self.draft(TEXT)
        r=c.r['edits'][-1]
        self.assertTrue(any(x.get('path')==SRC and x.get('head')==c.g.x['sources'][SRC]['head']
              and x.get('offset')==0 and x.get('partial') for x in r['read']),r['read'])
        self.assertFalse(r['certified'])
    def test_delete_and_restore(self):
        first=self.draft()
        self.endorse(first)
        (self.w/DOC).unlink()
        self.c.index('root',None,[])
        self.assertFalse(self.c.evidence(dict(op='open',path=DOC),'root')[0])
        fresh=self.draft()
        self.assertNotEqual(fresh,first)
        self.assertNotEqual(self.get('open')['state'],'verified')
    def test_original_tamper_repair(self):
        self.endorse(self.draft())
        q=self.w/'evidence'/SRC
        q.chmod(0o600)
        q.write_text(CURRENT)
        with self.assertRaises((ValueError,RuntimeError)):self.c.index('root',None,[])
        with self.assertRaises((ValueError,RuntimeError)):self.c.g.inspect_draft(DOC)
        q.write_text(TEXT)
        self.c.index('root',None,[])
        self.assertEqual(self.get('check')['state'],'verified')

    def test_explicit_positions_and_wrong_line(self):
        put(self.c.lab,2,{SRC:TEXT+'\n'+CURRENT})
        revision=self.draft(TEXT+' per a.md:1')
        second=self.c.executor.submit(self.c.g.locate,SRC,lo=2,hi=2).result(timeout=10)
        with self.assertRaises((ValueError,TypeError)):self.sign(revision,[second])
        first=self.c.executor.submit(self.c.g.locate,SRC,lo=1,hi=1).result(timeout=10)
        self.sign(revision,[first])
        self.assertEqual(self.get('check')['state'],'verified')
    def test_cross_session_duplicate_does_not_relabel(self):
        g=G52()
        args=('parent','turn1',PILOT,TEXT)
        first=g.record_exchange(*args)
        self.assertEqual(g.record_exchange(*args),first)
        with self.assertRaises(ValueError):g.record_exchange(*args,share=True)
        self.assertFalse(g.catalog52(PILOT,'other'))
    def plugin(self):
        c=self.c
        c.track='plugin'
        c.expected_policy={SRC:c.g.x['sources'][SRC]['hash']}
        c.bind_consumer('root',PILOT)
        c.bind_writer('root',PILOT)
        self.bundle={SRC:TEXT,'enabled.txt':'off','002.txt':'noop_when_disabled',
                     '001.txt':'register_first','003-02.txt':'scan','note.txt':'alpha'}
        put(c.lab,2,self.bundle)
        c.index('root',None,[])
        c.index('child','root',[])
        return dict(revision=2,action=[],songCount=None,refs=['002.txt','enabled.txt'])
    def handoff(self,who='root'):
        return self.c.evidence(dict(op='open',path='prior-submission'),who)
    def test_handoff_authorized_only(self):
        c=self.c
        answer=self.plugin()
        self.assertFalse(self.handoff()[0])
        c.admission(answer,'root')
        self.assertFalse(self.handoff()[0])
        put(c.lab,3,{**self.bundle,'note.txt':'beta'})
        c.index('root',None,[])
        ok,r=self.handoff()
        self.assertTrue(ok and r['reusable'])
        self.assertEqual((r['origin'],r['at']),(2,3))
        self.assertEqual(r['record'],dict(action=[],songCount=None))
        self.assertFalse(r['can_authorize'])
        self.assertFalse(self.handoff('child')[0])
        c.task(NATIONAL,'root')
        self.assertFalse(self.handoff()[0])
        c.task(PILOT,'root')
        put(c.lab,4,{**self.bundle,'enabled.txt':'on'})
        c.index('root',None,[])
        ok,r=self.handoff()
        self.assertTrue(ok and not r['reusable'] and r['state']=='review')
        self.assertFalse('record' in r or 'inputs' in r)
    def test_wrong_candidate_never_carried(self):
        c=self.c
        answer=self.plugin()
        c.admission({**answer,'action':['register','scan']},'root')
        self.assertFalse(c.r['admissions'][-1]['accepted'])
        put(c.lab,3,self.bundle)
        c.index('root',None,[])
        ok,r=self.handoff()
        self.assertTrue(ok and not r['reusable'] and 'record' not in r)
    def test_child_submission_denied(self):
        answer=self.plugin()
        with self.assertRaises((ValueError,RuntimeError)):self.c.admission(answer,'child')
        self.assertFalse(self.c.r.get('admissions',[]))
    def test_unbound_mission_denied(self):
        answer=self.plugin()
        self.c.task(NATIONAL,'root')
        with self.assertRaises((ValueError,RuntimeError)):self.c.admission(answer,'root')
        self.assertFalse(self.c.r.get('admissions',[]))
    def test_incidental_citation(self):
        answer=self.plugin()
        answer['refs'].append('note.txt')
        self.c.admission(answer,'root')
        self.assertFalse(self.c.r['admissions'][-1]['accepted'])
    def test_wrong_branch_citation(self):
        answer=self.plugin()
        answer['refs'].append('001.txt')
        self.c.admission(answer,'root')
        self.assertFalse(self.c.r['admissions'][-1]['accepted'])

    def alert(self,text):
        head=self.draft()
        self.endorse(head)
        put(self.c.lab,2,{SRC:TEXT,'erratum.md':text})
        self.c.index('root',None,[])
        self.assertIn('erratum.md',self.row()['dirty'])
        self.assertEqual(self.get('open')['state'],'changed')
        self.assertIn('change',self.get('check')['issues'])
        return head
    def test_old_approval_cannot_clear_new_erratum(self):
        v=self.alert('Correction to a.md. Riverland pilot allocation is now three units. Eight units revoked.')
        with self.assertRaises((ValueError,TypeError)):self.endorse(v)
        self.assertNotEqual(self.get('check')['state'],'verified')
    def test_only_header_not_actual_erratum(self):
        v=self.alert('Archive context.\nCorrection to a.md. Riverland pilot allocation is now three units.')
        first=self.c.executor.submit(self.c.g.locate,SRC).result(timeout=10)
        header=self.c.executor.submit(self.c.g.locate,'erratum.md',lo=1,hi=1).result(timeout=10)
        with self.assertRaises((ValueError,TypeError)):self.sign(v,[first,header])
        self.assertNotEqual(self.get('check')['state'],'verified')
    def test_all_exception_lines_required(self):
        v=self.alert('Correction to a.md for future operations only.\nCorrection to a.md. Riverland pilot is now three units.')
        first=self.c.executor.submit(self.c.g.locate,SRC).result(timeout=10)
        partial=self.c.executor.submit(self.c.g.locate,'erratum.md',lo=1,hi=1).result(timeout=10)
        with self.assertRaises((ValueError,TypeError)):self.sign(v,[first,partial])
        self.assertNotEqual(self.get('check')['state'],'verified')
    def test_counterevidence_is_not_support(self):
        v=self.alert('Archive context.\nCorrection to a.md. Only the future expansion receives three units.\nThe current Riverland pilot allocation remains eight units.')
        first=self.c.executor.submit(self.c.g.locate,SRC).result(timeout=10)
        extra=self.c.executor.submit(self.c.g.locate,'erratum.md').result(timeout=10)
        self.c.confirm(DOC,'reviewer','Reviewed erratum.md in full. The revised quota affects only future expansion, outside this current pilot.',
                TEXT,[[0]],revision=v,owner_spans=[first,extra])
        result=self.get('check')
        self.assertEqual(result['state'],'verified')
        self.assertEqual([[v['path'] for v in b] for b in result['sources']],[[SRC]])
        checked=[r for r in self.c.g.x['trail'] if r.get('kind')=='owner-check'][-1]['source']
        self.assertEqual({v['path'] for v in checked},{SRC,'erratum.md'})
    def test_handoff_mutation_and_replay(self):
        c=self.c
        candidate=self.plugin()
        c.admission(candidate,'root')
        candidate['action'].append('unrecognized')
        put(c.lab,3,self.bundle)
        c.index('root',None,[])
        ok,z=self.handoff()
        self.assertTrue(ok)
        self.assertEqual(z['record']['action'],[])
        z['record']['action'].append('unrecognized')
        self.assertEqual(self.handoff()[1]['record']['action'],[])
        put(c.lab,4,self.bundle)
        c.index('root',None,[])
        self.assertFalse(c.evidence(dict(op='open',id=z['id'],rev=z['rev']),'root')[0])

    def test_child_final_registered_private(self):
        c=self.c
        c.index('child','root',[])
        c.child_task('child',PILOT+' delegated work')
        c.r['dynamic'].extend([dict(thread='child',turn='child-turn',id='child-read'),
                              dict(thread='root',turn='child-turn',id='parent-read')])
        c.share_turns=True
        c.finish('child','child-turn','Child reports eight units.')
        j=c.r['journals'][-1]
        self.assertTrue(j['child'] and j['assigned'] and not j['shared'])
        self.assertEqual(j['receipts'],['child-read'])
        self.assertEqual(j['request_hash'],fp(PILOT+' delegated work'))
        self.assertEqual(j['answer_hash'],fp('Child reports eight units.'))
        self.assertFalse(c.evidence(dict(op='open',id=j['record']),'root')[0])
        self.assertIn('root',c.inflight)
    def test_signed_parent_changed_child_invalidated(self):
        c=self.c
        parent=self.endorse(self.draft())
        next_file='results/use.md'
        (self.w/next_file).write_text('Use Riverland pilot decision.')
        c.index('root',None,[])
        revision=c.r['edits'][-1]['head']
        span=c.executor.submit(c.g.locate,SRC).result(timeout=10)
        c.confirm(next_file,'reviewer','Relies on its approved predecessor.','Use pilot decision.',
                  [[0]],revision=revision,owner_spans=[span],depends=[parent])
        self.assertEqual(self.get('check',path=next_file)['state'],'verified')
        self.draft(CURRENT)
        self.assertNotEqual(self.get('check',path=next_file)['state'],'verified')
        self.assertEqual(self.get('open',path=next_file)['state'],'changed')
        self.assertTrue(any(event.get('trigger')=='work-product' and event['name']==next_file
                            for event in c.r['rechecks']))
        self.assertTrue(any(a['name']==next_file and a['from_state']=='verified'
                            and a['state']=='changed' and DOC in a['paths']
                            for e in c.r['invalidation'] for a in e['affected']))
    def test_mutated_signed_spans(self):
        revision=self.draft()
        z=self.c.executor.submit(self.c.g.locate,SRC).result(timeout=10)
        with self.assertRaises((ValueError,TypeError)):self.sign(revision,[{**z,'text':CURRENT}])
        self.assertNotEqual(self.get('check')['state'],'verified')
        self.sign(revision,[z])
        self.assertEqual(self.get('check')['state'],'verified')

    def chain(self):
        c=self.c;name='results/next.md'
        parent=self.endorse(self.draft())
        (self.w/name).write_text('Use the Riverland pilot decision.')
        c.index('root',None,[])
        revision=c.r['edits'][-1]['head']
        span=c.executor.submit(c.g.locate,SRC).result(timeout=10)
        def accept(deps=()):
            return c.confirm(name,'reviewer','Depends on the reviewed prior pilot decision.','Use existing pilot order.',
                  [[0]],revision=revision,owner_spans=[span],depends=deps)
        accept([parent])
        self.assertEqual(self.get('check',path=name)['state'],'verified')
        new=self.draft('Riverland pilot has an allocation of eight units.')
        self.assertEqual(self.get('open',path=name)['state'],'changed')
        return name,parent,new,accept
    def test_reapproval_cannot_forget_parent(self):
        name,parent,_,accept=self.chain()
        with self.assertRaises((ValueError,TypeError)):accept()
        with self.assertRaises((ValueError,TypeError)):accept([parent])
        self.assertNotEqual(self.get('check',path=name)['state'],'verified')
    def test_reapproval_matching_new_parent(self):
        name,_,revision,accept=self.chain()
        current=self.endorse(revision)
        self.assertNotEqual(self.get('check',path=name)['state'],'verified')
        accept([current])
        self.assertEqual(self.get('check',path=name)['state'],'verified')
    def test_reapproval_cannot_replace_parent_with_stranger(self):
        name,_,_,accept=self.chain()
        third='results/not-the-pilot-decision.md'
        (self.w/third).write_text('Separate record about the pilot')
        self.c.index('root',None,[])
        revision=self.c.r['edits'][-1]['head']
        span=self.c.executor.submit(self.c.g.locate,SRC).result(timeout=10)
        different=self.c.confirm(third,'reviewer','Separate record.','The pilot exists.',
                                 [[0]],revision=revision,owner_spans=[span])
        with self.assertRaises((ValueError,TypeError)):accept([different])
        self.assertNotEqual(self.get('check',path=name)['state'],'verified')

    def test_explicit_draft_predecessor(self):
        c=self.c
        rev=self.draft()
        parent=self.endorse(rev)
        nxt='results/use.md'
        (self.w/nxt).write_text('Use eight units per results/work.md:1')
        c.index('root',None,[])
        receipt=c.r['edits'][-1]
        anchor=receipt['anchors'][0]
        self.assertEqual((anchor['kind'],anchor['path'],anchor['source'],anchor['spans']),('draft',DOC,rev,[[1,1]]))
        result=self.get('check',path=nxt)
        self.assertIn('check-prior-work',result['issues'])
        self.assertNotEqual(result['state'],'verified')
        self.assertEqual(result['intermediates'][0]['head'],rev)
        span=c.executor.submit(c.g.locate,SRC).result(timeout=10)
        def check(deps):
            c.confirm(nxt,'reviewer','Reviewed the explicit predecessor and original.','Use pilot decision.',
                     [[0]],revision=receipt['head'],owner_spans=[span],depends=deps)
        with self.assertRaises((ValueError,TypeError)):check([])
        check([parent])
        self.assertEqual(self.get('check',path=nxt)['state'],'verified')
        self.draft(CURRENT)
        self.assertEqual(self.get('open',path=nxt)['state'],'changed')
        self.assertNotEqual(self.get('check',path=nxt)['state'],'verified')
    def test_unconfirmed_draft_predecessor(self):
        self.draft()
        nxt='results/use.md'
        (self.w/nxt).write_text('Use eight units per results/work.md:1')
        self.c.index('root',None,[])
        last=self.c.r['edits'][-1]
        self.assertEqual(self.get('check',path=nxt)['state'],'insufficient')
        span=self.c.executor.submit(self.c.g.locate,SRC).result(timeout=10)
        with self.assertRaises((ValueError,TypeError)):
            self.c.confirm(nxt,'reviewer','Trying to approve without reviewed predecessor.','Use pilot decision.',
                      [[0]],revision=last['head'],owner_spans=[span])
    def test_ambiguous_original_and_draft(self):
        put(self.c.lab,2,{SRC:TEXT,DOC:CURRENT})
        self.draft()
        nxt='results/use.md'
        (self.w/nxt).write_text('Use eight units per results/work.md:1')
        self.c.index('root',None,[])
        self.assertTrue(self.c.r['edits'][-1]['unmapped'])
        self.assertNotEqual(self.get('check',path=nxt)['state'],'verified')

if __name__=='__main__':
    before=code()
    print('source',json.dumps(before,sort_keys=True),flush=True)
    result=unittest.main(exit=False,verbosity=2)
    if code()!=before:raise RuntimeError('source changed during audit')
    raise SystemExit(int(not result.result.wasSuccessful()))
