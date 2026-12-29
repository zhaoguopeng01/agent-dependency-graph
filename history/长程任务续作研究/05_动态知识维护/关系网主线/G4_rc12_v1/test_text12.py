"""Local document counterexamples. No tasks, model execution or evaluations."""
import unittest
from copy import deepcopy
from text12 import Text12, candidate_receipt, section_scopes, suggest
from network11 import Network11
from test_graph9 import doc, row

def parts(*lines):
    return [(chr(97+i), t, True) for i,t in enumerate(lines)]

def edge(a='a', b='b', kind='支撑', basis='原句'):
    return dict(src=a, dst=b, kind=kind, basis=basis)

def panel(p, groups):
    return [candidate_receipt(p, edges, str(i)) for i,edges in enumerate(groups)]

def engine(cls=Text12):
    net = cls()
    net.g.advance('01', [doc('d')], {k:row(k) for k in 'abc'}, {})
    return net

class Queue(unittest.TestCase):
    def setUp(self):
        self.n = engine()
        self.p = parts('记录。', '安排。', '其它。')
        self.two = [[edge()], [edge(kind='范围')]]
    def take(self, groups, threshold=1, bindings=None):
        return self.n.extract('doc','01',self.p,panel(self.p,groups),
                              bindings=bindings,threshold=threshold)
    def read(self):
        return self.n.discrepancy_read('doc')['items']
    def close(self, item):
        self.n.record_review('doc', item['ticket'], 'reviewer', 'read original')
    def restart(self):
        snapshot = self.n.checkpoint()
        self.n = Text12.restore(snapshot)
        self.assertEqual(self.n.checkpoint(),snapshot)
    def test_first_dispute_without_bindings(self):
        before = self.n.g.snapshot()
        result = self.take(self.two, 2)
        self.assertFalse(result['edges'])
        item, = self.read()
        self.assertEqual((item['kind'],item['reason']),('panel','type conflict'))
        self.assertEqual(item['changes'][0]['votes'],{'支撑':1,'范围':1})
        self.assertFalse(item['can_authorize'])
        self.restart()
        self.close(item)
        self.assertFalse(self.read())
        self.assertEqual(self.n.g.snapshot(),before)
        with self.assertRaises(ValueError): self.close(item)
    def test_identical_cache_hit_reopens_on_new_observation(self):
        self.take(self.two,2)
        old, = self.read()
        replay = self.take(self.two,2)
        self.assertTrue(replay['cache_hit'])
        with self.assertRaises(ValueError): self.close(old)
        self.restart()
        cur, = self.read()
        self.assertEqual(len(cur['changes']),2)
        self.close(cur)
        self.take(self.two,2)
        self.restart()
        with self.assertRaises(ValueError): self.close(cur)
        self.close(self.read()[0])
    def test_losing_ballots_change_without_edge_change(self):
        first = self.take([[edge()],[]],2)
        old, = self.read()
        self.assertEqual(old['reason'],'below threshold')
        second = self.take([[edge(basis='另一种理由')],[]],2)
        self.assertEqual(first['edges'],second['edges'])
        self.assertNotEqual(first['version'],second['version'])
        self.restart()
        with self.assertRaises(ValueError): self.close(old)
        self.assertIsNone(self.read()[0]['changes'][0]['ballots'][1][-1])
        self.take([[],[edge(basis='另一种理由')]],2)
        self.assertEqual(len(self.read()[0]['changes']),3)
    def test_drift_and_dispute_close_separately_preserve_priority(self):
        self.p = parts('记录。','依据a执行。')
        mapping = {'a':'a','b':'b'}
        self.take([[edge()]],bindings=mapping)
        self.take(self.two,2,mapping)
        impact, = self.n.impacts(iter(['a']))
        self.assertEqual(impact['tier'],'priority')
        items = self.read()
        self.assertEqual({x['kind'] for x in items},{'panel','drift'})
        self.assertEqual(set(impact['tickets']),{x['ticket'] for x in items})
        self.close(items[1])
        self.restart()
        self.close(items[0])
        self.assertEqual(self.n.impacts(['a'])[0]['tier'],'priority')
    def test_rule_masks_conflict(self):
        self.p = parts('登记。','依据a执行。')
        self.take([[]])
        self.take(self.two,2)
        self.assertEqual([x['reason'] for x in self.read()],['type conflict'])
    def test_current_state_required_even_without_new_extraction(self):
        self.take(self.two,2)
        old, = self.read()
        self.n.g.advance('01',[],{'b':row('b','pending')},{})
        with self.assertRaises(ValueError): self.close(old)
        now, = self.read()
        self.restart()
        self.close(now)
    def test_previous_approval_does_not_apply_to_other_state(self):
        self.take(self.two,2)
        old, = self.read()
        self.n.outstanding['doc']['diagnostic']['panel'][1]['edges'][0]['basis'] = 'changed'
        with self.assertRaises(ValueError): self.close(old)
        with self.assertRaises(ValueError): self.read()
    def test_inherited_raw_binding_change_still_has_reviewable_panel(self):
        self.take(self.two,2,{'a':'a'})
        old, = self.read()
        self.n.observe('doc','01',self.p,bindings={'a':'b'})
        self.assertTrue(self.n.backlog)
        now, = self.read()
        with self.assertRaises(ValueError): self.close(old)
        self.restart()
        self.close(now)
    def test_implicit_reuse_cannot_ignore_line_break_change(self):
        self.take(self.two,2)
        old, = self.read()
        self.p[0] = ('a','记录。',False)
        with self.assertRaises(ValueError): self.n.observe('doc','01',self.p)
        self.take(self.two,2)
        with self.assertRaises(ValueError): self.close(old)
        self.restart()
        self.close(self.read()[0])
    def test_change_of_draft_preserves_legacy_history_after_restart(self):
        self.take([[edge()]])
        self.p[2] = ('c','改变的第三项。',True)
        self.n.observe('doc','01',self.p)
        self.assertTrue(self.n.drafts['doc']['history'])
        self.restart()
        self.assertTrue(self.n.drafts['doc']['history'])
    def test_evidence_or_binding_change_retires_open_item(self):
        self.take(self.two,2,{'a':'a'})
        old, = self.read()
        self.take(self.two,2,{'a':'c'})
        self.assertTrue(self.n.backlog)
        with self.assertRaises(ValueError): self.close(old)
        next_item, = self.read()
        self.p[1] = ('b','新安排。',True)
        self.take([[]],bindings={'a':'c'})
        self.restart()
        self.assertFalse(self.read())
        self.assertEqual(len(self.n.backlog),2)
        with self.assertRaises(ValueError): self.close(next_item)
    def test_budget_is_atomic(self):
        self.take(self.two,2)
        index = self.n.discrepancy_read('doc')
        over = self.n.discrepancy_read('doc',index['needed']-1)
        self.assertEqual((over['items'], over['text'], over['tokens'],over['ticket']),([], '', 0,None))
        self.assertEqual(index,self.n.discrepancy_read('doc',index['needed']))
        for budget in (-1,True,1.0):
            with self.assertRaises(ValueError): self.n.discrepancy_read('doc',budget)
    def test_failed_panel_does_not_consume_observation(self):
        self.take(self.two,2)
        prev = self.n.checkpoint()
        receipts = panel(self.p,self.two)
        receipts[0]['edges'][0]['basis'] = 'stale'
        with self.assertRaises(ValueError):
            self.n.extract('doc','01',self.p,receipts)
        with self.assertRaises(ValueError):
            self.take([[]],bindings={'a':'unknown'})
        self.assertEqual(prev,self.n.checkpoint())
    def test_inputs_and_outputs_are_copies(self):
        receipts = panel(self.p,self.two)
        result = self.n.extract('doc','01',iter(self.p),iter(receipts),threshold=2)
        prev = self.n.checkpoint()
        receipts[0]['edges'].clear()
        result['diagnostic']['panel'].clear()
        self.read()[0]['changes'].clear()
        self.assertEqual(prev,self.n.checkpoint())
    def test_multiple_local_anchors_to_one_claim(self):
        self.take([[edge(),edge('c','b')],[]],2,{'a':'a','c':'a'})
        impacts = self.n.impacts(['a'])
        self.assertEqual({x['src'] for x in impacts},{'a','c'})
        self.assertEqual(len({x['disagreement'] for x in impacts}),2)
    def test_inherited_observe_does_not_fabricate_another_vote(self):
        self.take(self.two,2)
        item, = self.read()
        self.n.observe('doc','01',self.p)
        newer, = self.read()
        self.assertEqual(item['changes'],newer['changes'])
        self.assertNotEqual(item['ticket'],newer['ticket'])
        self.restart()
        self.close(newer)
    def test_checkpoint_rejects_mutation_preserves_subclass(self):
        class Branch(Text12):
            pass
        self.take(self.two,2)
        checkpoint = self.n.checkpoint()
        self.assertIsInstance(Branch.restore(checkpoint),Branch)
        altered = deepcopy(checkpoint)
        altered['data']['base'] = {}
        with self.assertRaises(ValueError): Text12.restore(altered)

class Sections(unittest.TestCase):
    def test_title_alone_never_links_first_fact_or_every_sentence(self):
        p = parts('## 仅供内部','样本已到。','存档。','## 另一段','独立事项。')
        old = engine(Network11).extract('note','01',p,panel(p,[[]]))
        self.assertTrue(old['edges'])
        self.assertTrue(old['diagnostic']['suggestions'])
        n = engine()
        result = n.extract('note','01',p,panel(p,[[]]))
        self.assertFalse(result['edges'])
        self.assertFalse(result['diagnostic']['suggestions'])
        self.assertFalse(n.text.affected('note',['a'],True))
        self.assertFalse(suggest(iter(p)))
        sec, = n.section_read('note')['items']
        self.assertEqual((sec['heading'],sec['start'],sec['stop']),('a',1,3))
        self.assertFalse(sec['can_authorize'])
        self.assertFalse(n.section_read('note',0)['items'])
        self.assertEqual(n.section_read('note'),Text12.restore(n.checkpoint()).section_read('note'))
    def test_nested_boundaries_and_conflict(self):
        p = parts('## 仅供内部','### 条款','准备记录。','### 对外发布','外发文本。','## 说明','余项。')
        first,second = section_scopes(p)
        self.assertEqual((first['start'], first['stop'], second['stop']), (1,5,5))
        self.assertIn('d',first['conflicts'])
    def test_legacy_restriction_still_stored_and_list_labels_retained(self):
        p = parts('## 未授权','样本稳定。','- **待核事项。') + [('d','** 项目另核。',False)]
        n = engine()
        n.observe('note','01',p)
        self.assertEqual(n.section_read('note')['count'],1)
        self.assertEqual([(e['src'],e['dst']) for e in suggest(p)],[('c','d')])
    def test_explicit_named_and_semantic_reverse_survive(self):
        p = parts('## 仅供内部','依据a执行。','最后一项。')
        n = engine()
        r = n.extract('note','01',p,panel(p,[[edge('c','a')]]))
        self.assertEqual({(x['src'],x['dst']) for x in r['edges']},{('a','b'),('c','a')})
        self.assertTrue(all(not x['can_authorize'] for x in r['edges']))
    def test_first_line_scope_and_ordinary_content(self):
        p = parts('设备交接（仅供内部使用）','准备试验。','若失败，停止测试。')
        self.assertEqual(section_scopes(p)[0]['level'],0)
        self.assertFalse(section_scopes(parts('记录。','内部报告。')))
        n = engine()
        n.observe_raw('note','01','## 仅供内部\n确认样品。\n## 其他\n登记。',epoch='1')
        self.assertEqual(n.section_read('note')['count'],1)

if __name__ == '__main__':
    unittest.main()
