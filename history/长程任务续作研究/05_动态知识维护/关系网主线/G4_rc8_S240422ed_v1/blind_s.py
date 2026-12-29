"""Use independent masks on exact delivered material and submitted public files."""
from experiment_s import *
from collections import defaultdict
def outdir(i):return P/'judge'/('B'+str(i))
def blind(t,live=False):
    a=(t-1)//2*2+1;b=a+1
    store=outdir((t+1)//2)
    bundle=store/'public';hidden=store/'map.json'
    assert all(read(stage(x)/'quality_pass.json')['ok'] for x in (a,b))
    content={};ls=defaultdict(list)
    for j in (a,b):
        for m in ARMS:
            packet=read(stage(j)/m/'handoff.json')
            h=history(j+1,m)
            def shown(d):return {k:w for k,w in d.items() if k in ('record.md','data.md')}
            current=shown(h.pop(tag(j)))
            history_public={k:shown(w) for k,w in h.items()}
            # Assessment of A sees the public artifact, no solver diagnostics or private notes.
            v=packet['active'] or '没有送达初包。'
            work=fmt(current) if current else '没有提交。'
            for role in ['V','A']:
                # Relevant reachable history remains available, but does not rescue a missing current file.
                blob=({'stage':tag(j),'sent':v} if role=='V' else
                      {'stage':tag(j),'current':current,'public_past':history_public})
                key=fp(blob)
                ls[key].append([j,m,role]);content[key]=blob
    if live and not hidden.exists():
        masks={secrets.token_hex(4):k for k in content}
        put(hidden,{k:ls[v] for k,v in sorted(masks.items())})
    masks=read(hidden)
    inv={fp(entries):key for key,entries in ls.items()}
    assert sorted(masks.values())==sorted(ls.values())
    index=defaultdict(list)
    for label,entries in masks.items():
        j,m,role=entries[0]
        raw=content[inv[fp(entries)]]
        index[role].append(label)
        check(bundle/role/(label+'.json'),raw,live)
    check(bundle/'index.json',{r:sorted(v) for r,v in index.items()},live)
    print('T',a,b,dict(index))
def decision(i):
    store=outdir(i)
    assert 1<=i<=3
    a=i*2-1;b=a+1
    blind(a)
    wanted=[store/(role+'_'+wh+'.json') for role in ['V','A'] for wh in ['one','two']]
    wanted += [store/'final_blind.json',store/'ruling.md',store/'map.json',store/'comparison.json',store/'batch_review.md',store/'blind_lock.json']
    wanted += list(f for f in (store/'public').rglob('*.json'))
    wanted += [stage(t)/'quality_pass.json' for t in (a,b)]
    wanted += [P/'monitor_s.py',P/'blind_s.py']
    check(store/'decision.json',dict(ok=True,stages=[a,b],files=hashes(wanted)),True)
if __name__=='__main__':
    assert __debug__ and sys.argv[1] in ('make','verify','accept')
    i=int(sys.argv[2])
    if sys.argv[1]=='accept':decision(i)
    else:blind(2*i,sys.argv[1]=='make')

