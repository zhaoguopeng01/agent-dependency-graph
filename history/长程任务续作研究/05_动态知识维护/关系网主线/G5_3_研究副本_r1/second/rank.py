"""r2: compare competing premises and show a checkable numeric hypothesis.
Neither similar words nor a successful arithmetic match warrant a factual approval.
"""
import re,sys,math
from itertools import combinations
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from host import Review,sha,canonical
from impact import spans,words,quantities,align,REF,normalize

def lexical(line):
    # Preserve case-bearing isolated identifiers that normal prose tokenization drops.
    ids={'@'+t for t in re.findall(r'\b[A-Z]\b',line)}
    return set(words(line))|ids

def competing(old,binding,body):
    """If a rival clause has stronger scope overlap, show the rival first.
    Explicit anchors, possible calculations and inferred role bridges stay in review."""
    terms=lexical(body)
    rows=[(p,i,j,lexical(s),normalize(s)) for p,v in old.items() for i,j,s in spans(v)]
    selected=[]
    shadow=[]
    for edge in binding['links']:
        point=(edge['path'],edge['line'],edge['clause'])
        record=next((r for r in rows if r[:3]==point),None)
        if not record or set(edge['why'])&{'cited','verbatim','role-candidate','possible-sum','possible-binary'}:
            selected.append(edge);continue
        t=record[3]
        # Compete only overlapping propositions. An explicit multi-source statement
        # is not scoped down by one matching identifier.
        rivals=[]
        for q,i,j,u,raw in rows:
            if (q,i,j)==point or not t&u:continue
            better=(u-t)&terms;mine=(t-u)&terms
            if better and not mine and u&terms and t&terms and (t&terms)<(u&terms):
                rivals.append([q,i,j])
        if rivals:shadow.append(dict(pointer=point,prefer=rivals))
        else:selected.append(edge)
    return dict(binding,links=selected),shadow

def numbers(s):
    # Reject ranges, dates, decimals, embedded IDs and multi-value records.
    text=REF.sub('',s)
    if re.search(r'\d[.:/,%-]\d|[a-zA-Z]\d|\d[a-zA-Z]|-\d',text):return None
    n=quantities(text)
    if len(n)!=1:return None
    v=next(iter(n))
    return v if v>1 else None

def arithmetic(a,b):
    return {'sum':a+b,'difference':a-b,'reverse-difference':b-a,
            'product':a*b,'ratio':Fraction(a,b),'reverse-ratio':Fraction(b,a),
            'mean':Fraction(a+b,2),'percentage':Fraction(a*100,b),
            'reverse-percentage':Fraction(b*100,a)}
def hypotheses(source,seen,body):
    facts=[]
    for p,t in sorted(source.items()):
        if (p,sha(t)) not in seen:continue
        for i,j,s in spans(t):
            n=numbers(s)
            if n is not None:facts.append((p,i,j,n,s))
    if len(facts)>16:return [],'scope-overflow'
    matches=[]
    for _,_,s in spans(body):
        value=numbers(s)
        if not value:continue
        for a,b in combinations(facts,2):
            if value in (a[3],b[3]):continue
            # Shared input topic or corroborating word overlap, not arbitrary pairs.
            if not (lexical(a[4])&lexical(b[4]) or
                    (lexical(a[4])&lexical(s) and lexical(b[4])&lexical(s))):continue
            for op,answer in arithmetic(a[3],b[3]).items():
                if answer==value:
                    matches.append(dict(left=a[:4],right=b[:4],operation=op,result=value,
                                        status='hypothesis',can_authorize=False))
    return matches,'possible' if matches else 'unknown'
def project(proof,old,updates):
    operands=[]
    for p,i,j,n in (proof['left'],proof['right']):
        if p not in updates:operands.append(n);continue
        target=align(old[p],updates[p],i)
        if not target:return None
        lines=[numbers(s) for k,h,s in spans(updates[p]) if k==target and h==j]
        if len(lines)!=1 or lines[0] is None:return None
        operands.append(lines[0])
    return str(arithmetic(*operands)[proof['operation']])

class Ranked(Review):
    def write(self,p,text):
        super().write(p,text)
        proofs,status=hypotheses(self.docs,self.seen(),text)
        self.entries[p]['numeric']=dict(status=status,proofs=proofs,
                                      heads={k:sha(s) for k,s in self.docs.items() if (k,sha(s)) in self.seen()})
    def apply(self,old,updates,bindings):
        # Let the original layer retain all its alerts. Store an independent
        # comparison at the instant of change. Only shadows are demoted.
        if old is not self.docs:return super().apply(old,updates,bindings)
        from impact import Index
        indexed=Index(old)
        compact={};contrasts={};numbers_to_review={}
        for path,b in bindings.items():
            compact[path],contrasts[path]=competing(old,b,self.work[path])
            numeric=self.entries[path].get('numeric',{})
            for h in numeric.get('proofs',[]):
                pair=[h['left'],h['right']]
                if not any(p in updates for p,i,j,n in pair):continue
                if not all(p in old and sha(old[p])==numeric['heads'].get(p) for p,i,j,n in pair):
                    numbers_to_review.setdefault(path,[]).append(dict(status='stale',can_authorize=False))
                    continue
                numbers_to_review.setdefault(path,[]).append(dict(h,if_unchanged_rule=project(h,old,updates)))
                for p,i,j,n in pair:
                    if p not in updates:continue
                    compact[path]['links'].append(dict(path=p,line=i,clause=j,why=['possible-binary'],source_sha=sha(old[p])))
        self.recommended=indexed.notify(compact,updates)
        self.contrasts=contrasts;self.numerics=numbers_to_review
        super().apply(old,updates,bindings)
        for d,changes in self.recommended.items():
            for x in changes:
                if 'possible-binary' in x['why']:
                    self.pending.setdefault(d,[]).append(dict(x,event=self.stage,target_sha=sha(self.work[d]),
                       previous=sha(old[x['source']]),revision=sha(updates[x['trigger']]),
                       old_excerpt=old[x['source']].splitlines()[x['line']-1]))
    def review(self):
        record=super().review()
        record['r1']=record['first']
        record['first']=sorted(set(getattr(self,'recommended',{}))|set(getattr(self,'numerics',{})))
        record['conditional']=getattr(self,'numerics',{})
        record['contrasts']=getattr(self,'contrasts',{})
        record['union']=sorted(set(record['union'])|set(record['first']))
        record['unresolved']=sorted(set(record['unresolved'])|(set(record['union'])-set(record['first'])))
        return record
