"""Archive-only methods for the notice desk. No annotation import. All routes derive from earlier subject/body metadata."""
from simple3 import *
def current(idx,x,r):
    return next((i for i in reversed(idx.openers) if norm(idx.hist[i]['subject'])==norm(x['subject'])),(r['Root']or [None])[0])
def phrase(s):
    # Drop list tags, publisher and boilerplate. Whole words, preserve root project's major version.
    w=words(re.sub(r'\[[^]]+\]',' ',s))
    return [a for a in w if a not in {'apache','release','released','releasing','version','of','the'}]
def entity(s):
    w=phrase(s);i=next((i for i,a in enumerate(w)if a.isdigit()),len(w))
    return w[:i+int(i==1)]
def includes(w,p):
    return bool(p) and any(w[i:i+len(p)]==p for i in range(len(w)-len(p)+1))
def context(idx,x,r,backrefs,notices,decisions):
    key=entity(x['subject'])
    a=current(idx,x,r)
    th=list(dict.fromkeys([a]+idx.thread[idx.hist[a]['thread']][::-1]))if a else []
    def matched(seq):
        return next((k for k in reversed(seq) if includes(phrase(idx.hist[k]['subject']),key)),None)
    ann=matched(notices)
    dec=matched(decisions)
    add=[q for q in (ann,dec)if q and q not in th]
    add.sort(key=lambda k:idx.hist[k]['j'],reverse=True)
    rem=backrefs.get(dec)
    return {'H':th,'K':th+add,'R':th+add+([rem]if rem and rem not in th+add else [])},dict(key=' '.join(key),start=a,announcement=ann or '',decision=dec or '',source=rem or '')
def remember(idx,x,notices,decisions,backrefs):
    s=x['subject'];k=x['id']
    if not RE.match(s):
        if re.search(r'(?i)\[(?:ann|announce|announcement)\]',s):notices.append(k)
        if VOTE.search(s)and RESULT.search(s)and not re.search(r'(?i)\brelease\b|\d+\.\d+',s):
            decisions.append(k)
            backrefs[k]=current(idx,x,idx.rank(x))
    idx.add(x)
def forward(seq,targets):
    idx=Archive();notices=[];decisions=[];backrefs={}
    for x in seq:
        if x['id'] in targets:
            assert x['id']not in idx.hist
            order=idx.rank(x)
            extra,src=context(idx,x,order,backrefs,notices,decisions)
            routes={a:order[a]for a in ['C','B','Text','Root','Thread']}
            routes.update(extra);payload={}
            for arm,ids in routes.items():
                prior,n,skip=pack(x,[idx.hist[j]for j in ids])
                assert all(z['ts']<x['ts']for z in prior)
                payload[arm]=dict(sent=[z['id']for z in prior],tokens=n,skipped=skip)
            assert payload['K']['sent'][:len(payload['H']['sent'])]==payload['H']['sent']
            assert payload['R']['sent'][:len(payload['K']['sent'])]==payload['K']['sent']
            yield x['id'],src,payload
        remember(idx,x,notices,decisions,backrefs)
