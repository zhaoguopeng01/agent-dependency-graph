"""Streaming public-list retrieval; no dependency on adjudicated scopes, outcomes or future posts."""
from corpus import *
import math
from functools import lru_cache
from collections import Counter,defaultdict
sys.path.insert(0,str(ROOT.parent/'C_P2_Django_reverse_v1'))
from links import g,t,v
from base import obj,arr,txt
PACK=16384
assert PACK==t.PACK and t.OUT==4096 and t.BUD==128000
METHODS=('C','Header','Recent','Hours72','Text','B','Top','Subject','Exact','Open','Root','Thread')
def canon(s):
    s=title(s)
    s=re.sub(r'\[\s*(?:votes?|voting|ballot|results?|closed|cancel(?:l?ed)?|final|passed|failed)\s*\]',' ',s)
    return flat(s).strip(' -:,.')
def words(s):return re.findall(r"[a-z]+|\d+|[^\W\d_a-z]+",unicodedata.normalize('NFKC',s).casefold())
def norm(s):return ' '.join(words(canon(s)))
def opening(d):
    return bool(VOTE.search(d['subject']) and not RESULT.search(d['subject'])and not RE.match(d['subject']))
def doc(x):
    # Identical observed content in every method. Contact strings already masked, no raw routing headers.
    return dict(id=x['id'],utc=x['ts'],sender=x['author'],subject=x['subject'],body=x['body'])
def packet(d,prior):
    return dict(incoming=doc(d),archive=[doc(k)for k in prior])
def packsize(d,prior):return t.count(packet(d,prior))
@lru_cache(maxsize=20000)
def itemcost(x):return t.count(x)
def measured(x):return itemcost(g.fmt(doc(x)))
def dt_s(x,y):return int((DT.fromisoformat(y['ts'])-DT.fromisoformat(x['ts'])).total_seconds())
def pack(d,seq,limit=PACK):
    base=packsize(d,[]);left=limit-base
    assert left>=0
    send=[];skip=0;seen=set()
    for x in seq:
        assert (x['ts'],x['n'])<(d['ts'],d['n']) and x['project']==d['project']
        assert x['id'] not in seen;seen.add(x['id'])
        n=measured(x)
        # JSON encoding may merge commas/closing braces. Near the edge use exact serialization.
        if n+2<left-len(send)*3-6:
            send.append(x);left-=n+1
        elif n>left+len(send)*3+9:
            skip+=1
        else:
            m=packsize(d,send+[x])
            if m<=limit:send.append(x);left=limit-m
            else:skip+=1
    total=packsize(d,send)
    assert total<=limit
    return send,total,skip
class BM:
    def __init__(self):
        self.posting=defaultdict(dict);self.n=0;self.total=0;self.length={}
    def add(self,key,s):
        tokens=words(s);self.n+=1;self.length[key]=len(tokens);self.total+=len(tokens)
        for term,c in Counter(tokens).items():self.posting[term][key]=c
    def scores(self,query):
        n=self.n
        if not n:return {}
        scores=Counter();avg=max(self.total/n,1e-9)
        for term in dict.fromkeys(words(query)):
            idx=self.posting.get(term)
            if not idx:continue
            idf=math.log(1+(n-len(idx)+.5)/(len(idx)+.5))
            for k,f in idx.items():
                scores[k]+=idf*(f*2.2)/(f+1.2*(.25+.75*self.length[k]/avg))
        mx=max(scores.values(),default=1.)
        return {k:s/mx for k,s in scores.items()}
class Archive:
    def __init__(self):
        self.topic=BM();self.body=BM();self.hist={};self.latest=[];self.thread=defaultdict(list)
        self.openers=[];self.exact=defaultdict(list);self.nbody=0
    def add(self,x):
        key=x['id']
        assert key not in self.hist
        self.hist[key]=x;self.latest.append(key)
        self.thread[x['thread']].append(key);self.exact[norm(x['subject'])].append(key)
        if opening(x):self.openers.append(key)
        self.topic.add(key,canon(x['subject']));self.body.add(key,x['body'])
    def rank(self,d):
        assert d['id']not in self.hist
        topic=self.topic.scores(canon(d['subject']));body=self.body.scores(d['body'])
        field={k:.8*topic.get(k,0.)+.2*body.get(k,0.) for k in topic.keys()|body.keys()}
        def desc(mapping,keys=None):
            return sorted((k for k in (keys if keys is not None else mapping) if mapping.get(k,0.)>0),
                key=lambda k:(-mapping[k],-self.hist[k]['j']))
        b=desc(field);by_subject=desc(topic)
        openings=desc(field,self.openers);primary=openings[:1]
        result={'C':[],'Header':self.thread.get(d['thread'],[])[::-1],
            'Recent':self.latest[::-1],'Hours72':[u for u in self.latest[::-1]if dt_s(self.hist[u],d)<=72*3600],
            'Text':desc(body),'B':b,'Top':b[:1],'Subject':by_subject,
            'Exact':self.exact.get(norm(d['subject']),[])[::-1],
            'Open':openings,'Root':primary,
            'Thread':(primary+self.thread[self.hist[primary[0]]['thread']][::-1])if primary else []}
        assert tuple(result)==METHODS
        return {k:list(dict.fromkeys(z)) for k,z in result.items()}
def route(series,targets):
    """A single pass. Query before the new document enters either corpus statistics or history."""
    idx=Archive()
    for x in series:
        if x['id']in targets:
            yield x,idx,idx.rank(x)
        idx.add(x)
