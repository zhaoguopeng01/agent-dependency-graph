"""Prioritise reviews. This module cannot attest coverage, settle a hold or sign a use."""
from collections import Counter,defaultdict
import math,re
from local13 import fp,require,fmt,tokens
from retrieval_s import names,numbers
from guard10 import adverse,explicit_notices

def words(x):
    raw=re.findall(r'[a-z]+[a-z0-9]*(?:[-_.][a-z0-9]+)*|[0-9]+(?:\.[0-9]+)?|[一-鿿]+',x.casefold())
    for s in raw:
        if '一'<=s[0]<='鿿':
            yield from (s[i:i+2] for i in range(len(s)-1))
        elif len(s)>1:yield s
def ids(s):
    return names(s)|{z.upper() for z in re.findall(r'(?i)(?<![a-z0-9])(?=[a-z]+[0-9])[a-z]+[0-9]+[a-z]+(?![0-9a-z])',s)}
class Index13:
    def __init__(self,g):
        self.keys=sorted(g.table)
        self.subject={};self.mentions={};self.pins={};self.corpus={};self.df=Counter()
        self.by_term=defaultdict(set);self.by_subject=defaultdict(set);self.by_doc=defaultdict(set)
        self.open=set()
        for k in self.keys:
            r=g.table[k]
            text=' '.join([k,r['scope'],r['text'],r['use']])
            self.subject[k]=ids(k+' '+r['scope']);self.mentions[k]=ids(text)
            self.pins[k]=set(r['pins'])|set(g.book['must'].get(k,{}))
            self.pins[k].update(s for s,keys in g.book['watch'].items() if k in keys)
            if r['state']=='pending' or re.search('核查|核实|优先|待核|待查|复核|确认|核对|follow.up|verify',k+' '+r['use'],re.I):
                self.open.add(k)
            counts=Counter(words(text+' '+' '.join(sorted(self.pins[k]))))
            self.corpus[k]=counts;self.df.update(counts.keys())
            for term in counts:self.by_term[term].add(k)
            for obj in self.mentions[k]:self.by_subject[obj].add(k)
            for s in self.pins[k]:self.by_doc[s].add(k)
        self.mean=sum(sum(c.values()) for c in self.corpus.values())/max(1,len(self.keys)) or 1.
        self.alias=dict(g.bank.alias)
    def sort(self,sid,d):
        title=d['title'];body=d['body'];text=title+'\n'+body
        terms=Counter(words(text));objs=ids(text);focus=ids(title)
        # Scope-local abbreviations are a hint only.
        for obj in self.by_subject:
            if re.fullmatch('AT[0-9]{4}[A-Z]{2,6}',obj) and re.search(r'(?i)(?<![a-z0-9])'+obj[6:]+r'(?![a-z0-9])',text):
                objs.add(obj)
        refs={self.alias.get(s,s) for s in numbers(text)}
        withdrawn={self.alias.get(s,s) for s in explicit_notices(dict(d,id=sid))}
        possible=set()
        for term in terms:possible.update(self.by_term.get(term,()))
        for obj in objs:possible.update(self.by_subject.get(obj,()))
        for s in refs:possible.update(self.by_doc.get(s,()))
        scores={}
        def idf(df):return math.log(1+(len(self.keys)-df+.5)/(df+.5))
        for k in sorted(possible):
            c=self.corpus[k];norm=1.2*(.25+.75*sum(c.values())/self.mean)
            bm=sum(idf(self.df[w])*2.2*f/(f+norm)*min(terms[w],3) for w,f in c.items() if w in terms)
            own=self.subject[k]&objs;seen=self.mentions[k]&objs;cited=refs&self.pins[k]
            weight=lambda a:sum(idf(len(self.by_subject[o])) for o in sorted(a))
            gain=2*weight(own)+weight(seen)+weight(focus&own)+sum(idf(len(self.by_doc[s])) for s in sorted(cited))
            exact=bool(withdrawn&self.pins[k])
            score=bm+gain+(2 if k in self.open and (seen or cited) else 0)
            scores[k]=dict(bm=bm,score=score,notice=exact,subject=sorted(own),mentioned=sorted(seen),pins=sorted(cited))
        def order(key):return sorted(scores,key=lambda k:(*key(scores[k]),k))
        return dict(lexical=order(lambda d:[-d['bm']]),hybrid=order(lambda d:[-d['notice'],-d['score']]),
                    signals=scores)
def suggestions(g,top=5,limit=16384):
    require(type(top) is int and top>=0 and type(limit) is int and limit>=0,'invalid review budget')
    ix=Index13(g);front=g.frontier();rows=[]
    for i,(s,v,_) in sorted(front['sources'].items()):
        d=g.bank.docs[s]
        require(fp([d['title'],d['body']])==v==d['version'],'source drift')
        r=ix.sort(s,d)
        rows.append(dict(id=i,original=s,title=d['title'],candidates=[
            [k,r['signals'][k]['subject'],r['signals'][k]['pins'],r['signals'][k]['notice']] for k in r['hybrid'][:top]]))
    body=fmt(rows) if rows else '';n=tokens(body)
    return dict(count=len(rows),needed=n,over=n>limit,text=body if n<=limit else '',
                candidates=rows if n<=limit else [],can_authorize=False,ticket=None,coverage=False)
