"""Material regression and negative controls, using immutable development cases."""
from copy import deepcopy
import unittest
from audit_layout12 import source, edited, _physical
from selective12 import Review, rebuild_visible
from network11 import Network11
from local12 import P11, read


class Layout12Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.n, cls.s, cls.p = source(2)
        cls.cold = cls.n.review_read(cls.s, cls.p)
        cls.ctx = dict(reader='审读 A', generation=3)
        cls.cache = cls.n.retain(cls.s, cls.p, cls.cold, **cls.ctx)
        cls.q = edited(cls.p, [cls.cold['held'][0]])

    def update(self, pages, **kwargs):
        settings = dict(self.ctx, visible=self.cold)
        settings.update(kwargs)
        return self.n.update_visible(self.s, pages, self.cache, **settings)

    def test_default_and_controls(self):
        frozen = read(P11/'layouts.lock.json')['evidence']
        for t in (2, 6):
            n, s, p = source(t)
            self.assertEqual(s.identity, frozen[str(t)]['directory']['sha'])
            for mode, info in frozen[str(t)].items():
                other = n.prepare(s.z, 3, mode=mode)
                self.assertEqual(other.identity, info['sha'])
                self.assertEqual(other.rebuild(), s.plan['tasks'][0])
            self.assertRaises(ValueError, n.prepare, s.z, 1, mode='invalid')

    def test_directory_before_and_after(self):
        n, s, p = source(2)
        z = s.z
        z.index += '错误标题'
        # A pre-existing display error can pass the parent guard on a cold plan.
        parent = Network11(n.g, n.d)
        self.assertIn(z.index, parent.prepare(z, 3, mode='directory').views[0]['text'])
        for method, args in ((n.route.plan, (z, n.g)), (n.prepare, (z, 3)),
                             (n.tick, (z,)), (n.review_read, (s, p)),
                             (n.commit_pending, (s, p))):
            with self.assertRaisesRegex(ValueError, 'directory drift'):
                method(*args)

    def test_arrival_and_original(self):
        n, s, p = source(2)
        s.z.s._new = s.z.s._new[::-1]
        self.assertRaisesRegex(ValueError, 'directory order', n.prepare, s.z, 3)
        n, s, p = source(6)
        s.z.new.append(s.z.new[0])
        self.assertRaisesRegex(ValueError, 'directory order', n.prepare, s.z, 3)
        n, s, p = source(6)
        s.z.s._header[s.z.new[0]] += '旧标题'
        self.assertRaises(ValueError, n.review_read, s, p)

    def test_reader_visibility(self):
        expected = dict(self.n.review_read(self.s, self.q), mode='full')
        for wrong in (dict(reader='审读 B'), dict(reader=''), dict(generation=4),
                      dict(generation=True), dict(generation=None), dict(visible=None),
                      dict(visible=dict(self.cold, text=self.cold['text'][:-1])),
                      dict(visible=dict(self.cold, ticket='')), dict(visible=dict(self.cold, view={})),
                      dict(visible=dict(self.cold, obligations=object()))):
            self.assertEqual(self.update(self.q, **wrong), expected)
        self.assertEqual(self.n.update_visible(self.s, self.q, self.cache), expected)
        self.assertRaises(ValueError, self.n.retain, self.s, self.p, self.cold, reader='A', generation=True)

    def test_fallback_can_be_read_again(self):
        full = self.update(self.q, generation=4)
        cache = self.n.retain(self.s, self.q, full, reader='审读 A', generation=4)
        result = self.n.update_visible(self.s, self.q, cache, reader='审读 A', generation=4, visible=full)
        self.assertEqual(result['mode'], 'unchanged')
        self.assertEqual(result['tokens'], 0)
        self.assertFalse(result['can_authorize'])
        self.assertEqual(result['retained'], self.cold['held'])

    def test_restart_and_version(self):
        for t in (2, 6):
            n, s, p = source(t)
            current = n.update_visible(s, p, self.cache, visible=self.cold, **self.ctx)
            self.assertEqual(current, dict(n.review_read(s, p), mode='full'))
        first = self.n.prepare(self.s.z, 3, mode='first')
        current = self.n.update_visible(first, self.p, self.cache, visible=self.cold, **self.ctx)
        self.assertEqual(current, dict(self.n.review_read(first, self.p), mode='full'))

    def test_order_or_page_and_use(self):
        for i, j in [(0, 1), (2, 3)]:
            q = deepcopy(self.q)
            q[0][i], q[0][j] = q[0][j], q[0][i]
            self.assertEqual(self.update(q), dict(self.n.review_read(self.s, q), mode='full'))
        q = deepcopy(self.q)
        q[0].append(q[1].pop(0))   # flattened order preserved, page boundary moved
        self.assertEqual(self.update(q), dict(self.n.review_read(self.s, q), mode='full'))
        q = deepcopy(self.q)
        q[1], q[2] = q[2], q[1]
        self.assertEqual(self.update(q), dict(self.n.review_read(self.s, q), mode='full'))

    def test_change_hidden_or_other_fields(self):
        for field in ('key', 'scope', 'text', 'use', 'state', 'requires', 'evidence'):
            q = deepcopy(self.q)
            row = next(x for x in q[0] if x['key'] not in self.cold['current'])
            if field == 'state':
                row[field] = 'pending' if row[field] == 'valid' else 'valid'
            elif field == 'requires':
                row[field] = [[q[0][0]['key']]]
            elif field == 'evidence':
                row[field] = q[0][0][field]
            else:
                row[field] += ' hidden'
            self.assertEqual(self.update(q), dict(self.n.review_read(self.s, q), mode='full'))
        q = deepcopy(self.q)
        next(x for x in q[1] if x['requires'] and len(x['requires'][0]) > 1)['requires'][0].reverse()
        self.assertEqual(self.update(q)['mode'], 'full')
        q = deepcopy(self.q)
        q[0][0] = dict(reversed(list(q[0][0].items())))
        self.assertEqual(self.update(q)['mode'], 'full')

    def test_multiedit_including_visible_peer(self):
        peer = next(k for k in self.cold['current'] if k not in self.cold['held'])
        changed = {peer, self.cold['held'][0]}
        q = edited(self.p, changed)
        next(x for x in sum(q, []) if x['key'] == peer)['use'] += '\n["同批前提"]\u2028'
        before = self.n.g.snapshot()
        answer = self.update(q)
        self.assertEqual(answer['mode'], 'patch')
        self.assertEqual(rebuild_visible(self.cold, answer['text'], self.s.z.words),
                         self.n.review_read(self.s, q)['text'])
        expected = sorted(k for k, v in Review(self.n, self.s, q).reach.items() if changed & v)
        self.assertEqual(answer['requested'], expected)
        self.assertEqual(answer['held'], self.cold['held'])
        self.assertFalse(answer['can_authorize'])
        self.assertFalse(self.n.apply(self.s, q)['applied'])
        self.assertEqual(before, self.n.g.snapshot())
        self.assertRaises(ValueError, self.n.retain, self.s, q, answer, **self.ctx)

    def test_budget(self):
        size = self.update(self.q)['needed']
        enough = self.update(self.q, limit=size)
        self.assertEqual(enough['mode'], 'patch')
        blocked = self.update(self.q, limit=size-1)
        self.assertEqual(blocked['text'], '')
        self.assertEqual(blocked['retained'], [])
        self.assertEqual(blocked['unresolved'], self.cold['held'])
        self.assertNotIn('reconstructed', blocked)
        self.assertRaises(ValueError, self.update, self.q, limit=False)
        for call in (lambda: self.update(self.q, reader='other', limit=1),
                     lambda: self.n.review_read(self.s, self.p, 1),
                     lambda: self.n.reread(self.s, self.p, self.cold['held'][:1], 1)):
            out = call()
            self.assertTrue(out['over'] and out['unresolved'])
            self.assertFalse(out['text'] or out['tokens'] or out['can_authorize'])

    def test_read_union_includes_adverse(self):
        review = Review(self.n, self.s, self.p)
        keys = [k for k, v in review.obligations.items() if v['adverse']]
        self.assertTrue(keys)
        result = self.n.reread(self.s, self.p, iter(keys))
        _physical(result, review)
        self.assertTrue(result['deferred'])
        self.assertIn(self.s.z.render({'36272': None}), result['text'])
        self.assertRaises(ValueError, self.n.retain, self.s, self.p, result, **self.ctx)
        self.assertEqual(self.n.reread(self.s, self.p, reversed(self.cold['held'])), self.cold)

    def test_invalid_cases(self):
        k = self.cold['held'][0]
        for wrong in (k, None, [], [k, k], ['unknown']):
            self.assertRaises(ValueError, self.n.reread, self.s, self.p, wrong)
        q = deepcopy(self.q)
        q[0][0]['requires'] = [[q[-1][-1]['key']]]
        blocked = self.update(q)
        self.assertIn(q[0][0]['key'], blocked['unresolved'])
        self.assertFalse(blocked['text'] or blocked['can_authorize'])
        q[0][0]['requires'] = [[k, k]]
        self.assertRaises(ValueError, self.update, q)
        empty = self.update([[] for _ in q])
        self.assertEqual(empty['mode'], 'full')
        self.assertFalse(empty['text'] or empty['held'] or empty['can_authorize'])


if __name__ == '__main__':
    unittest.main()
