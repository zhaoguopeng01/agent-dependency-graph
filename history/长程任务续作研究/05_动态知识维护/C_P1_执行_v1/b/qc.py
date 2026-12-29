"""Independent artifacts and branch audit (no automatic model calls)."""
from score import *
from collections import Counter,defaultdict
from experiment import fingerprint
from pathlib import Path
def audit(batch,first=False):
    assert fingerprint()==g.read(P/'lock.json')['settings']
    assert all(sha(P.parents[1]/v['path'])==v['sha256'] for v in g.read(BASE/'sources.json')['refs'].values())
    a,b=build(batch,first)
    stats=defaultdict(Counter)
    history=[]
    assert len(a['records'])==(12 if first else 72)
    assert len({e['code'] for e in b})==len(b)
    for z in a['records']:
        d=RUN/z['pair']/z['method']/str(z['t'])
        r=g.read(d/'out.json')
        assert r['status']=='ok' or r['status'].startswith('invalid:')
        assert len(list(d.glob('*/usage.json')))==len(r['usage'])
        # One complete final answer per call, no unrecorded attempts.
        for f in d.glob('*/usage.json'):
            u=g.read(f)
            req=g.read(f.parent/'request.json')
            assert req['model']=='gpt-6.2-sol' and req['reasoning_effort']=='medium'
            assert len(req['messages'])==1 and req['messages'][0]['role']=='user'
            assert u['request_sha256']==g.sha(g.fmt(req))
            assert u in r['usage']
            answers=list(f.parent.glob('try*/answer.json'))
            assert len(answers)==1
            raw=g.read(answers[0])['raw']
            assert raw['audit']['per_call_ephemeral'] and raw['audit']['isolated_dynamic_tools']
            assert not raw['audit']['inherited_sources'] and not raw['audit']['tools_requested']
            history.append((str(f.relative_to(P)),sha(answers[0]),sha(f)))
        cnt=stats[z['method']]
        cnt['tokens']+=r['total']
        cnt['outputs']+=1
        cnt['invalid']+=int(not z['valid'])
        cnt['calls']+=z['ncall']
        if z['t']:
            cnt['action_ok']+=int(z['action_ok'])
            cnt['packet_refs']+=int(z['in_packet'])
            cnt['reader_refs']+=int(z['reader_refs'])
            cnt['with_old_read']+=int(bool(z['reread']))
    print(len(history),dict(stats))
    assert a['threads']==len(history)
    g.put(P/('qc'+('smoke' if first else str(batch))+'.json'),dict(stats=stats,ledger=sorted(history)))
if __name__=='__main__':audit(int(sys.argv[1]),'first' in sys.argv)
