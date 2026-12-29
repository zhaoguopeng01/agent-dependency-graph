"""Incremental source / subject routing over the same G4. No task or label files.
The rc9 maintenance request is left byte-identical on a direct plan.
"""
from collections import defaultdict,Counter,OrderedDict
from copy import deepcopy
import re
from base10 import *
from maintain9 import M_TEXT,PAGE_GUIDE,EXTRA

NEG=re.compile('尚无|未发现|唯一|未见|首次|暂未|未检出|no |only ',re.I)
def docid(d):
    return sha(fmt([d['title'],d['body']]))
class Index:
    """Derived, rebuildable inverted lists. New patches cost O(changed postings)."""
    def __init__(self):
        self.alias=defaultdict(set)
        self.subject=defaultdict(set)
        self.grams=defaultdict(set)
        self.pins=defaultdict(set)
        self.members={}
        self.trace=None
        self.n=0
        self.counts=Counter()

    def _member(self,k,r):
        if k in self.members:
            for attr,x in self.members[k]:
                postings=getattr(self,attr)
                postings[x].discard(k)
                if not postings[x]:del postings[x]
        keys=[('alias',a) for a in aliases(r)]+[('pins',i) for i in r['pins']]
        obj=k.split('/')[0]
        if len(obj)>=3 and (r['state']!='valid' or NEG.search(r['text'])):
            term=obj.casefold()
            keys.extend([('subject',term),('grams',term[:3])])
        for attr,v in keys:getattr(self,attr)[v].add(k)
        self.members[k]=keys
        self.counts['indexed']+=1

    def sync(self,g):
        trace=g.net.trace
        if self.trace is not trace or self.n>len(trace):
            self.__init__()
            self.trace=trace
            keys=g.table.keys()
        else:
            keys={p['key'][1] for t in trace[self.n:] for p in t['patch'] if p['key'][0]=='claim'}
        for k in keys:self._member(k,g.table[k])
        self.n=len(trace)

    def select(self,z,g):
        self.sync(g)
        hits=set()
        for s in z.links:hits.update(self.pins.get(s,()))
        for a in z.alias:hits.update(self.alias.get(a,()))
        for i in z.new:
            text=z.raw[i].casefold()
            possible=set()
            for n in range(len(text)-2):
                slot=self.grams.get(text[n:n+3])
                if slot:possible.update(slot)
            hits.update(k for k in possible if k.split('/')[0].casefold() in text)
        downstream=g.affected(z.links,hits)
        selected=hits|downstream
        todo=list(selected)
        while todo:
            k=todo.pop()
            for group in g.rules.get(k,[]):
                for p in group:
                    if p in g.table and p not in selected:selected.add(p);todo.append(p)
        self.counts.update(visits=len(selected),calls=1)
        return sorted(hits),sorted(selected)

def text_for(z,k,r,rules):
    return [k,r['state'],r['scope'],r['text'],r['use'],r['evidence'],rules.get(k,[])]

def make_base(z,p,rows,shown):
    return (M_TEXT+PAGE_GUIDE+EXTRA+'\n委托\n'+z.words+'\n截止 '+z.day+' UTC。\n本次目录（含未取全文）\n'+z.index+
        '\n未自动取得正文的编号 '+fmt(p['omitted'])+'，仅节选 '+fmt(p['partial'])+
        '\n与当前变化有关的旧登记 [键,状态,范围,原文义,用途,来源,前提组]\n'+fmt(rows)+
        '\n本次原件及旧依据\n'+z.render(shown))

class Router:
    """Keep one hot request. All keys depend on the input snapshot, not the branch name."""
    def __init__(self):
        self.idx=Index();self.last=None;self.hot=None
        self.stats=Counter()

    def plan(self,z,g,cap=OPEN):
        require(type(cap) is int and 512<=cap<=OPEN,'material budget')
        require(g.epoch<=z.epoch,'graph is from future')
        # Desk is a read-only snapshot. Verify every visible source against the graph.
        changed=False
        for i,d in z.db.items():
            require(d['utc']<=z.epoch,'future document')
            if i in g.bank.docs:
                old=g.bank.docs[i]
                require((d['utc'],d['title'],d['body'])==(old['at'],old['title'],old['body']),'conflicting original')
            if i in z.now and (d.get('origin') or i,docid(d)) not in g.bank.origin:changed=True
        require(all(i in z.db for i in z.new),'missing arrival')
        if not changed:
            return dict(tasks=[],keys=[],hits=[],sources={},partial=[],omitted=[],frontier=[],skip='no new content')
        mark=(id(g.net.trace),len(g.net.trace),g.epoch,z.visible,cap,fp([z.words,z.index,z.new,z.db]))
        if mark==self.last and self.idx.trace is g.net.trace:
            self.stats['reuse']+=1
            return deepcopy(self.hot)
        hits,selected=self.idx.select(z,g)
        ordered=[i for i in z.ranking() if i in z.now]
        touched=set().union(*(set(g.table[k]['pins']) for k in selected))
        ordered+=sorted(i for i in z.new if i not in ordered and (z.cites[i]&touched or z.ids[i]&z.related))
        new=z.assemble(list(dict.fromkeys(ordered+list(z.new))),{},cap*3//4)
        new={i:ns for i,ns in new.items() if ns is None or any(re.search(r'\w',z.db[i]['body'].splitlines()[n-1]) for n in ns)}
        pins=defaultdict(set)
        for k in selected:
            for i,ns in g.table[k]['pins'].items():
                if i in z.old:pins[i].update(ns)
        # Accumulate per document. Line breaks end o200k pieces before the following
        # header. Recheck near the budget limit and on the final rendered text.
        old={};rendered=z.render(new)
        cost=tokens(rendered+'\n') if rendered else 0
        order=sorted(pins,key=lambda i:(i not in z.links,-len(z.ids[i]&z.alias),i))
        for i in order:
            ns=sorted(pins[i]);piece=z.render({i:ns})
            fit=cost+tokens(piece)
            if abs(fit-cap)<32:
                fit=tokens(z.render(new|old|{i:ns}))
            if fit<=cap:
                old[i]=ns;cost+=tokens(piece+'\n')
        show=new|old
        if tokens(z.render(show))>cap:
            show=dict(new)
            for i in order:
                test=show|{i:sorted(pins[i])}
                if tokens(z.render(test))<=cap:show=test
        require(tokens(z.render(show))<=cap,'over budget')
        p=dict(keys=selected,hits=hits,frontier=sorted(set(selected)-set(hits)),sources=show,
               omitted=sorted(z.now-new.keys()),partial=sorted(i for i,ns in new.items() if ns is not None))
        p['tasks']=[make_base(z,p,[text_for(z,k,g.table[k],g.rules) for k in selected],show)]
        self.last=mark;self.hot=deepcopy(p);self.stats['cold']+=1
        return p
