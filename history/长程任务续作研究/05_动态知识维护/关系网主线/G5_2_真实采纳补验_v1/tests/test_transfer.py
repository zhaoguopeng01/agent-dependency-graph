import sys,unittest,sqlite3,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from g52 import G52,fp
from workflow52 import review_plan
from vault52 import Vault52

class Transfer(unittest.TestCase):
    def setUp(self):
        self.g=G52()
        self.g.publish('primary.md',1,'Baseline recovered.\n')
        self.task=dict(who='maintainer',question='Baseline monitoring',purpose='internal')
    def record(self,k,b,**kw):
        return self.g.record_draft(k,b,**(self.task|kw))['receipt']
    def approve(self,name,receipt,parents=()):
        return self.g.owner_check(name,revision=receipt['version'],spans=[self.g.locate('primary.md')],
            actor='review fixture',reason='checked both statements',claim='Baseline unchanged',
            groups=[[0]],depends=parents)['key']
    def test_two_work_products(self):
        head=self.record('results/A.md','Baseline ready.')
        nxt=self.record('B.md','See results/A.md:1 for scope.')
        self.assertEqual(nxt['anchors'][0]['source'],head['version'])
        self.assertEqual(nxt['anchors'][0]['kind'],'draft')
        with self.assertRaises(ValueError):self.approve('B.md',nxt)
        owner=self.approve('results/A.md',head)
        with self.assertRaises(ValueError):self.approve('B.md',nxt)
        self.approve('B.md',nxt,[owner])
        self.assertEqual(self.g.inspect_draft('B.md')['state'],'verified')
        with Vault52() as v:
            self.g=v.restore(v.commit(self.g),audit=True)
            self.record('results/A.md','Correction is pending.')
            r=self.g.inspect_draft('B.md')
            self.assertIn('superseded-draft',r['issues']);self.assertIsNone(r['ticket'])
    def test_other_thread_cannot_bind(self):
        self.record('A.md','Baseline ready.')
        new=self.record('B.md','See A.md:1 for scope.',who='different')
        self.assertFalse(new['anchors'])
        self.assertTrue(new['unresolved'])
        with self.assertRaises(ValueError):self.approve('B.md',new)
    def test_public_and_draft_name_conflict(self):
        self.record('primary.md','Our draft copy.')
        new=self.record('B.md','See primary.md:1 for scope.')
        self.assertTrue(new['unresolved'])
        with self.assertRaises(ValueError):self.approve('B.md',new)
    def test_self_reference(self):
        self.record('A.md','Baseline ready.')
        r=self.record('A.md','See A.md:1 for scope.')
        self.assertFalse(r['anchors'])
        self.assertTrue(r['unresolved'])
    def test_bounded_prerequisites(self):
        goal='Baseline monitoring\n'+'\n'.join('- missing_proof_'+str(k) for k in range(21))
        plan=review_plan(self.g,goal,limit=128)
        self.assertEqual(plan['omitted'],6)
        self.assertGreaterEqual(len(plan['outstanding']),21)
        self.assertFalse(plan['can_authorize'])
        self.assertLessEqual(sum(z['meter']['characters'] for z in plan['items']),128)
    def test_append_cache_is_not_blind(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d).resolve()/'store.db'
            with Vault52(p) as v:
                g=v.restore(v.commit(self.g))
                h=g.x['sources']['primary.md']['hash'];g._bytes14.verify_load(h)
                count=v.stats['blob_reads']
                g.record_exchange('p','one','Any updates?','No.')
                v.commit(g);g._bytes14.verify_load(h)
                self.assertEqual(v.stats['blob_reads'],count)
                db=sqlite3.connect(p)
                try:
                    db.execute("UPDATE blobs SET body=? WHERE h=?",(b'wrong',h));db.commit()
                finally:db.close()
                with self.assertRaises(ValueError):g._bytes14.verify_load(h)
    def test_invalid_new_header(self):
        r=self.record('B.md','Baseline result.')
        self.approve('B.md',r)
        self.g.publish('notice.md',1,'Correction to primary.md. This statement no longer applies.')
        with self.assertRaises(ValueError):self.approve('B.md',r)
        self.assertEqual(self.g.draft_state(self.g.x['actions'][r['node']]),'changed')

if __name__=='__main__':unittest.main()
