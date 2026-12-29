"""Executable regression and counterexamples for the G4-rc9 storage path."""
from pathlib import Path
from itertools import product
import json
import unittest
from graph9 import Graph9

def doc(i, t='01', **kw):
    return dict(id=i, utc=t, title='report '+i, body='value '+i+'\nother', **kw)


def row(k, state='valid', source='d', **kw):
    return dict(dict(key=k, text=k, state=state, scope='experiment', use='act',
                     evidence=[source+':1'], pins={source:[1]}, time='01'), **kw)


def seed(keys='abcdef', groups=None):
    g = Graph9()
    g.advance('01', [doc('d')], {k:row(k) for k in keys},
              {'c':[['a','b']], 'd':[['c']], 'f':[['a','b'],['e']]} if groups is None else groups)
    return g


class Core(unittest.TestCase):
    def test_affected_and_chain(self):
        g = seed()
        self.assertEqual(g.affected(['d']), set('abcdef'))
        self.assertEqual(g.affected([], ['a']), set('acdf'))
        out = g.advance('02', [], {'a':row('a','revoked')}, {})
        self.assertEqual(set(out['evaluated']), set('acdf'))
        self.assertEqual(set(out['opened']), {'c','d'})
        self.assertEqual(g.resolve('f','report')['support'], ['e'])
        self.assertEqual(g.resolve('d','report')['use'], '')
        out = g.advance('03', [], {'a':row('a')}, {})
        self.assertEqual(set(out['closed']), {'c','d'})
        self.assertFalse(g.pending)
        self.assertEqual(g.resolve('d','report')['support'], ['c'])

    def test_independent_truth_table(self):
        # Two full alternative pairs. Never mix a partial proof from each.
        for vals in product(('valid','revoked','pending'), repeat=4):
            g=seed('abcdef',{'e':[['a','b'],['c','d']], 'f':[['e']]})
            g.advance('02', [], {k:row(k,v) for k,v in zip('abcd',vals)}, {})
            expected = vals[:2] == ('valid','valid') or vals[2:] == ('valid','valid')
            for key in 'ef':
                self.assertEqual(g.resolve(key,'work')['state']=='valid',expected, vals)

    def test_no_unsupported_cycles_or_missing(self):
        g=seed('abcd',{'b':[['c']], 'c':[['b']], 'd':[['missing']]})
        self.assertEqual(set(g.pending),set('bcd'))
        g=seed('abc',{'b':[['c'],['a']], 'c':[['b']]})
        self.assertEqual(g.resolve('c','x')['state'],'valid')
        g.advance('02',[],{'a':row('a','pending')},{})
        self.assertEqual(set(g.pending),set('abc'))

    def test_copy_on_write_and_cache(self):
        g=seed()
        self.assertFalse(any(k.startswith('use:') for _,k in g.net.fields))
        for _ in range(4):
            self.assertFalse(g.resolve('a','read')['hit'])
        first=g.resolve('d','read')
        self.assertEqual(len(first['proof']),4)
        self.assertFalse(first['hit'])
        self.assertFalse(g.resolve('d','read')['hit'])
        visits=g.stats['proof_visits']
        second=g.resolve('d','read')
        self.assertTrue(second['hit'])
        self.assertEqual(g.stats['proof_visits'],visits)
        second['proof'].clear()
        self.assertEqual(len(g.resolve('d','read')['proof']),4)
        self.assertFalse(g.resolve('d','other')['hit'])
        g.advance('02',[],{'e':row('e','pending')},{})
        self.assertTrue(g.resolve('d','read')['hit'])
        g.advance('03',[],{'a':row('a',text='corrected')},{})
        self.assertEqual(g.stats['invalidated'],1)
        self.assertFalse(g.resolve('d','read')['hit'])
        self.assertEqual(g.resolve('d','read')['state'],'pending')

    def test_reference_replacement_and_scope(self):
        g=seed()
        for _ in range(2):
            g.resolve('d','read')
        g.advance('02',[doc('e','02')],{'a':row('a',source='e')},{})
        self.assertNotIn('a',g.affected(['d']))
        self.assertIn('a',g.affected(['e']))
        x=g.resolve('d','read')
        self.assertEqual(x['state'],'valid')
        self.assertFalse(x['hit'])
        self.assertEqual(x['proof'][2]['pins'],{'e':[1]})
        g.advance('03',[],{'a':row('a',source='e',scope='changed')},{})
        self.assertEqual(g.table['d']['state'],'pending')
        self.assertEqual(g.net.card(('claim','a'), 1)[3],['d'])
        self.assertEqual(g.net.card(('claim','a'), 2)[3],['e'])

    def test_per_use_reads(self):
        g=Graph9()
        g.advance('01',[doc('d')],dict(a=row('a'), b=row('b',reads={'a':['text']}),
                  c=row('c',reads={'a':['text','use']})), {'b':[['a']], 'c':[['a']]})
        g.advance('02',[],{'a':row('a',use='revised')},{})
        self.assertEqual(set(g.pending),{'c'})

    def test_task_conditional_alternatives(self):
        g=Graph9()
        g.advance('01',[doc('d')],dict(a=row('a',purposes=['X']), b=row('b',purposes=['Y']),
                  c=row('c'), d=row('d')), {'c':[['a'],['b']], 'd':[['c']]})
        for purpose, source in (('X','a'), ('Y','b')):
            self.assertEqual(g.resolve('c',purpose)['support'],[source])
            self.assertEqual(g.resolve('d',purpose)['proof'][-1]['key'],source)
        self.assertEqual(g.resolve('d','Z')['state'],'pending')
        self.assertEqual(g.resolve('d','Z')['use'],'')
        self.assertFalse(g.pending)

    def test_premise_loss_and_explicit_replacement(self):
        g=seed('abc',{'c':[['a']]})
        g.advance('02',[],{'c':row('c')},{'c':[]})
        self.assertIn('c',g.pending)
        self.assertEqual(g.rules['c'],[['a']])
        g.advance('03',[],{'c':row('c',prior_requires=[['a']],rule_review='independent check')},
                  {'c':[['b']]})
        self.assertNotIn('c',g.pending)
        self.assertNotIn('c',g.affected([], ['a']))
        self.assertIn('c',g.affected([], ['b']))

    def test_expiration_clears_cache_without_arrivals(self):
        g=Graph9()
        rows=dict(a=row('a',**{'from':'02','until':'04'}), b=row('b'), c=row('c'))
        g.advance('01',[doc('d')],rows,{'c':[['a','b']]})
        self.assertEqual(g.table['a']['state'],'future')
        g.advance('02',[],{},{})
        self.assertEqual(g.resolve('c','x')['state'],'valid')
        g.resolve('c','x')
        g.advance('03',[],{},{})
        self.assertTrue(g.resolve('c','x')['hit'])
        g.advance('04',[],{},{})
        self.assertEqual(g.table['a']['state'],'revoked')
        self.assertEqual(g.resolve('c','x')['state'],'pending')
        self.assertFalse(g.cache)

    def test_authority_deadlines_rank_veto_and_identity(self):
        def rule(k, rank=1, decision='a', **other):
            return dict({'id':k,'rank':rank,'scope':'experiment','from':'01','decision':decision},**other)
        def status(claims, groups, alias=False):
            g=Graph9()
            a=row('a', pins={'d':[1],'e':[1]}, authority=dict(claims=claims,groups=groups))
            docs=[doc('d'),doc('e',origin='d') if alias else doc('e')]
            g.advance('01',docs,{'a':a},{})
            return g.resolve('a','work')['state']
        pair=[['d'],['e']]
        self.assertEqual(status([rule('d'),rule('e',decision='other')],pair),'pending')
        self.assertEqual(status([rule('d'),rule('e',signal='conflict')],pair),'pending')
        self.assertEqual(status([rule('d',2),rule('e',signal='conflict')],pair),'valid')
        self.assertEqual(status([rule('d',None)], [['d']]),'pending')
        self.assertEqual(status([rule('d'),rule('e')], [['d','e']], True),'pending')
        self.assertEqual(status([rule('d',until='01')], [['d']]),'revoked')

    def test_archive_transaction_and_recovery(self):
        g=seed()
        snap=json.loads(json.dumps(g.snapshot()))
        with self.assertRaises(ValueError):
            g.advance('02',[doc('e','02')],{'x':row('x',pins={'e':[5]})},{})
        self.assertEqual(g.snapshot(),snap)
        with self.assertRaises(ValueError):
            g.advance('02',[doc('e','03')],{},{})
        with self.assertRaises(ValueError):
            g.advance('02',[dict(doc('d'),body='changed')],{},{})
        self.assertEqual(g.snapshot(),snap)
        a=Graph9.restore(snap)
        self.assertEqual(a.net.links,g.net.links)
        self.assertEqual(a.table,g.table)
        self.assertEqual(a.rules,g.rules)
        for obj in (a,g):
            obj.advance('03',[],{'b':row('b','revoked')},{})
        self.assertEqual(a.snapshot(),g.snapshot())
        self.assertEqual(set(a.pending),{'c','d'})
        snap['data']['trace'][0]['time']='00'
        with self.assertRaises(ValueError):
            Graph9.restore(snap)

    def test_reject_invalid_proof_and_time(self):
        g=seed()
        for bad in ([[]], [['a','a']], ['a']):
            with self.assertRaises(ValueError):
                g.advance('02',[],{'c':row('c')},{'c':bad})
        with self.assertRaises(ValueError):
            g.advance('00',[],{},{})
        self.assertFalse(g.pending)

    def test_rc8_state_delta_and_checkpoint_readback(self):
        # Legacy terminal states only, never visible to a maintenance prompt.
        root=Path(__file__).resolve().parent.parent/'G4_rc8_S240422ed_v1'
        old={}
        graph=Graph9()
        count=0
        for t in range(1,7):
            phase='T'+str(t)
            archive=json.loads((root/'archive'/(phase+'.json')).read_text())
            st=json.loads((root/'runs'/phase/'G/state.json').read_text())
            changes={k:r for k,r in st['table'].items() if old.get(k)!=r}
            graph.advance(archive['through']+'T23:59:59.999Z',archive['arrival'],
                          changes,{k:st['rules'][k] for k in changes})
            restored=Graph9.restore(json.loads(json.dumps(graph.snapshot())))
            self.assertEqual(graph.snapshot(),restored.snapshot())
            self.assertEqual(restored.affected(restored.bank.docs),set(st['table']))
            for k,r in st['table'].items():
                self.assertEqual(restored.resolve(k,'archive check')['state'],r['state'])
                count+=1
            graph=restored
            old=st['table']
        self.assertEqual(count,287)

    def test_late_change_rejection_and_recovery(self):
        # Each batch can touch a different portion of the dependency graph.
        # A flat oracle here only knows the original truth table and the new states.
        g=seed()
        for t, active in enumerate(product((True,False), repeat=3),start=2):
            a,b,e=active
            changes={k:row(k, 'valid' if on else 'revoked')
                     for k,on in zip('abe',active) if on!=(g.table[k]['state']=='valid')}
            g.advance(str(t).zfill(2),[],changes,{})
            expected={'c': a and b,'d': a and b,'f': (a and b) or e}
            for k,v in expected.items():
                self.assertEqual(g.resolve(k,'use')['state']=='valid',v)
            self.assertEqual(g.pending.keys(),{k for k,v in expected.items() if not v})
        old_hash=g.snapshot()['sha']
        with self.assertRaises(ValueError):
            g.advance('07',[],{},{})
        self.assertEqual(g.snapshot()['sha'],old_hash)



if __name__ == '__main__':
    unittest.main()
