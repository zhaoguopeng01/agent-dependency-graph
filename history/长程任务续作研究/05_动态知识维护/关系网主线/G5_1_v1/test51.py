import unittest
from unittest.mock import patch
from text51 import *
from vault51 import Vault
def mod(get):return get('x')%2
def child(get):return get('y')+5
def fallback(get):
    x=get('x')
    try:return x+get('new')
    except ValueError:return x
def make(q):
    return lambda get:get('x')+q

class Guarded(unittest.TestCase):
    def test_migration(self):
        old=G5();old.file('s','1');old.file('r','2','result',groups=[['s']])
        n=G51.restore(old.checkpoint())
        self.assertEqual(n.state_of('r'),old.state_of('r'))
        with self.assertRaises(ValueError):n.checked_value('r',{})
    def test_content_and_proof(self):
        n=G51();jobs={'y':mod,'z':child}
        r=n.compute_batch({'x':1},jobs,'v',pure={'z'})
        before=n.state_of('z')['version']
        r=n.compute_batch({'x':3},jobs,'v',pure={'z'})
        self.assertEqual(r['steps']['z']['mode'],'rebound')
        self.assertNotEqual(n.state_of('z')['version'],before)
        self.assertEqual(n.checked_value('z',r['versions']),6)
        r=n.compute_batch({'x':5},jobs,'v')
        self.assertEqual(r['steps']['z']['mode'],'computed')
        self.assertFalse(r['can_authorize'])
    def test_contract_and_helper(self):
        n=G51();r=n.compute_batch({'x':2},{'y':make(1)},'a')
        r2=n.compute_batch({'x':2},{'y':make(3)},'a')
        self.assertEqual(n.checked_value('y',r2['versions']),5)
        with self.assertRaises(ValueError):n.checked_value('y',r['versions'])
        self.assertIn('y',n.compute_batch({'x':2},{'y':make(3)},'b')['steps'])
    def test_changed_nested_helper(self):
        def make_job(v):
            def offset(x):return v+x
            def run(get):return offset(get('x'))
            return run
        n=G51()
        for x in [2,5]:
            stats=n.compute_batch({'x':1},{'y':make_job(x)},'fixed')
            self.assertEqual(n.checked_value('y',stats['versions']),x+1)
    def test_same_body_rule_switch(self):
        n=G51()
        jobs={'y':lambda g:2*g('x'),'z':child}
        n.compute_batch({'x':1},jobs,'r',pure=['z'])
        n.file('validation','ok','check',groups=[['z']])
        old=n.proofs['z']['digest']
        jobs['y']=lambda g:g('x')+g('x')
        result=n.compute_batch({'x':1},jobs,'r',pure=['z'])
        self.assertEqual(result['steps']['z']['mode'],'rebound')
        self.assertNotEqual(n.proofs['z']['digest'],old)
        jobs['y']=lambda g:2*g('x')
        self.assertEqual(n.compute_batch({'x':1},jobs,'r')['steps']['z']['mode'],'computed')
    def test_swallowed_error(self):
        n=G51()
        with self.assertRaises(ValueError):n.compute_batch({'x':2},{'y':fallback},'r')
        out=n.compute_batch({'x':2,'new':3},{'y':fallback},'r')
        self.assertEqual(n.checked_value('y',out['versions']),5)
    def test_partial(self):
        n=G51();r=n.compute_batch({'x':1},{'y':mod},'r')
        with self.assertRaises(ValueError):n.compute_batch({},{'y':mod},'r')
        n=G51.restore(n.checkpoint())
        with self.assertRaises(ValueError):n.checked_value('y',r['versions'])
        n.compute_batch({'x':3},{'y':mod},'r')
        self.assertEqual(n.checked_value('y',r['versions']),1)
    def test_unchecked_overwrite(self):
        n=G51();r=n.compute_batch({'x':1},{'y':mod,'z':child},'r')
        n.file('y','3','result',groups=[['x']])
        for k in ['y','z']:
            with self.assertRaises(ValueError):n.checked_value(k,r['versions'])
    def test_reject_wrong_offer(self):
        n=G51();r=n.compute_batch({'x':2},{'y':mod},'r',offers={'y':1})
        self.assertFalse(r['steps']['y']['accepted'])
        self.assertEqual(n.checked_value('y',r['versions']),0)
        self.assertFalse(n.compute_batch({'x':2},{'y':mod},'r',offers={'y':1})['steps']['y']['accepted'])
    def test_branch(self):
        n=G51()
        jobs={'y':lambda get:get('a' if get('flag') else 'b')}
        for f in [True,False]:
            n.compute_batch({'a':1,'b':2,'flag':f},jobs,'v')
            self.assertEqual(n.state_of('y')['inputs'],['a' if f else 'b','flag'])
    def test_no_fake_result_after_old_edit(self):
        n=G51();n.file('s','text')
        n.record_result('item','s:1',inputs=[['s']])
        n.record_result('item','text',inputs=[['s']])
        self.assertFalse(n.state_of('item#1')['current'])

class Words(unittest.TestCase):
    def setUp(self):
        self.n=G51();self.pub(1,'11\t10:05')
    def pub(self,at,line,complete=True):
        self.n.file('feed','ID\t开始\n'+line)
        self.n.publish_table('x',at,'feed',key='ID',fields=['开始'],complete=complete)
    def edit(self,text,decoder=memo):
        return self.n.record_edit('p',dict(file='p',mode='set',text=text),scope='x',decoder=decoder)
    def test_same_id(self):
        self.assertEqual(memo('见#11 开始 09:50')[0][0],'11')
        self.assertFalse(memo('#11-A 10:05'))
        self.assertFalse(memo('#11 26:50')[0][1])
        self.assertFalse(memo('#11 不再按10:05出发')[0][1])
    def test_conflicting(self):
        self.edit('#11 10:00')
        self.assertTrue(self.n.trace_hint('p','11')['needs_review'])
        self.pub(2,'11\t11:00')
        self.edit('#11 10:00')
        self.assertEqual(self.n.next_checks('p')['object_pending']['p'][0]['reason'],'mismatch')
    def test_absent(self):
        self.pub(2,'12\t10:00',False)
        self.edit('#11 10:00')
        self.assertEqual(self.n.object_pending('p')[0]['reason'],'unknown')
        self.pub(3,'12\t10:00')
        self.edit('#11 10:00')
        self.assertEqual(self.n.object_pending('p')[0]['reason'],'unlisted')
    def test_ambiguity(self):
        self.pub(2,'11\t10:05\n11\t11:05')
        self.edit('#11 10:05')
        self.assertTrue(self.n.trace_hint('p','11')['needs_review'])
    def test_scope(self):
        self.edit('#11 10:05')
        self.n.file('feed-2','ID\t开始\n11\t08:15')
        self.n.publish_table('second',1,'feed-2',key='ID',fields=['开始'])
        self.assertFalse(self.n.trace_hint('p','11')['needs_review'])
        with self.assertRaises(ValueError):self.pub(1,'11\t10:00')
        with self.assertRaises(ValueError):self.n.object_review('p')
    def test_parse_failure(self):
        self.edit('#11 10:05')
        with self.assertRaises(ValueError):self.edit('11,invalid',roster)
        restored=G51.restore(self.n.checkpoint())
        self.assertEqual(restored.next_checks('p')['object_pending']['p'][0]['reason'],'unmapped')
    def test_inherited_review(self):
        self.edit('#11 10:05')
        self.pub(2,'11\t11:05')
        self.assertEqual(self.n.next_checks('p')['object_reviews']['p'][0]['changed'],['开始'])
        self.assertFalse(self.n.trace_hint('p','11')['can_authorize'])

class Persistence(unittest.TestCase):
    def test_body_corruption(self):
        s=Vault();n=G51();v=n.compute_batch({'x':3},{'y':mod},'q')['versions'];root=s.commit(n)
        s.pool[n._heads['x']['body']]=b'"corrupt"'
        with self.assertRaises(ValueError):s.restore(root).checked_value('y',v)
        with self.assertRaises(ValueError):s.restore(root,audit=True)
    def test_manifest_tamper(self):
        s=Vault();n=G51();root=s.commit(n);s.pool[root]+=b' '
        with self.assertRaises(ValueError):s.restore(root)
    def test_old_checkpoint(self):
        n=G51();v=Vault();n.file('a','1');a=v.commit(n)
        n.file('a','2');b=v.commit(n)
        self.assertEqual(v.restore(a)._body14('a'),'1')
        self.assertEqual(v.restore(b)._body14('a'),'2')
        with self.assertRaises(ValueError):v.commit(v.restore(a))
    def test_claims(self):
        from test_guard14 import start,check,ACT
        n,_=start(cls=G51)
        n.file('a','1');n.file('r','2','result',groups=[['a']],claims=['a'])
        store=Vault();q=store.restore(store.commit(n))
        self.assertEqual(q.checkpoint(),n.checkpoint())
        self.assertFalse(q.g.resolve('a','do')['can_authorize'])
        q.confirm_file(q.file_review('r'),**ACT)
        check(q.g,'a')
        q.file('a','3')
        self.assertFalse(q.g.resolve('a','do')['can_authorize'])
if __name__=='__main__':unittest.main()
