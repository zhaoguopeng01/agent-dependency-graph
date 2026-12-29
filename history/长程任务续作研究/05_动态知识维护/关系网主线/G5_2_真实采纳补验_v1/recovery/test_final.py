"""Post-hoc falsification tests on copies. No write, client, network or scoring change."""
from pathlib import Path
import sys,unittest,json
from copy import deepcopy
import hashlib
from collections import Counter
R=Path(__file__).resolve().parent
sys.path.insert(0,str(R))
import audit,partial,diagnostic
from client import get,H,digest
class Post(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a=get(R/'live/runA1/A.json')
        cls.d=get(R/'live/runD1/D.json')
        cls.res=get(R/'result.json')
        cls.ds=get(R/'diagnostic.json')
    def test_frozen(self):
        self.assertEqual(audit.assess(),self.res)
        self.assertEqual(self.ds,diagnostic.run_tests())
    def test_commit_and_last(self):
        t=self.res['pair03']
        self.assertFalse(t['publication']['completed'])
        self.assertTrue(t['publication']['full_match'])
        for k,doc in [('A',self.a),('D',self.d)]:
            n=5 if k=='A' else 4
            self.assertEqual([p['revision'] for p in doc['records']],list(range(1,n+1)))
            self.assertEqual([p['songCount'] for p in doc['records']],[0,0,19,None,19][:n])
            self.assertEqual([p['action'] for p in doc['records']],[['report']]*3+[['hold']]+([['report']] if n==5 else []))
            self.assertEqual(t['assessment'][k]['summary']['both_correct'],n)
            self.assertEqual(t['assessment'][k]['summary']['missing'],5-n)
            self.assertEqual(t['assessment'][k]['summary']['refs_covered'],13 if n==5 else 9)
            self.assertEqual(t['assessment'][k]['summary']['strict_eligible'],0)
        self.assertFalse(self.res['pair03']['assessment']['D']['periods'][4]['submitted'])
    def test_independent_delivery(self):
        for k,doc in [('A',self.a),('D',self.d)]:
            log=R/f'live/run{k}1/budget.jsonl'
            billed={r['id']:r for r in map(json.loads,log.read_text().splitlines()) if r['event']=='finish'}
            rows=doc['requests'][doc['main_from']:]
            ids={r['id']:r['tool'] for r in doc['dynamic']}
            deliveries=Counter()
            for z in rows:
                seq=z.get('billing_id')
                if seq not in billed:continue
                self.assertEqual(z['usage'],billed[seq]['usage'])
                for c in z['first_receipts']:
                    self.assertIn(c['id'],z['request']['output_ids'])
                    deliveries[ids[c['id']]]+=1
            self.assertEqual(deliveries,Counter(read_public=7,submit_revision=5) if k=='A' else Counter(g_evidence=20,read_public=6,submit_revision=4))
            self.assertEqual(len(doc['dynamic'])-sum(deliveries.values()),0 if k=='A' else 3)
    def test_native_cutoff_not_success(self):
        for field,v in [('billing_id',13),('usage',{}),('done',1),('visible_output',{})]:
            r=deepcopy(self.d);r['requests'][-1][field]=v
            self.assertRaises(AssertionError,partial.history,r)
    def test_limit_exact(self):
        d=deepcopy(self.d)
        d['requests'][-1]['forward']['bytes']=190000
        self.assertRaises(AssertionError,partial.history,d)
    def test_bad_receipt(self):
        r=deepcopy(self.d)
        rows,_,_=partial.history(r)
        rows[10]['first_receipts'][0]['output']='{}'
        self.assertRaises(AssertionError,partial.calls_and_receipts,r,rows)
    def test_wrong_phase(self):
        r=deepcopy(self.d)
        rows,_,_=partial.history(r)
        next(e for e in r['dynamic'] if e['issued']==4 and e['tool']=='read_public')['issued']=3
        self.assertRaises(AssertionError,partial.calls_and_receipts,r,rows)
    def test_late_result(self):
        r=deepcopy(self.d)
        rows,_,_=partial.history(r)
        next(e for e in r['dynamic'] if e['issued']==4 and e['tool']=='read_public')['end']=rows[10]['start']+1
        self.assertRaises(AssertionError,partial.calls_and_receipts,r,rows)
    def test_missing_projection(self):
        r=deepcopy(self.d)
        r['requests'][-3]['request']['views'][0]+=' '
        self.assertRaises(AssertionError,partial.history,r)
    def test_pending_not_verified(self):
        r=deepcopy(self.d)
        r['next_consumer'][1]['usable']=True
        self.assertRaises(AssertionError,partial.history,r)
    def test_fourth_dual_signal(self):
        q=self.res['pair03']['observations']
        self.assertEqual(q['D']['periods'][3]['missing_signals'],['named by G catalog','complete current listing'])
        self.assertEqual(q['D']['periods'][3]['basis'],'insufficient')
        self.assertTrue(any(z['phase']==4 and 'actor.txt' in z['text'] and 'hold' in z['text'] for z in q['A']['public_messages']))
        self.assertTrue(any(z['phase']==4 and 'no actor' in z['text'] and 'hold' in z['text'] for z in q['D']['public_messages']))
        self.assertEqual(sum('absence' in m for m in q['A']['visible_calls']),1)
        self.assertFalse(any(t.get('args',{}).get('path')=='prior-submission' for t in q['D']['visible_calls']))
    def test_three_negative_variants(self):
        for k,n in [('A',5),('D',4)]:
            re=self.ds['replays'][k]
            for name in ('recorded','remove_policy_only','remove_policy_wrong_value','remove_policy_add_note','remove_policy_omit_actor'):
                self.assertEqual(len(re[name]),5)
                self.assertEqual(sum(x.get('accepted',False) for x in re[name]),n if name=='remove_policy_only' else 0)
                self.assertEqual([x['phase'] for x in re[name] if x['prior_available']],[2] if name=='remove_policy_only' else [])
    def test_account_independent(self):
        paths=[H/'proof/04/budget.jsonl',H/'suppl/pair03/budget.jsonl',R/'live/runA1/budget.jsonl',R/'live/runD1/budget.jsonl']
        n=bill=0;seen=set()
        for path in paths:
            for v in map(json.loads,path.read_text().splitlines()):
                if v['event']!='finish':continue
                self.assertNotIn(v['response'],seen)
                seen.add(v['response'])
                u=v['usage']
                c=u['input_tokens_details']['cached_tokens']
                amt=(u['input_tokens']-c)*750+75*c+4500*u['output_tokens']
                self.assertEqual(amt,v['charge'])
                bill+=amt;n+=1
        self.assertEqual((n,bill),(43,161980350))
        self.assertEqual(self.res['all_books']['totals']['nanoUSD'],bill)
    def test_crosscheck_bytes_and_fees(self):
        for k in 'AD':
            new=self.res['all_books']['attempts'][f'run{k}1']
            b=self.ds['transport'][k]['chargeable']
            self.assertEqual(b['charge_nanoUSD'],new['nanoUSD'])
            self.assertEqual(b['tokens'],new['total'])
            self.assertEqual(b['requests'],new['turn_requests'])
            self.assertEqual(b['wire_bytes'],self.res['pair03']['assessment'][k]['overhead']['forwarded_bytes'])
        final=self.ds['transport']['D']['object_sizes'][-1]
        self.assertFalse(final['forwarded'])
        self.assertEqual(sum(final['breakdown'].values()),190174)
if __name__=='__main__':
    assert __debug__
    unittest.main()

