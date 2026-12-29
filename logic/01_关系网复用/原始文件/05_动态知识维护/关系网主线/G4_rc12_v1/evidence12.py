"""On-demand evidence hints. Rule cues expand evidence only, never judge uses."""
import re
from local12 import require,fmt,tokens,fp
from retrieval_s import names
# New topics use a corpus adapter supplying stable entity names. The fallback
# takes explicit identifiers with both digits and letters, not ordinary words.
def entities(s):
    return names(s)|{re.sub('[ _-]','',m).casefold() for m in
        re.findall(r'(?i)(?<![A-Z0-9])[A-Z][A-Z_-]*[0-9]+[A-Z0-9_-]+(?![A-Z0-9])',s)}
def augment(scope,docs,pins):
    """Look back from the subject to all mentions in cited originals, incl. uncited qualifications.
    Include governing section titles. No inference of support from a lexical match."""
    lex=entities(scope)
    result={}
    for sid,raw in pins.items():
        lines=docs[sid]['body'].splitlines()
        require(raw and all(type(i)==int and 1<=i<=len(lines) for i in raw),'bad pin')
        selected=set(raw); heads={}
        for i,line in enumerate(lines,1):
            h=re.match(r'^\s*(#{1,6})\s+',line)
            if h:
                level=len(h[1]);heads={l:n for l,n in heads.items() if l<level};heads[level]=i
            if i in selected or entities(line)&lex:
                selected.add(i);selected.update(heads.values())
        result[sid]=sorted(selected)
    return result
def merge_lines(*items):
    r={}
    for item in items:
        for k,v in item.items():
            require(type(k)==str and type(v) in (list,tuple) and v and all(type(i)==int and i>0 for i in v),'pin format')
            r[k]=sorted(set(v)|set(r.get(k,[])))
    return r
