import unittest
from copy import deepcopy
from local12 import *
from gate12 import UseGraph
from guard10 import Guard10
from network12 import Network12
from network11 import candidate_receipt
from checklayout11 import fixture,answers
from test_graph9 import doc,row
from audit_network12 import regression,connect,replay_plan,joint
from audit_use12 import report as scoring
from audit_layout12 import source
from evidence12 import augment

def setup(claims='ab',scope='east',rules=None):
    g=UseGraph()
    g.advance('01',[doc('d')],{k:row(k,scope=scope) for k in claims},rules or {})
    return g
def decide(g,k='a',vote='yes',purpose='do',**opts):
    q=g.request_use(k,purpose)
    return g.review_use(q,actor='auditor',reason='synthetic fixture',decision=vote,cited=q['pins'],**opts)

class Rules(unittest.TestCase):
    def test_fact_only(self):
        g=setup()
        self.assertEqual(g.net.card(('claim','a'))[-2:],['','pending'])
        self.assertEqual(g.inspect_fact('a','do')['use'],'')
        self.assertFalse(g.resolve('a','do')['can_authorize'])
        self.assertTrue(decide(g)['can_authorize'])
        self.assertFalse(g.resolve('a','other')['can_authorize'])
        self.assertEqual(g.resolve('a','other')['use'],'')
    def test_ticket(self):
        g=setup()
        q=g.request_use('a','do')
        changed=deepcopy(q);changed['text']+='x'
        for req in [changed,dict(q,purpose='else'),dict(q,key='b')]:
            with self.assertRaises(ValueError):
                g.review_use(req,actor='a',reason='x',decision='yes',cited=req['pins'])
        decide(g)
        with self.assertRaises(ValueError):
            g.review_use(q,actor='b',reason='x',decision='yes',cited=q['pins'])
        self.assertTrue(g.resolve('a','do')['can_authorize'])
    def test_two_scope_histories(self):
        a,b=setup(scope='east'),setup(scope='west')
        for g in (a,b):
            decide(g);g.advance('02',[doc('exception','02')],{},{})
        self.assertNotEqual(a.frontier()['ticket'],b.frontier()['ticket'])
        with self.assertRaises(ValueError):
            b.screen_changes(a.frontier()['ticket'],{'exception':{}},reviewer='r',reason='only east')
    def test_divergence_and_reactivation(self):
        a=setup('abc',rules={'c':[['a']]})
        for k in 'abc':decide(a,k)
        b=UseGraph.restore(a.snapshot())
        for g,k in [(a,'a'),(b,'b')]:
            g.challenge(k,'check',reviewer='r');decide(g,k)
        self.assertNotEqual(a.request_use('c','do')['ticket'],b.request_use('c','do')['ticket'])
        self.assertFalse(a.resolve('c','do')['can_authorize'])
        self.assertTrue(b.resolve('c','do')['can_authorize'])
        self.assertEqual(a.plan_checks('do',['a'])['check'],['c'])
    def test_branch_and_missing_review(self):
        g=setup();q=g.request_use('a','do')
        self.assertTrue(g.request_use('a','do',limit=q['needed']-1)['over'])
        bad=g.request_use('a','do',limit=0)
        self.assertIsNone(bad['ticket'])
        with self.assertRaises(ValueError):
            g.review_use(bad,actor='r',reason='x',decision='yes',cited={})
        with self.assertRaises(ValueError):
            g.review_use(q,actor='r',reason='x',decision='yes',cited={})
    def test_missing_external_source(self):
        g=setup();decide(g);decide(g,'b')
        g.advance('02',[doc('new','02')],{},{})
        self.assertEqual(g.status('do'),{'a':'pending','b':'pending'})
        g=UseGraph.restore(g.snapshot())
        self.assertEqual(g.source_index(0)['text'],'')
        self.assertIsNone(g.source_index(0)['ticket'])
        f=g.frontier()
        with self.assertRaises(ValueError):g.request_use('a','do')
        with self.assertRaises(ValueError):
            g.screen_changes(f['ticket'],{},reviewer='r',reason='x')
        g.screen_changes(f['ticket'],{'new':{'a':[2]}},reviewer='r',reason='new condition')
        g=UseGraph.restore(g.snapshot())
        self.assertEqual(g.status('do'),{'a':'pending','b':'valid'})
        self.assertIn('new',g.request_use('a','do')['pins'])
        with self.assertRaises(ValueError):
            g.review_use(g.request_use('a','do'),actor='r',reason='x',decision='yes',cited={'d':[1]})
    def test_supplement_persists(self):
        g=setup()
        r=g.request_use('a','do',extra={'d':[2]})
        g.review_use(r,actor='r',reason='counterevidence',decision='no',cited={'d':[2]})
        g=UseGraph.restore(g.snapshot())
        q=g.request_use('a','do')
        self.assertIn('counterevidence',q['text'])
        self.assertEqual(q['pins']['d'],[1,2])
        self.assertEqual(g.plan_checks('do',['a'])['declined'],['a'])
    def test_migration(self):
        g=setup()
        decide(g);g.challenge('a','different scope',reviewer='r')
        self.assertFalse(hasattr(g,'import_reviews'))
        cold=UseGraph.restore(g.snapshot())
        self.assertEqual(cold.status('do'),g.status('do'))
        factual=Guard10.restore(g.snapshot())
        with self.assertRaises(ValueError):UseGraph.restore(factual.snapshot())
        upgraded=UseGraph.migrate(factual)
        with self.assertRaises(ValueError):upgraded.request_use('a','do')
    def test_expiry_and_reuse(self):
        g=setup()
        decide(g,until='03');decide(g,'b')
        g.advance('02',[],{},{});self.assertTrue(g.resolve('a','do')['can_authorize'])
        g.advance('03',[],{},{});self.assertEqual(g.plan_checks('do',[])['check'],['a'])
        self.assertEqual(g.status('do'),{'a':'pending','b':'valid'})
    def test_text_only(self):
        g=UseGraph()
        g.advance('01',[doc('d')],{'a':row('a'),'b':row('b',reads={'a':['text']}),
                  'c':row('c')},{'b':[['a']],'c':[['a']]})
        for k in 'abc':decide(g,k)
        g.challenge('a','no known use',reviewer='r')
        self.assertEqual(g.status('do'),{'a':'pending','b':'valid','c':'pending'})
    def test_drift(self):
        g=setup();decide(g)
        g.table['a']['use']='different'
        with self.assertRaises(ValueError):g.resolve('a','do')
        g=setup();decide(g);g.bank.docs['d']['body']='different'
        with self.assertRaises(ValueError):g.resolve('a','do')
    def test_adverse(self):
        g=UseGraph()
        g.advance('01',[doc('10001')],{'a':row('a',source='10001')},{})
        decide(g)
        g.advance('02',[dict(id='10002',title='10001 retracted',body='withdrawn',utc='02')],{},{})
        g.screen_changes(g.frontier()['ticket'],{'10002':{}},reviewer='r',reason='mistakenly unrelated')
        self.assertFalse(g.resolve('a','do')['can_authorize'])
        with self.assertRaises(ValueError):g.request_use('a','do')
    def test_qualification_retracted(self):
        g=UseGraph()
        g.advance('01',[doc('d'),doc('10001')],{'a':row('a')},{})
        r=g.request_use('a','do',extra={'10001':[2]})
        g.review_use(r,actor='r',reason='test',decision='yes',cited=r['pins'])
        g.advance('02',[dict(id='10002',title='10001 retracted',body='withdrawn',utc='02')],{},{})
        g.screen_changes(g.frontier()['ticket'],{'10002':{}},reviewer='r',reason='incomplete')
        self.assertFalse(g.resolve('a','do')['can_authorize'])
        tag=g.alert_ticket('a')
        with self.assertRaises(ValueError):g.clear_alert('a',tag,{},reviewer='r',reason='miss')
        g.clear_alert('a',tag,{'10002':[1]},reviewer='r',reason='inspected withdrawal')
        self.assertFalse(g.resolve('a','do')['can_authorize'])
        self.assertEqual(g.request_use('a','do')['pins'],{'d':[1],'10001':[2],'10002':[1]})
    def test_unchanged_and_irrelevant(self):
        g=setup();decide(g)
        g.advance('02',[doc('new','02')],{},{})
        self.assertFalse(g.resolve('a','do')['can_authorize'])
        g.screen_changes(g.frontier()['ticket'],{'new':{}},reviewer='r',reason='irrelevant')
        self.assertTrue(g.resolve('a','do')['can_authorize'])
    def test_changed_uses(self):
        g=setup();decide(g)
        g.advance('02',[],{'a':row('a',use='other')},{})
        self.assertFalse(g.resolve('a','do')['can_authorize'])
    def test_fact_and_use_alternatives(self):
        g=setup('abc',rules={'c':[['a'],['b']]})
        for k in 'ab':decide(g,k)
        decide(g,'c',groups=[['a']]);g.challenge('a','test',reviewer='x')
        self.assertFalse(g.resolve('c','do')['can_authorize'])
        self.assertTrue(decide(g,'c',groups=[['b']])['can_authorize'])
        g.challenge('c','suspend',reviewer='x')
        self.assertFalse(g.resolve('c','do')['can_authorize'])
    def test_text_snapshot(self):
        g=setup();a=Network12(g)
        p=[('a','原始事实。',True),('b','依据 [a] 行动。',True)]
        e=dict(src='a',dst='b',kind='支撑',basis='引用')
        for edges in ([e],[]):
            a.extract('work','01',p,[candidate_receipt(p,edges,'one')],bindings={'a':'a','b':'b'})
        before=a.discrepancy_read('work')
        b=Network12.restore(a.checkpoint())
        self.assertTrue(before['items'])
        self.assertEqual(before,b.discrepancy_read('work'))
        decide(b.g)
        with self.assertRaises(ValueError):
            b.record_review('work',before['items'][0]['ticket'],'x','y')
        self.assertTrue(all(not r['can_authorize'] for r in b.screen_draft('work')))
    def test_qualifiers(self):
        d={'r':dict(body='# 范围\n对象 X446 成本为一元\n其他\nX446 仅限旧方案')}
        self.assertEqual(augment('X446',d,{'r':[2]}),{'r':[1,2,4]})
    def test_lineage(self):
        g=setup()
        req=g.request_use('a','do')
        g.advance('02',[],{},{});g.advance('03',[],{},{})
        with self.assertRaises(ValueError):
            g.review_use(req,actor='r',reason='x',decision='yes',cited=req['pins'])
class Evidence(unittest.TestCase):
    def test_full_original(self):
        out=regression()
        self.assertEqual(sum(r['old']['usable'] for r in out),3)
        self.assertTrue(all(not r['candidate']['visible'] and not r['candidate']['usable'] for r in out))
    def test_gate(self):
        r=connect()
        self.assertEqual(len(r),15)
        self.assertEqual(sum(x['allowed'] for x in r),10)
        self.assertTrue(all(x['matches'] and not x['missing_if_accepted'] and x['fact']=='valid' for x in r))
    def test_real_layout(self):
        self.assertEqual([r['held'] for r in joint().values()],[21,5])
    def test_control(self):
        a,b=replay_plan(),replay_plan(True)
        self.assertEqual([a['n'],b['n']],[27,42])
        self.assertEqual([a['mismatches'],b['mismatches']],[0,0])
    def test_use_cost(self):
        a=scoring()
        self.assertEqual([a[m]['exact'] for m in ('full','compact','pins','expand')],[15,15,1,3])
        self.assertEqual([a[m]['cost']['total'] for m in ('full','compact','pins','expand')],[12780,9450,3337,4036])
        self.assertFalse(any(x['unsafe'] for x in a.values()))
if __name__=='__main__':unittest.main()
