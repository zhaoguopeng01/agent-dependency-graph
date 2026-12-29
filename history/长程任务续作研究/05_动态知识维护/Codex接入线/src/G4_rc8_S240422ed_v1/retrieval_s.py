"""Same source and file access, different automatic inclusion. No expected IDs or answer labels."""
import re
from shared_s import *
from library_s import Shelf,GUIDE
def body(d):return d['title']+'\n'+d['body']
def names(x):
    return {re.sub(r'[\s_-]','',z.upper()) for z in re.findall(
        r'(?i)(?<![a-z0-9])(?:AT\s*\d{4}[a-z]{1,6}|(?:IC|GRB|EP|PS|ZTF|SN|MAG)\s*\d{2,8}[a-z]+|X\s*[-_]?\d{1,5})(?![a-z0-9])',x)}
def numbers(x):
    return set(re.findall(r'(?<![\d.])\d{5}(?![\d.])',x))
def refs(x,db):return numbers(x)&set(db)
def work_lines(h):
    k,f=recent(h)
    return {k+'/'+name+'#'+str(j):line for name,s in sorted(f.items()) for j,line in enumerate(s.splitlines(),1) if line.strip()}
def lines_of(text):
    return {i:x for i,x in enumerate(text.splitlines(),1) if x.strip()}
def short_names(x):
    return {n[6:] for n in names(x) if n.startswith('AT') and len(n)>7}
def match(x,alias):
    if names(x)&alias:return True
    return any(re.search(r'(?<![0-9a-z])'+re.escape(n[6:])+r'(?![0-9a-z])',x,re.I) for n in alias if re.fullmatch('AT[0-9]{4}[A-Z]{2,6}',n))
class Desk:
    def __init__(self,t,docs,arrivals,day,hist,task):
        self.db={d['id']:d for d in docs};self.new=arrivals;self.t=t;self.day=day
        self.history=hist;self.words=task;self.s=Shelf(docs,arrivals,hist)
        self.old=set(self.db)-set(arrivals)
        self.focus=re.findall(r'[A-Za-z]{3,}',task)
        self.focus=[s for s in self.focus if s.casefold() not in ('utc','gcn')]
        self.ids={k:names(body(d)) for k,d in self.db.items()}
        self.cites={k:refs(d['body'],self.db)-{k} for k,d in self.db.items()}
        self.alias=set().union(*(self.ids[k] for k in self.new))
        self.links=set().union(*(self.cites[k] for k in self.new))
        self.epoch=day+'T23:59:59.999Z'
        self.visible=fp(dict(archive=docs,new=arrivals,previous=hist,day=day,task=task))
        self.base={k for k,d in self.db.items() if self.contains(body(d))}
        self.related=set().union(*(self.ids[k] for k in self.base))
        self.beacons={k for k in self.db if self.ids[k]&self.related or self.cites[k]&self.base}
        self.watched=self.related&self.alias
        self.now=set(arrivals)
        self.index='\n'.join('['+k+'] '+self.db[k]['utc'][:16]+' '+self.db[k]['title'] for k in arrivals)
        self.raw={k:self.s.render(k) for k in self.db}
        self.oldlines=work_lines(hist)
    def contains(self,text):return any(k.casefold() in text.casefold() for k in self.focus)
    def ranking(self):
        bm=self.s.rank(' '.join(self.focus)) or self.s.rank(self.words)
        pos={k:i for i,k in enumerate(bm)}
        # The no-memory option is an active, expanded retrieval policy, not an empty handoff.
        main={k for k in self.db if self.contains(self.db[k]['title'])}
        frontier=(main|self.base|self.beacons)&self.now
        cited=set().union(*(self.cites[k] for k in frontier))
        def rank(k):
            d=self.db[k];same=self.ids[k]&self.watched
            return (0 if k in main and k in self.now else
                    1 if k in self.base and k in self.now else
                    2 if k in self.beacons and k in self.now else
                    3 if k in cited and k in main else
                    4 if same else
                    5 if k in cited else
                    6 if k in main else
                    7 if k in self.now else 8,
                    -len(same),pos.get(k,100000),-int(re.sub(r'\D','',d['utc'])))
        relevant=self.base|self.beacons|cited|frontier|set(bm)
        if not relevant:relevant=set(self.new)
        return sorted(relevant,key=rank)
    def shortlist(self,k):
        # Contextual excerpts for large tables. No loss in the retrievable original.
        lines=lines_of(self.db[k]['body']);near=set()
        for j,s in lines.items():
            if self.contains(s) or names(s)&self.watched or refs(s,self.db)&self.base:
                near.update(range(j-2,j+3))
        keep=sorted((near|set(list(lines)[:3]))&set(lines))
        return keep if near else []
    def assemble(self,order,anchors,limit):
        # Prefer whole articles. Where an unusually long article would crowd others
        # first take anchors and their local context. Fill at most the requested volume.
        chosen={};left=limit;primary=set(anchors)
        def insert(k,ns):
            nonlocal left
            if ns==[]:return
            existing=chosen.get(k,[])
            if existing is None:return
            if ns is not None:ns=sorted(set(existing)|set(ns))
            s=self.s.render(k,ns);cost=tokens(s)+3
            if k in chosen:cost-=tokens(self.s.render(k,existing))+3
            if cost<=left:chosen[k]=ns;left-=cost
        if primary and self.now.intersection(order):
            # First secure all currently selected new anchors if they fit. Whole
            # documents can still be upgraded below after other anchors are covered.
            for k in order:
                if k in self.now and k in primary:insert(k,sorted(anchors[k]))
        for k in order:
            if k not in primary:continue
            ns=sorted(anchors[k])
            if tokens(self.s.render(k,ns))>left:
                for n in ns:insert(k,[n])
            else:insert(k,ns)
        # Keep a compact direct hit for each very long notice ahead of the long tail.
        for k in order:
            if left<=25:break
            if tokens(self.raw[k])>max(2000,limit//3) and (k in self.base|self.beacons or k in primary):
                insert(k,self.shortlist(k))
        for k in order:
            if left<=25:break
            if tokens(self.raw[k])>max(2000,limit//3):continue
            insert(k,None)
            if k not in chosen:insert(k,self.shortlist(k))
        for k in order:
            if left<=25:break
            insert(k,None)
        return chosen
    def render(self,chosen):
        return '\n'.join(self.s.render(k,ns) if ns is None else '〔节选〕'+self.s.render(k,ns) for k,ns in chosen.items())
    def work(self,cap):
        recent_tag,last=recent(self.history)
        if not last:return '无已提交旧稿。'
        headline='最近已交 '+recent_tag+'。各期均可 HISTORY 调取。'
        prev='\n'.join('['+f+']\n'+content for f,content in sorted(last.items()))
        if tokens(headline+prev)+6<=cap:return headline+'\n'+prev
        parts=[headline+' 长稿分段，未附部分可查。']
        for line in prev.splitlines():
            if tokens('\n'.join(parts)+line)+6>cap:break
            parts.append(line)
        return '\n'.join(parts)
    def opening(self,bulletin,order,anchors):
        # Exact mixed packet budget includes current index and supplied earlier file contents.
        parts=['当班新增目录（旧目录见 INDEX）\n'+self.index,'本组前稿\n'+self.work(OPEN-tokens(self.index)-128)]
        header='\n'.join(parts)
        if bulletin:
            # Reserve up to one quarter of capacity for original evidence before
            # any optional registration rows. Never evict an actual short prior file.
            reserve=min(OPEN//4,sum(tokens(self.raw[k])+6 for k in order if k in self.now))
            spans=[];used=tokens(header)+65+reserve
            for s in bulletin:
                x=tokens(s)+2
                if used+x<=OPEN:spans.append(s);used+=x
                else:spans.append('〔记录未附全，原件可查〕');break
            header+='\n'+'\n'.join(spans)
        available=OPEN-tokens(header)-45
        order=list(dict.fromkeys([k for k in order if k in self.now]+list(order)))
        chosen=self.assemble(order,anchors,available)
        while True:
            opening=header+'\n原件（节选给出物理行号，可继续查阅）\n'+self.render(chosen)
            if tokens(opening)<=OPEN:break
            if not chosen:raise ValueError('header too large')
            chosen.popitem()
        return opening,chosen
    def direct(self):return self.opening([],self.ranking(),{})

