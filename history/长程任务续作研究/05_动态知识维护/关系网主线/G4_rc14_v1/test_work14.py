from local14 import *
from network14 import *
from test_guard14 import start,check,doc,screen,window,ACT
from audit_work14 import actual,oracle
from copy import deepcopy
import unittest
import trials14 as t
class FileChecks(unittest.TestCase):
    def test_truth_table(self):self.assertEqual(oracle(),64)
    def test_real(self):
        r=actual()
        self.assertEqual(len(r['assisted']),1);self.assertEqual(r['explicit'],19)
    def test_proof_lifetime(self):
        n,_=start()
        for k in 'ab':check(n.g,k)
        n.file('src','approved')
        n.file('other','notes')
        n.file('analysis','data','result',seen=['other'],groups=[['src']])
        n.file('receipt','checked','check',groups=[['analysis']],claims=['a'])
        self.assertFalse(n.g.resolve('a','do')['can_authorize'])
        with self.assertRaises(ValueError):check(n.g)
        self.assertEqual(n.next_checks('do',requested=['a'])['files'][0]['state'],'review')
        proof=n.file_review('receipt')
        self.assertFalse(n.file_review('receipt',proof['needed']-1)['ticket'])
        self.assertIn('approved',proof['text'])
        n.confirm_file(proof,**ACT)
        self.assertFalse(n.g.resolve('a','do')['can_authorize'])
        check(n.g)
        n=Network14.restore(n.checkpoint())
        n.file('other','changed')
        self.assertTrue(n.g.resolve('a','do')['can_authorize'])
        n.file('src','amendment')
        self.assertEqual(n.next_checks('do',requested=['a'])['files'][0]['state'],'stale')
        self.assertTrue(n.g.resolve('b','do')['can_authorize'])
        self.assertFalse(n.g.resolve('a','do')['can_authorize'])
        with self.assertRaises(ValueError):n.confirm_file(proof,**ACT)
        with self.assertRaises(ValueError):check(n.g)
        n.file('analysis','redone','result',groups=[['src']])
        self.assertFalse(n.state_of('receipt')['current'])
        n.file('receipt','verified','check',groups=[['analysis']])
        n.confirm_file(n.file_review('receipt'),**ACT)
        check(n.g)
        self.assertTrue(n.g.resolve('a','do')['can_authorize'])
    def test_cannot_mix(self):
        n=Network14()
        for k in 'abcd':n.file(k,k)
        n.file('r','r','result',groups=[['a','b'],['c','d']])
        n.file('a','other');self.assertTrue(n.state_of('r')['current'])
        n.file('d','else');self.assertFalse(n.state_of('r')['current'])
        n.file('d','d');self.assertFalse(n.state_of('r')['current'])
        with self.assertRaises(ValueError):n.file('q','t','check',groups=[['r']])
        with self.assertRaises(ValueError):n.file('r','t','result',groups=[['r']])
    def test_edit(self):
        n=Network14();n.file('previous','one two');n.file('ref','alpha\nbeta')
        edit=dict(file='x',mode='replace',before='two',text='ref:1')
        n.record_edit('x',edit,base='previous')
        self.assertEqual(n._body14('x'),'one ref:1')
        self.assertFalse(n.intervene('x',['ref']))
        self.assertFalse(n.intervene('x',['previous']))
        with self.assertRaises(ValueError):n.record_edit('x',dict(edit,before='not here'),base='previous')
        n.record_edit('x',dict(edit,mode='clear',text=''))
        self.assertFalse(n.state_of('x')['current'])
        self.assertFalse(n.state_of('x#1')['current'])
    def test_partial_bad_link(self):
        n=Network14();n.file('item','value')
        snap=n.checkpoint()
        with self.assertRaises(ValueError):n.record_result('a','item:1\nitem:7',inputs=[['item']])
        self.assertEqual(snap,n.checkpoint())
    def test_bundle(self):
        n,docs=start()
        d=doc(10200,day=2)
        result=n.intake(window(2,docs+[d]).epoch,[d],{},{})
        self.assertFalse(result['can_authorize'])
        self.assertEqual(result['groups']['count'],1)
        n.g.bound_sources(n.g.frontier()['ticket'],{'10200':['a','b']},**ACT)
        q=n.next_checks('do',sources=['10200'],requested=['a'])
        self.assertEqual(q['scopes'][0]['keys'],['a','b'])
        self.assertNotIn('a',q['uses']['check'])
    def test_output_tickets(self):
        n,_=start()
        brief=t.inputs('9')
        q=n.action_read('memo','do',brief)
        replies={'p'+str(i):dict(level=2 if i==1 else 0,ref='委托',reason='test',parents=[]) for i in range(1,6)}
        link=n.action_plan(q,brief,replies)
        self.assertEqual(link['locations'][0]['key'],'a')
        self.assertFalse(link['can_authorize'])
        over=n.action_read('memo','do',brief,limit=q['needed']-1)
        with self.assertRaises(ValueError):n.action_plan(over,brief,replies)
        with self.assertRaises(ValueError):n.action_plan(q,dict(brief,task='other'),replies)
        n.g.challenge('a','changed',reviewer='r')
        with self.assertRaises(ValueError):n.action_plan(q,brief,replies)
    def test_nested_checked(self):
        n,_=start()
        n.file('s1','basis 1');n.file('s2','basis 2')
        n.file('draft','work','result',groups=[['s1'],['s2']])
        n.file('checked','verified','check',groups=[['draft']],claims=['a'])
        q=n.file_review('checked')
        self.assertTrue(all(v in q['text'] for v in ('basis 1','basis 2','draft','verified')))
        with self.assertRaises(ValueError):n.confirm_file(n.file_review('checked',q['needed']-1),**ACT)
        n.confirm_file(q,**ACT);check(n.g)
        n.file('s1','','deleted')
        n=Network14.restore(n.checkpoint())
        self.assertTrue(n.g.resolve('a','do')['can_authorize'])
        n.file('s2','correction')
        self.assertFalse(n.g.resolve('a','do')['can_authorize'])
    def test_moved_line(self):
        import real14 as r
        n=Network14();v=r.replay();r.exercise(n,*v)
        n.confirm_reference(n.cross_references()[0],**ACT)
        n.file('36402',r.without_correction(v[0]))
        for name in ('data.md','record.md'):
            n.capture(name,'\n'+v[3][name]);n=Network14.restore(n.checkpoint())
        self.assertFalse(n.state_of('data.md#55')['current'])
        self.assertIn('36402',n.state_of('data.md#55')['inputs'])
        self.assertFalse(n.state_of('record.md#8')['current'])
        with self.assertRaises(ValueError):n.capture('data.md',v[3]['data.md']+'\n'+v[3]['data.md'].splitlines()[53])
    def test_text_only(self):
        from test_demand13 import seed
        from unittest.mock import patch
        import test_demand13 as d
        with patch.object(d,'Network13',Network14):
            n,_=seed(rules={'b':[['a']],'c':[['a'],['d']]},
                overrides={'b':{'reads':{'a':['text']}},'c':{'reads':{'a':['text'],'d':['text']}}})
        n.file('x','basis',claims=['a'])
        n.confirm_file(n.file_review('x'),**ACT)
        for k in 'bc':
            q=n.g.request_use(k,'do')
            n.g.review_use(q,actor='auditor',reason='ok',decision='yes',cited=q['pins'],groups=n.g.rules[k])
        n.file('x','revised');n=Network14.restore(n.checkpoint())
        self.assertFalse(n.g.resolve('b','do')['can_authorize'])
        self.assertTrue(n.g.resolve('c','do')['can_authorize'])
    def test_maintenance_link(self):
        n,_=start();check(n.g,'a')
        b=t.inputs('9');q=n.action_read('memo','do',b)
        out={'p'+str(i):dict(level=2 if i==1 else 0,ref='委托',reason='sample',
                           parents=[2] if i==1 else []) for i in range(1,6)}
        self.assertTrue(n.action_plan(q,b,out)['plan']['check'])
        review=n.demand_read(q,b,out,1)
        self.assertEqual(review['hints'][0]['parent'],'b')
        self.assertFalse(review['hints'][0]['can_authorize'])
        self.assertTrue(n.g.resolve('a','do')['can_authorize'])
        n.review_history(review['request'],reviewer='human',reason='unresolved',decision='unknown')
        self.assertFalse(n.g.resolve('a','do')['can_authorize'])
        self.assertIn('a',n.next_checks('do',requested=['a'])['uses']['waiting'])
    def test_current_span_correction(self):
        import real14 as r
        n=Network14();v=r.replay();r.exercise(n,*v)
        hint=n.cross_references()[0]
        n.confirm_reference(hint,**ACT)
        with self.assertRaises(ValueError):n.confirm_reference(hint,**ACT)
        n.file('36402',r.without_correction(v[0]))
        with self.assertRaises(ValueError):n.line_review('data.md#54')
        q=n.line_review('data.md#53')
        self.assertTrue(n.line_review('data.md#53',q['needed']-1)['over'])
        n.file('36402',v[0]['36402'])
        with self.assertRaises(ValueError):n.confirm_lines(q,**ACT)
