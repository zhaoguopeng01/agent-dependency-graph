"""Re-run the old frozen cohorts through the new implementation without editing any parent."""
import sys,os,unittest,json,hashlib,subprocess,unittest.mock as m
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from g52 import G52,G51,fp,P51
from vault52 import Vault52
class Injection(Vault52):
    """Legacy tests mutate a byte-addressed pool. Corrupt the actual SQL row,
    bypassing the normal immutable write API in the test harness only."""
    @property
    def pool(self):return self
    def __getitem__(self,k):return self.v.pool[k]
    def __setitem__(self,k,b):
        row=self.db.execute('UPDATE blobs SET body=? WHERE h=?',(b,k))
        assert row.rowcount==1
def verify_legacy():
    import check51,cohort51,text51,test51,network14,inherit51
    def saved(f):return json.loads((P51/(f+'.json')).read_bytes())
    with (m.patch.object(check51,'G51',G52),m.patch.object(text51,'G51',G52),
          m.patch.object(cohort51,'G51',G52),m.patch.object(cohort51,'Vault',Vault52),
          m.patch.object(test51,'G51',G52),m.patch.object(test51,'Vault',Injection),
          m.patch.object(inherit51,'G51',G52)):
        inherit51.run()
        suite=unittest.defaultTestLoader.loadTestsFromModule(test51)
        all_tests=unittest.TextTestRunner().run(suite)
        assert all_tests.wasSuccessful() and all_tests.testsRun==22
        current=check51.report()
        assert current==saved('intake')
        t=text51.report()
        assert t==saved('documents_final')
        c=cohort51.report()
        assert c==saved('cohort')
        return dict(inherited_tests=43,controls=22,documents=t['totals'],faults=current['stats'],
                    cohort=c['summary'],complete_matches={s:fp(o) for s,o in [('intake',current),('documents_final',t),('cohort',c)]})
if __name__=='__main__':
    assert __debug__
    print(json.dumps(verify_legacy(),indent=1,ensure_ascii=False))

