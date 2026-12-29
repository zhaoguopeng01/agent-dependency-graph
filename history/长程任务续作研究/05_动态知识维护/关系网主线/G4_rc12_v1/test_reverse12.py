"""Synthetic checks, independent of archives and judgment labels."""
from copy import deepcopy
import unittest
from reverse12 import screen


def parts(*rows):
    return [(k,t,True) for k,t in zip('ABCDEFGH',rows)]


def edge(a,b,tier='review'):
    return dict(src=a,dst=b,tier=tier,can_authorize=False)


class ReverseTests(unittest.TestCase):
    def setUp(self):
        self.p=parts('甲树木朝南','丙树木向北','向北找水','沿途补水','找水进林','再向北','林中树木')
        self.e=[edge('A','B'),edge('C','D'),edge('B','C'),edge('A','E'),
                edge('D','E'),edge('E','F','priority'),edge('G','F','context')]

    def test_capped_and_matched(self):
        old=deepcopy((self.p,self.e))
        for budget in range(6):
            a=screen(self.p,self.e,budget=budget)
            b=screen(self.p,self.e,budget=budget,graph_only=True)
            self.assertEqual(len(a),budget)
            self.assertEqual(len(a),len(b))
            self.assertEqual(len({(r['src'],r['dst']) for r in a}),len(a))
            self.assertTrue(all(r['can_authorize'] is False for r in a+b))
            self.assertTrue(all(r['lane']=='risk' for r in b))
            risks=[x for x in a if x['lane']=='risk']
            self.assertEqual(risks,b[:len(risks)])
            self.assertLessEqual(len(a)-len(risks),budget//2)
            self.assertEqual(a,screen(iter(self.p),reversed(self.e),budget=budget))
        self.assertEqual(old,(self.p,self.e))

    def test_change_of_context(self):
        a=screen(self.p,self.e)
        self.assertEqual((a[0]['src'],a[0]['dst']),('A','B'))
        self.assertIn('修饰',a[0]['basis'])

    def test_two_step_is_prompt_only(self):
        a=screen(parts('太阳','寒风','河谷'),[edge('A','B'),edge('B','C')])
        self.assertEqual([(r['src'],r['dst']) for r in a if r['lane']=='extra'],[('A','C')])

    def test_context_edges_are_neither_new_nor_active(self):
        e=[edge('A','B','context'),edge('B','A','context')]
        self.assertEqual(screen(self.p[:2],e),[])

    def test_numerals_and_key_names(self):
        p=parts('1999','1999','2002')
        self.assertEqual(screen(p,[]),[])
        remap={k:'ZZ'+str(len(self.p)-i) for i,(k,*_) in enumerate(self.p)}
        other=screen([(remap[k],t,n) for k,t,n in self.p],
            [edge(remap[r['src']],remap[r['dst']],r['tier']) for r in self.e])
        self.assertEqual(other,[dict(r,src=remap[r['src']],dst=remap[r['dst']]) for r in screen(self.p,self.e)])

    def test_missing_cue_and_empty(self):
        self.assertEqual(screen([],[]),[])
        self.assertEqual(screen(parts('孤立'),[]),[])
        a=screen(parts('desert sand','sand storm'),[])
        self.assertTrue(a and all(r['lane']=='extra' and not r['can_authorize'] for r in a))

    def test_invalid_records(self):
        for e in (edge('A','A'),edge('A','Z'),edge('A','B','live'),dict(edge('A','B'),can_authorize=True)):
            with self.assertRaises(ValueError):screen(self.p,[e])
        with self.assertRaises(ValueError):screen(self.p,self.e*2)
        with self.assertRaises(ValueError):screen(self.p*2,self.e)
        for v in (True,-1,6,3.5):
            with self.assertRaises(ValueError):screen(self.p,self.e,budget=v)


if __name__=='__main__':
    unittest.main()
