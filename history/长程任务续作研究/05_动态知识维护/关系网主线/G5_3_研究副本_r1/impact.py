"""Additive review index for the G5.3 research copy. Inputs are visible artefacts only.
No approval, fact substitution, implicit rewrite, or access to evaluator labels.
"""
import csv, hashlib, io, itertools, math, re, unicodedata
from collections import defaultdict
from difflib import SequenceMatcher


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()

def normalize(s):
    return unicodedata.normalize('NFKC', s).casefold()

def spans(text):
    for i, line in enumerate(text.splitlines(), 1):
        for j, sent in enumerate(re.split(r'(?<=[.!?])\s+|(?<=[。！？;；])\s*',line)):
            if sent.strip():
                yield i, j, sent.strip()

def resolve(raw, paths):
    if any(t in ('','.','..') for t in raw.split('/')) or '\\' in raw:
        return None
    matches={raw,'inputs/'+raw}&paths
    return next(iter(matches)) if len(matches)==1 else None

REF=re.compile(r'(?<![\w./-])([\w./-]+\.\w+):(?:L)?(\d+)(?:-(?:L)?(\d+))?(?![\w-])')

def citations(text, docs):
    """Return anchored provenance, not an assertion that a claim is true."""
    entries=[('',p,a,b or a) for p,a,b in REF.findall(text)]
    errors=[]
    if text.splitlines() and {'path','first','last'}<=set(text.splitlines()[0].strip().split(',')):
        try:
            for row in csv.DictReader(io.StringIO(text),strict=True):
                entries.append((row.get('topic',''),row['path'],row['first'],row['last']))
        except (csv.Error, KeyError):
            errors.append('malformed reference table')
    good=[]
    for topic,raw,first,last in entries:
        path=resolve(raw or '',docs.keys())
        if not path:
            errors.append('unknown or ambiguous: '+str(raw));continue
        lines=docs[path].splitlines(keepends=True)
        if first==last=='*':
            first,last=1,len(lines)
        try:
            a,b=int(first),int(last)
            if not 1<=a<=b<=len(lines):raise ValueError
        except (TypeError, ValueError):
            errors.append('invalid interval: '+path);continue
        good.append(dict(topic=topic,path=path,first=a,last=b,doc=sha(docs[path]),
                         span=sha(''.join(lines[a-1:b]))))
    return good,errors

NUMS={w:i for i,w in enumerate(('zero one two three four five six seven eight nine ten eleven twelve '
        'thirteen fourteen fifteen sixteen seventeen eighteen nineteen').split())}
NUMS.update({w:i*10 for i,w in enumerate('twenty thirty forty fifty sixty seventy eighty ninety'.split(),2)})
NUMS['dozen']=12
STOP=set('a an the be have to of is its it this that there these those were was do with over under by and from only into up down between not or for as will can could on your in one at has had are our my you has been use used using may their than about any keep other some should more all where new old current each'.split())
def words(s):
    for x in re.findall(r'[\u3400-\u9fff]+|[a-z0-9]+',normalize(REF.sub(' ',s))):
        if x[0]>='\u3400':
            yield from (x[i:i+2] for i in range(len(x)-1))
        elif x not in STOP and x not in NUMS and not x.isdigit() and len(x)>1:
            yield x[:-3] if x in {'northern','eastern','southern','western'} else x[:-1] if len(x)>4 and x.endswith('s') and not x.endswith('ss') else x

def quantities(s):
    out=set(); tens=None
    for x in re.findall('[a-z]+|[0-9]+',normalize(REF.sub(' ',s))):
        n=int(x) if x.isdigit() and len(x)<13 else NUMS.get(x)
        if n is not None:
            if tens and n<10:
                out.discard(tens);out.add(tens+n)
            else:out.add(n)
        tens=n if n and 20<=n<=90 and n%10==0 else None
    return out

def keys(s):
    return {normalize(v) for v in re.findall(r'\b(?:[A-Z][a-z]{2,}|[A-Z]{2,}[0-9]*|[A-Za-z]+\d+)\b',REF.sub(' ',s)) if normalize(v) not in STOP|NUMS.keys()}

def align(old,new,line):
    """Old 1-based row to unique new row. Never guess after a split or deletion."""
    for op,a,b,c,d in SequenceMatcher(None,old.splitlines(),new.splitlines(),autojunk=False).get_opcodes():
        if a<line<=b:
            if op=='equal' or (op=='replace' and b-a==d-c==1):
                return c+line-a
            return 0
    return 0

def changed_lines(old,new):
    out=set()
    for tag,a,b,c,d in SequenceMatcher(None,old.splitlines(),new.splitlines(),autojunk=False).get_opcodes():
        if tag!='equal':
            out.update(range(a+1,b+1))
            if tag=='insert':out.add(max(1,a))
    return out

class Index:
    """Compile source records once. Incoming task text and draft paths are not matching features."""
    def __init__(self, docs):
        self.docs=dict(docs)
        self.rows=[]
        self.post=defaultdict(set)
        self.by_number=defaultdict(set)
        for p,s in sorted(docs.items()):
            for i,j,sentence in spans(s):
                t=set(words(sentence))
                k=len(self.rows)
                self.rows.append((p,i,j,sentence,t,keys(sentence),quantities(sentence)))
                for w in t:self.post[w].add(k)
                for n in self.rows[k][6]:self.by_number[n].add(k)
        self.w={t:math.log(1+len(self.rows)/len(v)) for t,v in self.post.items()}
        self.entities=set().union(*(x[5] for x in self.rows))
        self.labels={t for t in self.entities if 0<len(self.post[t])<=max(2,len(self.docs)//4)}
    def bind(self, body, reads):
        refs,errors=citations(body,self.docs)
        edges=defaultdict(set)
        def add(k,kind):
            edges[k].add(kind)
        for x in refs:
            for k,(p,i,*rest) in enumerate(self.rows):
                if p==x['path'] and x['first']<=i<=x['last']:add(k,'cited')
        for _,_,s in spans(body):
            ds=set(words(s));dn=quantities(s)
            names=ds&self.labels
            scored=[]
            picks=set().union(*(self.post.get(w,set()) for w in ds))
            for k in picks:
                p,i,j,line,t,e,nums=self.rows[k]
                overlap=ds&t
                shared=names&t
                exact=normalize(line) in normalize(s) and len(line)>=10
                if exact:add(k,'verbatim')
                if shared:add(k,'identifier')
                if names and not shared and e&self.labels:
                    if len(overlap)>=2 and any(len(self.post[w])==1 for w in overlap):add(k,'distinct-term')
                    continue
                if len(overlap)>=2 or shared or (dn&nums and overlap):
                    score=sum(self.w[x] for x in overlap)*(1+0.4*bool(nums&dn)+0.6*bool(shared))
                    scored.append((score,k))
                elif len(overlap)==1 and len(self.post[next(iter(overlap))])==1:
                    scored.append((self.w[next(iter(overlap))],k))
            best=max([v for v,k in scored],default=0)
            for value,k in scored:
                if value>=best*0.75:
                    add(k,'terms')
            # Resolve a role in an older statement to the named entity it points to.
            # Only follow one uniquely distinguished capitalized subject per clause.
            for value,k in scored:
                p,i,j,line,t,e,nums=self.rows[k]
                if value<best*0.75:continue
                bridges={w for w in e&self.labels if len({self.rows[m][0] for m in self.post[w]})>1}
                if len(bridges)==1 and not (names & bridges) and (ds&t):
                    for h in self.post[next(iter(bridges))]:
                        if self.rows[h][0]!=p:
                            add(h,'role-candidate')
            # When a measured value plus a unit has no lexical anchor, a unique
            # prior number remains a question, never proof of causation.
            for n in dn:
                rows=self.by_number.get(n,())
                if not scored and n>1 and len(rows)==1:add(next(iter(rows)),'quantity-only')
            self._combined(s,dn,reads,add)
        links=[]
        for k,types in sorted(edges.items()):
            p,i,j,s,t,e,n=self.rows[k]
            links.append(dict(path=p,line=i,clause=j,hash=sha(s),why=sorted(types),
                             read=(p,sha(self.docs[p])) in reads,certainty='review-only'))
        return dict(links=links,refs=refs,errors=errors,body_sha=sha(body))
    def _combined(self,s,dn,reads,add):
        # A bounded arithmetic hypothesis. No semantic claim is approved by coincident values.
        if not dn or not re.search(r'\b(?:both|combined|total|altogether|across|sum|together|overall|aggregate|net|joint)\b|合计|共有|总计|共计',normalize(s)):return
        rows=[(k,next(iter(a[6]))) for k,a in enumerate(self.rows)
              if len(a[6])==1 and (a[0],sha(self.docs[a[0]])) in reads]
        if not 2<=len(rows)<=12:return
        for n in dn:
            for count in range(2,min(len(rows),4)+1):
                for combo in itertools.combinations(rows,count):
                    if sum(x[1] for x in combo)==n:
                        for k,v in combo:add(k,'possible-sum')
    def notify(self,bindings,updates):
        reasons=defaultdict(list)
        changes={p:changed_lines(self.docs[p],v) for p,v in updates.items() if p in self.docs}
        for d,b in bindings.items():
            for a in b['links']:
                p,i=a['path'],a['line']
                if p not in self.docs or a.get('source_sha',sha(self.docs[p]))!=sha(self.docs[p]):continue
                if i in changes.get(p,()):
                    reasons[d].append(dict(kind='replaced',trigger=p,source=p,line=i,new_line=align(self.docs[p],updates[p],i),why=a['why']))
            for p,v in updates.items():
                # Also inspect inserted statements. The fact that the new record
                # exists on a new path is not evidence for or against its authority.
                old=self.docs.get(p,'')
                delta=changed_lines(v,old)
                if old and len(v.splitlines())<=len(old.splitlines()):continue
                for i,_,line in spans(v):
                    if i not in delta:continue
                    t=set(words(line))
                    for a in b['links']:
                        q=a['path']
                        if q not in self.docs or a.get('source_sha',sha(self.docs[q]))!=sha(self.docs[q]):continue
                        orig=next(txt for i0,j0,txt in spans(self.docs[q]) if i0==a['line'] and j0==a['clause'])
                        overlaps=t&set(words(orig))
                        same_name=overlaps&self.labels
                        local=t&self.labels
                        inherited=set(words(v.splitlines()[i-1]))&self.labels
                        if not local and len(inherited)==1:local=inherited
                        if local and set(words(orig))&self.labels and not local&set(words(orig)):continue
                        if (same_name or len(overlaps)>=2 or (q in line and '/' in q)):
                            reasons[d].append(dict(kind='possible-amendment',trigger=p,source=q,
                                 line=a['line'],new_line=i,why=sorted(overlaps)))
        return dict(reasons)
