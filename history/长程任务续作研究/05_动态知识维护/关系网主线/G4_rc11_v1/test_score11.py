"""Offline self-checks. Do not use new extractions here."""
import unittest
from copy import deepcopy
import score11 as s


class Score11(unittest.TestCase):
    def test_old_records(self):
        record=s.read(s.RC10/'edges_result.json')
        result=s.score(s.archived())
        for k,old in [('semantic','rc6_semantic'),('priority','priority'),('reviewable','rc10_reviewable'),('all','all')]:
            r=result['lanes'][k]
            for name in ('directions','confirmed_ref','ambiguous_ref','distant_ref','checked'):
                self.assertEqual(r[name],record['lanes'][old][name])
            self.assertEqual(sum(r['checked'].values()),r['directions'])
            self.assertEqual(r['confirmed_ref']+len(r['missed_ref']),64)
            self.assertEqual(r['reverse_only'],r['reverse_also_reference']+r['reverse_not_confirmed'])
        self.assertEqual(result['events']['counts'],{'影响':40,'无影响':12,'关系不成立':1,'未判':0})
        self.assertEqual(result['events']['old_rc7r1_symmetric_diff'],0)
        self.assertEqual(result['lanes']['semantic']['reverse_also_reference'],1)

    def test_reorder(self):
        first=s.archived();rev={k:list(reversed(v)) for k,v in first.items()}
        self.assertEqual(s.score(first),s.score(rev))
        triple=s.stability([first,rev,first])
        self.assertEqual(triple['lanes']['semantic']['same_kind_all'],93)
        self.assertEqual(triple['lanes']['semantic']['reference_frequency'],{'0':7,'1':0,'2':0,'3':57})
        self.assertEqual(triple['events']['mean_pairwise'],1)
        self.assertEqual(triple['events']['confirmed_all'],40)
        self.assertEqual(triple['lanes']['reviewable']['confirmed_all'],58)

    def test_unknown_direction(self):
        samples={k:[] for k in s.DOCS}
        samples['9']=[dict(src='2@0',dst='2@263',kind='指代',basis='局部检查')]
        res=s.score(samples)['lanes']['semantic']
        self.assertEqual(res['directions'],1)
        self.assertEqual(res['checked'],{'明确':0,'模糊':0,'不成立':0,'未判':1})
        self.assertEqual(res['unjudged'],[['9','2@0','2@263']])

    def test_malformed(self):
        x=s.archived()
        y=deepcopy(x);del y['wrong2']
        with self.assertRaises(ValueError):s.score(y)
        y=deepcopy(x);y['9'].append(y['9'][0])
        with self.assertRaises(ValueError):s.score(y)
        for invalid in (dict(src='absent'),dict(kind='missing'),dict(basis=''),dict(src=x['9'][0]['dst'])):
            y=deepcopy(x);y['9'][0].update(invalid)
            with self.assertRaises(ValueError):s.score(y)
        with self.assertRaises(ValueError):s.stability([x])

    def test_flip_vs_both(self):
        a=('x','1','2');b=('x','2','1');c=('x','2','3')
        out=s._stability([{a},{b},{a,b}],{a,c})
        self.assertEqual(out['intersection'],0)
        self.assertEqual(out['union'],2)
        self.assertEqual(out['reference_frequency'],{'0':1,'1':0,'2':1,'3':0})
        self.assertEqual([p['flips'] for p in out['pairwise']],[1,0,0])
        self.assertEqual(out['never_reference'],[list(c)])
        self.assertEqual(out['unstable_reference'],[list(a)])
        r=s._metrics({b},{a},set(),set(),{})
        self.assertEqual((r['confirmed_ref'],r['reverse_only'],r['reverse_also_reference']),(0,1,0))

    def test_empty(self):
        r=s._stability([set(),set(),set()],{('x','1','2')})
        self.assertIsNone(r['jaccard'])
        self.assertIsNone(r['mean_pairwise'])
        self.assertEqual(r['confirmed_all'],0)
        self.assertEqual(r['reference_frequency'],{'0':1,'1':0,'2':0,'3':0})

if __name__=='__main__':
    unittest.main()
