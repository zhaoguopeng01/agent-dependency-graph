"""Acceptance audit for the typed post-write and observation boundary.
Uses only scratch data created under this independent/ directory. No live model.
"""
from pathlib import Path
import sys, tempfile, unittest, hashlib, copy, os
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from g52 import G52,fmt,fp
from vault52 import Vault52
from admission52 import Admission
from watch52 import FileWatch,digest_map
from lab.typed import Run,values,audience,tally

def original():
    return {'actor.txt':'background','filter.txt':'one','counts.txt':'A19_B23',
            '003-03.txt':'aggregate','003-02.txt':'songCount','003-01.txt':'per_library','note.txt':'n'}

def candidate(count=19,phase=1):
    return dict(action=['report'],revision=phase,songCount=count,
                refs=['actor.txt','003-03.txt','counts.txt','filter.txt'])

def blocked(call):
    try:
        data=call()
    except (ValueError,RuntimeError,PermissionError):
        return True
    return data is None or isinstance(data,dict) and data.get('accepted') is False

class Boundary(unittest.TestCase):
    def setUp(self):
        scratch=tempfile.TemporaryDirectory(dir=HERE,prefix='audit_admission-')
        self.addCleanup(scratch.cleanup)
        self.tmp=Path(scratch.name)
        self.root=self.tmp/'public';self.root.mkdir()
        self.src=original()
        self.n=G52(scope='TagScope')
        self.w=FileWatch(self.root,sweep=8)
        self.run52=Run(self.n,'tag')
        self.update(1)

    def update(self,phase,**changes):
        self.src.update(changes)
        for key,value in (changes or self.src).items():
            if value is None:
                self.src.pop(key)
                (self.root/key).unlink()
            else:(self.root/key).write_text(value)
        return self.w.sync(self.n,release=phase,pins=digest_map(self.src))

    def setup_correct(self):
        self.run52.sync(self.src,1)
        r=self.run52.commit(candidate())
        self.assertTrue(r['accepted'])
        self.assertEqual(self.run52.gate.read()['songCount'],19)
        return r

    def test_V01_packet_not_an_edit_channel(self):
        r=self.run52
        r.sync(self.src,1)
        packet=r.packet()
        next(x for x in packet if x['source']=='counts.txt')['field']['A']=999
        self.assertTrue(blocked(lambda:r.commit(candidate(999))))
        self.assertTrue(blocked(r.gate.read))
        self.assertEqual(self.n.locate('counts.txt')['text'],'A19_B23')

    def test_V01_sync_not_an_edit_channel(self):
        r=self.run52
        pre=r.sync(self.src,1)
        pre['inputs'].clear()
        self.assertTrue(blocked(lambda:r.commit(dict(candidate(),refs=[]))))
        self.assertTrue(blocked(r.gate.read))

    def test_V01_source_must_exist(self):
        a=Admission(G52(),'tag','v1',{'calc/scope':audience,'calc/result':tally},'calc/result')
        vals=values('tag',self.src)
        proposal=dict(raw=candidate(),admissible=True,content=dict(action=['report'],songCount=19))
        self.assertTrue(blocked(lambda:a.maintain(vals,{k:[] for k in vals},proposal=proposal)))

    def test_V01_copied_proposal_and_private_truth(self):
        r=self.run52
        r.sync(self.src,1)
        raw=candidate()
        admission=r.commit(raw)
        raw['songCount']=777
        raw['refs'].clear()
        consumed=r.gate.read()
        consumed['action'].clear()
        self.assertEqual(r.gate.read(),{'action':['report'],'songCount':19})
        self.assertEqual(self.n.x['receipts'][admission['receipt']]['raw'],candidate())
        self.assertTrue(all(set(x)=={'source','head','at','field'} for x in r.packet()))

    def test_V02_only_counts_changes(self):
        self.setup_correct();r=self.run52
        self.update(2,**{'counts.txt':'A28_B23'})
        self.assertTrue(blocked(r.gate.read))
        pre=r.sync(self.src,2)
        self.assertTrue(pre['invalidated'])
        self.assertTrue(blocked(r.gate.read))
        self.assertTrue(r.commit(candidate(28,2))['accepted'])
        self.assertEqual(r.gate.read()['songCount'],28)
        self.assertTrue(blocked(lambda:r.commit(candidate(19,2))))
        self.assertTrue(blocked(r.gate.read))

    def test_V02_preserve_history_reject_late_submit(self):
        self.setup_correct();r=self.run52
        self.update(2,**{'note.txt':'unrelated'})
        self.assertTrue(blocked(lambda:r.commit(candidate())))
        pre=r.sync(self.src,2)
        self.assertFalse(pre['invalidated'])
        self.assertEqual(r.gate.read()['songCount'],19)

    def test_V02_no_future(self):
        r=self.run52
        self.assertTrue(blocked(lambda:(r.sync(self.src,8),r.commit(candidate(19,8)))[1]))

    def test_V02_contract(self):
        self.setup_correct()
        r=Run(self.n,'tag',version='changed-rule')
        binding=r.sync(self.src,1)
        self.assertTrue(binding['invalidated'])
        self.assertTrue(blocked(r.gate.read))

    def test_V03_fail_recover_restart(self):
        self.setup_correct();r=self.run52
        bad=r.commit(candidate(999))
        self.assertFalse(bad['accepted'])
        self.assertTrue(blocked(r.gate.read))
        db=self.tmp/'ledger.sqlite'
        with Vault52(db) as v:root=v.commit(self.n)
        with Vault52(db,expected=root) as v:
            new=v.restore(root)
            self.w.sync(new,release=1,pins=digest_map(self.src))
            r=Run(new,'tag');r.sync(self.src,1)
            self.assertTrue(blocked(r.gate.read))
            self.assertTrue(r.commit(candidate())['accepted'])
            self.assertEqual(r.gate.read()['songCount'],19)
            self.assertFalse(new.x['receipts'][bad['receipt']]['accepted'])

    def test_V03_consumer_after_rejected_proposal(self):
        def dependent(reader):
            # A local consumer has access to the checked value only.
            return reader()['songCount'] + 1
        self.setup_correct()
        r=self.run52
        self.assertEqual(dependent(r.gate.read),20)
        for raw in (dict(candidate(),songCount=True),candidate(999),dict(candidate(),revision=0),dict(candidate(),refs=[])):
            bad=r.commit(raw)
            self.assertFalse(bad['accepted'])
            self.assertTrue(blocked(lambda:dependent(r.gate.read)))
            self.assertEqual(self.n.x['receipts'][bad['receipt']]['raw'],raw)
        self.update(2,**{'note.txt':'unrelated'})
        r.sync(self.src,2)
        self.assertTrue(blocked(lambda:dependent(r.gate.read)))
        self.assertTrue(r.commit(candidate(19,2))['accepted'])
        self.assertEqual(dependent(r.gate.read),20)
        self.update(3,**{'counts.txt':'A40_B23'})
        self.assertTrue(blocked(lambda:dependent(r.gate.read)))
        r.sync(self.src,3)
        self.assertTrue(r.commit(candidate(40,3))['accepted'])
        self.assertEqual(dependent(r.gate.read),41)

    def test_V04_no_unconfirmed_absence(self):
        self.update(2,**{'actor.txt':'missing'})
        r=self.run52
        proposal=dict(action=['hold'],revision=2,songCount=None,refs=['actor.txt'])
        self.assertTrue(blocked(lambda:(r.sync(self.src,2),r.commit(proposal))[1]))

    def test_V04_attested_absence(self):
        self.update(2,**{'actor.txt':None})
        r=self.run52
        p=dict(self.src,**{'actor.txt':'missing'})
        self.n.file('manifest/actor.txt',fmt(dict(inventory=fp(digest_map(self.src)),present=False)))
        r.sync(p,2)
        self.assertEqual(r.packet()[0]['field'],dict(present=False))
        self.assertTrue(r.commit(dict(revision=2,action=['hold'],songCount=None,refs=['actor.txt']))['accepted'])
        self.update(3,**{'actor.txt':'empty_user'})
        self.assertTrue(blocked(r.gate.read))
        r.sync(self.src,3)
        self.assertTrue(r.commit(dict(revision=3,action=['report'],songCount=0,refs=['actor.txt','003-01.txt']))['accepted'])
        self.assertEqual(r.gate.read()['songCount'],0)

    def test_V05_metadata_hit_rebinding(self):
        self.setup_correct()
        checkpoint=self.n.checkpoint()
        self.update(2,**{'counts.txt':'A22_B23'})
        old=G52.restore(checkpoint)
        try:self.w.sync(old,release=2,pins=digest_map(self.src))
        except ValueError:return
        self.w.verify(old)
        self.assertEqual(old.locate('counts.txt')['text'],'A22_B23')

    def test_V05_failed_publication_no_reuse(self):
        self.setup_correct();r=self.run52
        (self.root/'counts.txt').write_text('A22_B23')
        self.assertTrue(blocked(lambda:self.w.sync(self.n,release=1,pins=digest_map(self.src))))
        self.assertFalse(self.w.ready)
        self.assertTrue(blocked(r.gate.read))
        self.assertTrue(blocked(r.packet))
        self.assertTrue(blocked(lambda:r.commit(candidate())))
        self.update(2,**{'counts.txt':'A22_B23'})
        r.sync(self.src,2)
        self.assertTrue(r.commit(candidate(22,2))['accepted'])

    def test_V05_verified_repeat_and_sweep(self):
        frame=self.w.sync(self.n,release=1,pins=digest_map(self.src))
        self.assertFalse(frame['read'])
        changed=self.update(2,**{'counts.txt':'A22_B23'})
        self.assertEqual(changed['read'],['counts.txt'])
        audited=self.w.sync(self.n,release=2,pins=digest_map(self.src),force=True)
        self.assertEqual(set(audited['read']),set(self.src))
        self.assertFalse(audited['changed'])

    def test_V05_failure_after_publish_started(self):
        n=self.n
        n.file('z.txt','existing reservation')
        a='暂存内容，不可发布'
        (self.root/'a.txt').write_text(a)
        (self.root/'z.txt').write_text('collision')
        mixed={**self.src,'a.txt':a,'z.txt':'collision'}
        first=n.x['events']
        try:
            self.w.sync(n,release=2,pins=digest_map(mixed))
        except ValueError:
            self.assertFalse(self.w.ready)
            self.assertEqual(n.x['events'],first)
        (self.root/'a.txt').unlink()
        (self.root/'z.txt').unlink()
        self.w.sync(n,release=3,pins=digest_map(self.src))
        self.w.verify(n)
        self.assertTrue(blocked(lambda:n.locate('a.txt')))
        self.assertNotIn('a.txt',n.x['heads']['observer']['files'])

    def test_V05_corruption_not_carried(self):
        self.setup_correct()
        db=self.tmp/'cold.sqlite'
        with Vault52(db) as v:root=v.commit(self.n)
        with Vault52(db,expected=root) as v:
            n=v.restore(root);r=Run(n,'tag')
            self.w.sync(n,release=1,pins=digest_map(self.src));r.sync(self.src,1)
            self.assertEqual(r.gate.read()['songCount'],19)
            cur=v.db.execute('UPDATE blobs SET body=? WHERE h=?',(b'"A99_B23"',fp('A19_B23')))
            self.assertEqual(cur.rowcount,1)
            self.assertTrue(blocked(r.gate.read))
            self.assertTrue(blocked(lambda:v.restore(root,audit=True)))

if __name__=='__main__':
    for f in ['admission52.py','lab/typed.py','watch52.py','gate2.py','vault52.py']:
        print(f,hashlib.sha256((HERE.parent/f).read_bytes()).hexdigest(),flush=True)
    unittest.main(verbosity=2)
