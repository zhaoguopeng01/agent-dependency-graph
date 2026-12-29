"""Regression: one-hop fallback, explicit ambiguity, no promotion of co-mentioned files."""
import json,sys,unittest
from pathlib import Path
HOME=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME))
from g52 import G52
from workflow52 import check_document,review_plan
from reach52 import opposite
class Coverage(unittest.TestCase):
    def template(self,s,docs):
        g=G52(scope='controlled')
        g.publish('policy.md',1,'Acquisition result process. '+s)
        for k,v in docs.items():g.publish(k,1,v)
        return g
    def inspect(self,g):
        o=review_plan(g,'Acquisition result process.',limit=1200)
        self.assertFalse(o['can_authorize'])
        self.assertFalse(g._ephemeral)
        self.assertNotEqual(o['state'],'verified')
        return o['items'][0]
    def refs(self,y):
        return {x['path']:x for x in y['positions'] if 'via' in x}
    def test_scoped_one_hop(self):
        g=self.template('Consult a.dat and b.dat.',{'a.dat':'Another private reference c.dat.','b.dat':'42','c.dat':'omit','d.dat':'omit'})
        z=self.inspect(g)
        self.assertEqual(set(self.refs(z)),{'a.dat','b.dat'})
        self.assertEqual(z['meter']['reads'],1)
        self.assertEqual({x['via']['path'] for x in self.refs(z).values()},{'policy.md'})
        self.assertFalse(g.x['reviews'])
        g.publish('a.dat',2,'updated')
        self.assertNotEqual(self.refs(z)['a.dat']['head'],self.refs(self.inspect(g))['a.dat']['head'])
        g.publish('a.dat',3,None,readable=False)
        y=self.inspect(g)
        self.assertNotIn('a.dat',self.refs(y));self.assertIn('unresolved-reference',y['issues'])
        g.publish('policy.md',2,'Acquisition result process. Consult b.dat.')
        self.assertNotIn('unresolved-reference',self.inspect(g)['issues'])
    def test_same_filename_scoped(self):
        g=self.template('Audit data.csv.',{'a/data.csv':'11','b/data.csv':'12'})
        y=self.inspect(g)
        self.assertIn('unresolved-reference',y['issues'])
        self.assertEqual(self.refs(y),{})
        g.publish('policy.md',2,'Acquisition result process. Use a/data.csv or missing.csv.')
        y=self.inspect(g)
        self.assertEqual(set(self.refs(y)),{'a/data.csv'})
        self.assertIn('unresolved-reference',y['issues'])
    def test_reference_oversize(self):
        docs={str(k)+'.csv':'47' for k in range(32)}
        g=self.template('Read '+', '.join(docs),docs)
        y=self.inspect(g)
        self.assertEqual(len(self.refs(y)),16);self.assertIn('reference-limit',y['issues'])
        self.assertEqual(y['state'],'insufficient')
        p=review_plan(g,'Acquisition result process.',limit=0)
        self.assertFalse(p['items'][0]['positions'])
    def test_cadence_not_revocation(self):
        h={'path':'backup.json','text':'all'}
        def pair(t):return opposite([h,{'path':'guide.md','text':t}])
        self.assertFalse(pair('Process backup.json per revision.'))
        self.assertTrue(pair('Revised decision, withdraw backup.json for now.'))
        self.assertTrue(pair('Withdraw backup.json. Revisit risks per revision.'))
    def test_seven_earlier_observations(self):
        fixed=json.loads((HOME/'independent/nl_review_final.json').read_bytes())['document_signals']
        ok=[True,True,False,False,True,True,True]
        for (q,text,old),expected in zip(fixed,ok,strict=True):
            with self.subTest(statement=text):
                g=G52()
                g.publish('公文.md',1,text)
                y=review_plan(g,q)['items'][0]
                self.assertEqual(y['state']=='review',expected)
                self.assertNotEqual(y['state'],'verified')
                self.assertEqual(check_document(q,dict(state='review',evidence=[dict(path='公文.md',text=text)])) is None,expected)
    def test_not_merge_different_documents(self):
        g=G52()
        g.publish('一.md',1,'南港项目开工许可证')
        g.publish('二.md',1,'南港项目已签发')
        self.assertEqual(review_plan(g,'南港项目开工许可证')['items'][0]['state'],'insufficient')
    def test_negative_after_issuance(self):
        for text in ('证书已签发但已撤销。','证书未获批准。','证书尚未签发。','证书已签发，现已失效。'):
            with self.subTest(statement=text):
                self.assertTrue(check_document('证书',dict(state='review',evidence=[dict(path='一.md',text=text)])))
    def test_rule_or_alternatives_never_certified(self):
        g=G52()
        g.publish('结果.md',1,'东区项目许可证已签发。')
        o=review_plan(g,'东区项目许可证和批复')
        self.assertEqual(o['items'][0]['state'],'insufficient')
        self.assertFalse(o['can_authorize'])
        self.assertFalse(g.x['reviews'])
if __name__=='__main__':unittest.main(verbosity=2)
