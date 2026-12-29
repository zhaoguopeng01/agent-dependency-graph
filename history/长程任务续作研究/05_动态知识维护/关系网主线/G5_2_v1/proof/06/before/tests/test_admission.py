import tempfile,sys,os,unittest,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from g52 import G52,fp,fmt
from watch52 import FileWatch,digest_map
from vault52 import Vault52
from lab.typed import Run,public_inputs
class T(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve();self.n=G52()
        self.f=FileWatch(self.root,sweep=8)
        self.src={'003-01.txt':'per_library','003-02.txt':'songCount','003-03.txt':'aggregate',
                  'actor.txt':'background','filter.txt':'one','counts.txt':'A12_B10','note.txt':'ok'}
        self.tool=Run(self.n,'tag')
        self.good=dict(revision=1,action=['report'],songCount=12,
                       refs=['actor.txt','filter.txt','counts.txt','003-03.txt'])
    def run_frame(self):
        for p,v in self.src.items():
            f=self.root/p
            if p=='actor.txt' and v=='missing':
                if f.exists():f.unlink()
                continue
            if not f.exists() or f.read_text()!=v:f.write_text(v)
        self.f.sync(self.n)
        if self.src.get('actor.txt')=='missing':
            self.n.file('manifest/actor.txt',fmt(dict(inventory=fp(self.n.x['heads']['observer']['files']),present=False)))
        return self.tool.sync(self.src,1)
    def test_quantity_only_and_recovery(self):
        self.run_frame();t=self.tool
        self.assertTrue(t.commit(self.good)['accepted'])
        self.src['counts.txt']='A14_B10'
        result=self.run_frame()
        self.assertTrue(result['invalidated'])
        with self.assertRaises(ValueError):t.gate.read()
        self.assertFalse(t.commit(self.good)['accepted'])
        with self.assertRaises(ValueError):t.gate.read()
        self.assertTrue(t.commit(dict(self.good,songCount=14))['accepted'])
        self.assertEqual(t.gate.read()['songCount'],14)
        dup=t.commit(dict(self.good,songCount=14))
        self.assertEqual(dup['steps'],{'calc/result':'cached'})
        self.src['note.txt']='edit'
        self.assertFalse(self.run_frame()['steps'])
        self.assertEqual(t.gate.read()['songCount'],14)
        with Vault52() as v:
            n=v.restore(v.commit(self.n),audit=True)
            t=Run(n,'tag');t.sync(self.src,1)
            self.assertEqual(t.gate.read()['songCount'],14)
            t2=Run(n,'tag',version='new');self.assertTrue(t2.sync(self.src,1)['invalidated'])
            with self.assertRaises(ValueError):t.gate.read()
    def test_disjoint_answer(self):
        self.run_frame();t=self.tool
        self.assertTrue(t.commit(self.good)['accepted'])
        bad=[dict(self.good,revision=0),dict(self.good,songCount=True),dict(self.good,refs=[]),
             dict(self.good,songCount=None),dict(self.good,extra=1),dict(self.good,action='report')]
        for x in bad:
            r=t.commit(x);self.assertFalse(r['accepted'])
            with self.assertRaises(ValueError):t.gate.read()
            self.assertTrue(t.commit(self.good)['accepted'])
        self.assertEqual(len(self.n.x['receipts']),1+2*len(bad))
    def test_empty_distinct_from_absent(self):
        for label,total in [('empty_user',0),('missing',None)]:
            self.src['actor.txt']=label
            self.run_frame()
            raw=dict(self.good,action=['hold' if total is None else 'report'],
                                songCount=total,refs=['actor.txt','003-01.txt'])
            confirmed=self.tool.commit(raw)
            self.assertTrue(confirmed['content_ok'])
            # Missing actor: the per-library policy does not apply. Preserve a
            # separate check that a numerically correct draft with a stray
            # branch citation cannot be reused as verified work.
            self.assertEqual(confirmed['accepted'],total is not None)
            if total is None:
                with self.assertRaises(ValueError):self.tool.gate.read()
                self.assertTrue(self.tool.commit(dict(raw,refs=['actor.txt']))['accepted'])
            self.assertFalse(self.tool.commit(dict(self.good,songCount=1))['accepted'])
            self.assertFalse('counts.txt' in self.tool.binding['inputs'])
            self.assertNotIn('zero',public_inputs('tag',self.src)['actor.txt'])
    def test_invalid_missing_rule(self):
        self.run_frame()
        self.tool.commit(self.good)
        self.src['003-03.txt']='unknown'
        with self.assertRaises(ValueError):self.run_frame()
        with self.assertRaises(ValueError):self.tool.gate.read()
        self.src['003-03.txt']='aggregate'
        self.run_frame();self.assertTrue(self.tool.commit(self.good)['accepted'])
    def test_filter_and_irrelevant(self):
        self.run_frame();self.tool.commit(self.good)
        self.src['filter.txt']='all'
        self.assertTrue(self.run_frame()['invalidated'])
        self.assertTrue(self.tool.commit(dict(self.good,songCount=22))['accepted'])
    def test_same_size_missing_notice(self):
        f=self.root/'政策.md';f.write_text('1234')
        self.f.sync(self.n);now=f.stat()
        self.assertEqual([],self.f.sync(self.n)['read'])
        sibling=self.root/'next';sibling.write_text('4321');sibling.replace(f)
        os.utime(f,ns=(now.st_atime_ns,now.st_mtime_ns))
        self.assertEqual(self.f.sync(self.n)['changed'],['政策.md'])
        self.assertEqual(self.n.locate('政策.md')['text'],'4321')
        self.assertIn('政策.md',self.f.sync(self.n,force=True)['read'])
        f.unlink();self.assertEqual(['政策.md'],self.f.sync(self.n)['removed'])
        with self.assertRaises(ValueError):self.n.locate('政策.md')
        f.write_text('1234');self.f.sync(self.n)
        self.assertEqual(self.n.locate('政策.md')['text'],'1234')
    def test_readonly_permissions_and_stamps(self):
        file=self.root/'p';file.write_text('a')
        pin=digest_map({'p':'a'})
        self.f.sync(self.n,release=3,pins=pin)
        with self.assertRaises(ValueError):self.f.sync(self.n,release=2,pins=pin)
        with self.assertRaises(ValueError):self.f.verify(self.n)
        file.write_text('b')
        with self.assertRaises(ValueError):self.f.sync(self.n,release=3,pins=pin)
        with self.assertRaises(ValueError):self.f.sync(self.n,release=3,pins=digest_map({'p':'b'}))
        with self.assertRaises(ValueError):self.f.sync(self.n)
        self.f.sync(self.n,release=4,pins=digest_map({'p':'b'}))
    def test_unsafe_path(self):
        file=self.root/'p';file.write_text('data')
        link=self.root/'q';link.symlink_to(file)
        with self.assertRaises(ValueError):self.f.sync(self.n)
        link.unlink();os.link(file,link)
        with self.assertRaises(ValueError):self.f.sync(self.n)
    def test_stamp_cache_and_audit(self):
        for i in range(15):(self.root/str(i)).write_text('数据')
        for i in range(8):
            r=self.f.sync(self.n)
            self.assertEqual(len(r['read']),15 if i in [0,7] else 0)
        self.assertEqual(self.f.stats['metadata_hits'],90)
    def test_no_hidden_semantic_authority(self):
        self.n.publish('info',1,'得分正确')
        r=self.n.write_artifact('结论','得分正确',who='w',purpose='交付',question='得分是否正确')
        self.assertFalse(r['receipt']['certified'])
        self.assertFalse(r['check']['can_authorize'])
if __name__=='__main__':unittest.main(verbosity=2)

