"""Post-score evidence receipts. Textual availability, never equated to comprehension or causal identification."""
from bridge import *
from functools import lru_cache
from software import DESK,PYS,supported,SpecifierSet,parse_wheel_filename
from trial_r1 import pathfor,previous
from verify_delivery import table
@lru_cache(None)
def ground(c):
    return read(ROOT/'cases'/f'{c}.json'),read(ROOT/f'assessment/{c}.json')
@lru_cache(None)
def rule(c,i):
    case,ass=ground(c)
    sources={p:v for level in case['intake'][:i+1] for p,v in level.items()}
    ref=ass['gold'][i]
    return ref if c.startswith('S') else table(ref)
@lru_cache(None)
def links(c,i):
    case,ass=ground(c);ref=ass['gold'][i];trace=ass['trace'][i]
    sources={p:v for level in case['intake'][:i+1] for p,v in level.items()}
    specs={}
    for k,target in ref.items():
        if c[0]=='S':
            needed=[]
            for p in trace[k]:
                for l in sources[p].splitlines()[1:]:
                    ts,v,condition,f=l.split('\t')
                    if v!=target:continue
                    if case['key'].startswith('pypi'):
                        if not f.endswith('.whl'):continue
                        j=DESK.index(k)
                        tags=parse_wheel_filename(f)[-1]
                        if not (tags & supported(j)) or not SpecifierSet(condition).contains(PYS[j]):continue
                    needed.append((p,l))
            assert needed
            specs[k]={'row':needed}
        else:
            p=trace['current'];base=trace['basis'][k]
            line=[l for l in sources[base].splitlines()[2:] if l.split('\t')[0]==k]
            assert len(line)==1
            if target['status']=='暂停':
                assert not any(l.split('\t')[0]==k for l in sources[p].splitlines()[2:])
                specs[k]={'absence':p,'row':[(base,line[0])]}
            else:
                assert base==p and target['status']=='安排'
                specs[k]={'row':[(p,line[0])]}
    return specs
def observe(c,i,texts,attached):
    a,_=ground(c);sources={p:v for layer in a['intake'][:i+1] for p,v in layer.items()}
    def exact(line):
        return next((j+1 for j,s in enumerate(texts) if line in s),None)
    def full(p):
        if p in attached:return True
        doc=sources[p].strip()
        if exact(doc):return True
        yes=all(exact(l) for l in doc.splitlines() if l.strip())
        return yes and any(('--- '+p+' ---' in s or p+':1 ' in s) for s in texts)
    out={};complete={}
    for k,s in links(c,i).items():
        matches=[(p,exact(line),sha(line)[:12]) for p,line in s['row']]
        witness=next(((p,j,d) for p,j,d in matches if j),None)
        if s.get('absence'):
            p=s['absence']
            if p not in complete:complete[p]=full(p)
            out[k]=dict(primary=p,mode='absence',shown=complete[p],archived_row=bool(witness),hit=witness)
        else:
            out[k]=dict(primary=s['row'][0][0],mode='row',shown=bool(witness) or any(p in attached for p,_,_ in matches),hit=witness)
    return out
def receipt(z):
    p=pathfor(z['model'],z['code'],z['key']);i=int(z['key'][-1])
    assert z['pages_sent']==z['start']['pages']
    texts=[read(q)['messages'][0]['content'] for q in sorted(p.glob('step*/request.json'))]
    assert len(texts)==z['steps']
    result=observe(z['code'],i,texts,z['start']['attached'])
    v=rule(z['code'],i);old=rule(z['code'],i-1) if i else v
    for k in result:
        result[k]['change']=v[k]!=old[k]
    return result
def test_rules():
    count=0
    for r in read(ROOT/'selection.json'):
        c=r['code'];a,ass=ground(c)
        for i in range(4):
            docs={p:v for layer in a['intake'][:i+1] for p,v in layer.items()}
            assert all(v['shown'] for v in observe(c,i,['--- '+p+' ---\n'+t for p,t in docs.items()],[]).values())
            assert not any(v['shown'] for v in observe(c,i,['\n'.join(docs)],[]).values())
            if i==2:
                p=read(ROOT/f'assessment/{c}_supplement.json')
                assert all(v['shown'] for v in observe(c,i,[docs[d] for d in p],p).values())
            count+=len(rule(c,i))
    print(count,'rule fixtures read with content and with file names only')
if __name__=='__main__':test_rules()
