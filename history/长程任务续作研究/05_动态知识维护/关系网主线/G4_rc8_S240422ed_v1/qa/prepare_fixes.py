# Development patch kept outside the frozen run. Run once only during synthetic checks.
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'state_s.py'
s=p.read_text()
assert 'def grounded(' not in s
s=s.replace('exact[k].update(range(a,b+1))',"""if not any(v.strip() for v in z.db[k]['body'].splitlines()[a-1:b]):
            errors.append(link);continue
        exact[k].update(range(a,b+1))""")
s=s.replace('if not key or freq[key]!=1:',"if key.startswith('use:') or not key or freq[key]!=1:").replace("'nonunique or empty'","'reserved, nonunique or empty'")
s=s.replace("for part in a['requires'] if part]","for part in a['requires']]")
s=s.replace("k=tuple(d['key']);assert","k=tuple(d['key']);d['key']=k;assert")
s=s.replace("st.update(trace=g.trace,draft_namespace=ns)","st.update(trace=json.loads(fmt(g.trace)),draft_namespace=ns)")
start=s.index('def select_downstream(');end=s.index('    # A fresh scan',start)
s=s[:start]+"""def grounded(table,rules,unstable=None,fresh=None):
    # Least grounded set. A proof cannot license itself through a cycle.
    unstable=unstable or set();fresh=fresh or set()
    ok={k for k,r in table.items() if r['state']=='valid' and not rules.get(k)}
    while True:
        extra={k for k,r in table.items() if k not in ok and r['state']=='valid' and
               any(bool(g) and set(g)<=ok and (k in fresh or not set(g)&unstable) for g in rules.get(k,[]))}
        if not extra:return ok
        ok|=extra
def resolver(z,mode,old,resp,access):
    prev=old.get('table',{});ledger=deepcopy(prev);new,edges,bad=parsed(z,resp,access)
    ledger.update(new)
    flagged={};touch=set();graph=None
    assert mode in ('H','G')
    # Both check current supports. H reads latest value, scope, proof and anchors
    # from its table. G can additionally trace earlier support requirements.
    rules=old.get('rules',{})|edges if mode=='G' else edges
    unstable={k for k,v in new.items() if claims_changed(prev.get(k),v)=='核查'}
    root=grounded(ledger,rules,unstable,set(new))
    for k,r in ledger.items():
        if k in root or r['state']!='valid':continue
        r['state']='pending'
        if k in new:bad.append([k,'incomplete support'])
        else:
            r['use']='前提改变或未证，先核实。'+r['use']
            flagged[k]=sorted({x for g in rules.get(k,[]) for x in g if x not in root or x in unstable})
    changes={k:claims_changed(prev.get(k),v) for k,v in new.items()}
    changes={k:v for k,v in changes.items() if v!='投影不变'}
    if mode=='G':
        graph=rebuild_graph(z,old)
        graph.begin('shift/'+tag(z.t),z.epoch)
        for k in list(new)+sorted(flagged):
            materialize(graph,k,ledger[k])
            for group in rules[k]:
                for p in group:
                    if p!=k and p in ledger:graph.link(('claim',p),('claim',k),WATCH)
        for k in sorted(set(changes)|set(flagged)):
            for child in graph.children(('claim',k)):
                if child[0]==old.get('draft_namespace'):touch.add(child[1])
        graph.commit()
        for k,r in ledger.items():
            card=graph.card(('claim',k))
            assert card[0]['text']==r['text'] and card[1]==card[-1]==r['state'] and card[3]==sorted(r['pins'])
            for i,seq in r['pins'].items():assert graph.bank.clip(i,z.epoch,seq)[1]==graph.bank.docs[i]['version']
        result=dict(table=ledger,rules=rules)
    else:
        result=dict(table=ledger)
"""+s[end:]
p.write_text(s)
