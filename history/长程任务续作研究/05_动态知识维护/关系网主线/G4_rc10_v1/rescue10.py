"""Point completion for absent lines, and a separate unverified path for
literal references from a proposal lacking a usable evidence field."""
from base10 import *
from review9 import queue
import re

def gaps(n,s,pages,limit=4096):
    require(type(limit) is int and 0<=limit<=OPEN,'rescue budget')
    audit=n.review(s,pages)
    batch=sum(pages,[])
    ret=queue(s.z,n.g,{'changes':batch},s.sources,limit)
    missing=audit['unseen_or_invalid']
    pointed=set(ret['pending'])
    extra={};unbound={}
    for c in batch:
        k=c['key'].strip()
        if k not in missing or c['evidence']:continue
        names=set(re.findall(r'(?<![\w.-])[A-Za-z0-9][A-Za-z0-9_.-]{2,}(?![\w.-])',
                             ' '.join(c[x] for x in ('scope','text','use')),flags=re.ASCII))
        available=sorted(names&s.z.db.keys())
        unbound[k]=dict(possible=available,read=False)
        if not available:continue
        trial=extra|dict.fromkeys(available)
        data='未给可核行号。按显式编号回查，待核。\n'+s.z.render(trial)
        if ret['tokens']+tokens(data)<=limit:
            extra=trial
            unbound[k]['read']=True
    alt='未给可核行号。按显式编号回查，待核。\n'+s.z.render(extra) if extra else ''
    require(pointed<=set(audit['held']),'unsupported hidden decision')
    return dict(held=audit['held'],unavailable=missing,exact=ret['pending'],read=sum(x['read'] for x in ret['units']),
                unbound=unbound,missed=sorted(set(missing)-pointed-set(unbound)),point_tokens=ret['tokens'],
                hint_tokens=tokens(alt),hint=alt,material=ret['text'],can_authorize=False)
