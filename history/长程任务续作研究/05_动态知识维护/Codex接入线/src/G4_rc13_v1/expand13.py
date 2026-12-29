"""Exploratory follow-up. Group by observed object or exact source, never approve."""
from local13 import require,fp,fmt,tokens
from ranking13 import Index13,ids
class Buckets13(Index13):
    def __init__(self,g):
        super().__init__(g)
        self.head={k:ids(k.split('/',1)[0]) for k in self.keys}
    def groups(self,sid,doc):
        r=self.sort(sid,doc)
        result={}
        for k in r['hybrid']:
            s=r['signals'][k]
            marks=['entity:'+a for a in sorted(self.head[k]&set(s['subject']))]+['source:'+i for i in s['pins']]
            for tag in marks:result.setdefault(tag,[]).append(k)
        return result
def packet(g,docs,*,limit=4096):
    require(type(limit) is int and limit>=0,'invalid budget')
    ix=Buckets13(g);rows=[];seen=set();keys={};members={}
    for d in docs:
        s=d['id']
        require(s not in seen and s not in g.bank.docs and s not in g.bank.alias,'duplicate or old id')
        seen.add(s)
        groups=ix.groups(s,d)
        for tag in groups:
            here=sorted(groups[tag])
            require(tag not in members or members[tag]==here,'inconsistent group')
            members[tag]=here
        rows.append([s,d['title'],sorted(groups)])
    mapping=sorted({k for m in members.values() for k in m})
    lookup={k:i for i,k in enumerate(mapping)}
    coded={tag:[lookup[k] for k in v] for tag,v in sorted(members.items())}
    body=fmt(dict(keys=mapping,groups=coded,items=rows)) if rows else ''
    n=tokens(body)
    return dict(count=len(rows),needed=n,text=body if n<=limit else '',over=n>limit,
                can_authorize=False,coverage=False,ticket=None)
