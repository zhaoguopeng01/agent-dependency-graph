"""Local structural probes only. No tasks, labels, prompts or model calls."""
from pathlib import Path
from itertools import product
import json, sys, hashlib
from importlib.machinery import SourceFileLoader
from importlib.util import spec_from_loader, module_from_spec

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
if __name__ == '__main__' and '--before' in sys.argv:
    archived = HERE/'input_before.txt'
    if hashlib.sha256(archived.read_bytes()).hexdigest() != 'e44935e7a97e47b857d1888d832b228563c122d6620c79961937bce238603653':
        raise ValueError('unverified pre-audit version')
    loader = SourceFileLoader('archived_directed5',str(archived))
    m = module_from_spec(spec_from_loader(loader.name,loader))
    loader.exec_module(m)
else:
    import directed5 as m


def data(state, source='basis'):
    return state, [source]


def branch():
    n = m.Network('local', 'AB')
    # A single upstream change has different effects on two branches.
    forms = {'C': [['A', 'B'], ['D']], 'use': [['C','limit']],
             'other': [['B']], 'joint': [['use','other']]}
    facts = {k: data('on', k) for k in ['A', 'B', 'D', 'limit']}
    g = m.Branches(n, 'first', facts, forms)
    v = m.Branches(n, 'second', {**facts, 'A': data('off'), 'D': data('off')}, forms)
    before = v.trace('joint', 0)
    assert v.value('joint') == 'off'
    assert g.apply({'A': data('on','new')}) == []
    assert g.trace('joint', 0)['A'][1] == ['A']
    assert g.trace('joint', 1)['A'][1] == ['new']
    assert not {'use', 'other', 'joint'}.intersection(g.apply({'A': data('off')}))
    assert g.value('joint') == 'on'
    g.apply({'D': data('off')})
    assert g.value('use') == 'off' and g.value('other') == 'on'
    assert v.trace('joint', 0) == before
    # Dirty C would have become on transiently if the changes were separate.
    checked = g.apply({'A':data('on'), 'B':data('off')})
    assert g.value('C') == 'off' and 'use' not in checked
    assert g.trace('joint', 0)['joint'][0] == 'on'
    assert n.links_at(len(n.trace)) == dict(n.links)
    assert all(n.get(k) is None for k in n.fields)
    # Compare against an independent Boolean expression, without scan or fuse.
    for a, b, d, limit in product([0,1],repeat=4):
        patch = {k:data('on' if x else 'off')
                 for k,x in zip(['A','B','D','limit'],[a,b,d,limit])}
        g.apply(patch)
        expect = [((a and b) or d), ((a and b) or d) and limit, b,
                  ((a and b) or d) and limit and b]
        assert [g.value(k) for k in forms] == ['on' if x else 'off' for x in expect]
    return True


def flags():
    f = {'A':data('on'),'B':('unknown',[]),'D':data('off','scan:all')}
    g = m.Branches(m.Network('local','AB'), 'x', f, {'C':[['A','B'],['D']]})
    assert m.needs(g.value('C')) and g.value('C') == 'unknown'
    assert g.trace('C',0)['D'] == ['off',['scan:all']]
    assert g.trace('C',0)['B'] == ['unknown',[]]
    g.apply({'A':data('outside')})
    assert not m.needs(g.value('C'))
    g.apply({'D':data('conflict')})
    assert m.needs(g.value('C'))
    g.apply({'A':data('on'),'B':data('on')})
    assert g.value('C') == 'conflict'
    return True


def bad_transaction():
    n = m.Network('local','AB')
    g = m.Branches(n, 'x', {'A':data('on'),'B':data('on')}, {'C':[['A','B']]})
    before = g.trace('C',0)
    try:
        g.apply({'A':data('off'), 'B':data('typo')})
    except (ValueError, KeyError, TypeError):
        return (not n._open and g.value('A') == 'on' and g.ends == [1]
                and len(n.trace) == 1 and g.trace('C',0) == before)
    return False


def rejects(formula=None, source=None, state='on', simple=False):
    n = m.Network('local','AB')
    f = {'A':(state, ['basis'] if source is None else source), 'B':data('on')}
    q = {'C':[['A','B']]} if formula is None else formula
    try:
        if simple:
            m.scan(f,q)
        else:
            m.Branches(n, 'x', f, q)
        return False
    except (ValueError, KeyError, TypeError):
        return not n._open and not n.trace and not n.fields and n.links_at(0) == dict(n.links)


def ordered():
    rev = {'D':[['C']], 'C':[['A','B']]}
    f = {'A':data('on'),'B':data('on')}
    x = m.Branches(m.Network('local','AB'),'order',f,rev)
    return x.value('D') == m.scan(f,rev)['D'] == 'on'


def long_path():
    g = m.Branches(m.Network('local','AB'),'depth',{'0':data('on')},
                   {str(i):[[str(i-1)]] for i in range(1,600)})
    return g.trace('599',0)['0'] == ['on', ['basis']]


def private():
    n = m.Network('local','AB')
    m.Branches(n,'view',{'A':data('on')},{'B':[['A']]})
    try:
        g = m.Branches(n,'view',{'D':data('on')},{'E':[['D']]})
        g.trace('B',0)
    except (ValueError, KeyError, TypeError):
        return True
    return False


def status():
    try:
        return bool(m.needs('unkown'))
    except (ValueError, KeyError, TypeError):
        return True


def audit():
    cases = {'separate_branches':branch, 'partial_states':flags,
             'abort_patch':bad_transaction, 'unordered_dag':ordered,
             'deep_path':long_path,'other_view':private,'bad_status':status,
             'cycle':lambda:rejects({'C':[['D']], 'D':[['C']]}),
             'missing_dependency':lambda:rejects({'C':[['X']]}),
             'wrong_group_type':lambda:rejects({'C':['AB']}),
             'abort_init_empty_source':lambda:rejects(source=[]),
             'empty_name':lambda:rejects(source=['']),
             'malformed_source':lambda:rejects(source=[None]),
             'empty_iterator':lambda:rejects(source=iter([])),
             'off_missing':lambda:rejects(state='off',source=[]),
             'outside_missing':lambda:rejects(state='outside',source=[]),
             'scan_off_missing':lambda:rejects(state='off',source=[],simple=True)}
    result = {}
    for name, fn in cases.items():
        try:
            result[name] = 'ok' if fn() else 'not_guarded'
        except Exception as e:
            result[name] = type(e).__name__
    return {'source':hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest(),
            'result':result}


if __name__ == '__main__':
    report = audit()
    print(json.dumps(report, indent=2))
    if '--require' in sys.argv and any(x!='ok' for x in report['result'].values()):
        raise SystemExit(1)
