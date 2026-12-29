"""Post-intake guard for partial coverage, independent of the original proposed state.
Such a queue is not a successful model review. A separate, pinned review is required.
"""
from lifecycle9 import *
from collections import defaultdict
import re
QUALIFIER=re.compile(r'(?P<end>[。！？](?:\s*))(?P<tail>(?:(?:原组|报告|作者|团队|研究者|数据|结果|据此|因此|初步|我们|原报)?(?:认为|推测|可能|推断|建议|提示|表明|可见|说明|判断|推论|考虑)|故应|由此).+)$')
def separate(r):
    """Keep old unedited claim as evidence. Split only as unconfirmed candidates."""
    txt=r['text']
    hit=QUALIFIER.search(txt)
    if not hit or not re.search(r'\d',txt[:hit.start()]):return None
    base=r['key']
    suffix=sha(fmt([r['scope'],r['text'],r['pins']]))[:16]
    measured=base+'/observation/'+suffix
    key=base+'/inference/'+suffix
    fact=dict(deepcopy(r),key=measured,use='',state='pending')
    rows,edges=fragment(fact,dict(quote=hit['tail'],key=key,requires=[measured],
                scope=r['scope'],use='先核旧陈述与下游决策关系'))
    return dict(original=base,rows=rows,requires=edges,source=fp(r))
def queue(z,g,raw,view,limit=4096):
    """Read missing exact physical line(s) with provenance. No whole-file upgrades.
    Missing content cannot be approved by analogy or by presence of some other pin."""
    if type(limit) is not int or limit<0:raise ValueError('budget')
    access=deepcopy(view)
    units=[];requested=defaultdict(set)
    for proposal in raw['changes']:
        k=proposal['key'].strip();pins,err=anchors(proposal['evidence'],z)
        missing={i:sorted(set(ns)-set(access.get(i,[]))) for i,ns in pins.items() if access.get(i,[]) is not None}
        missing={i:ns for i,ns in missing.items() if ns}
        if not missing and not err:continue
        buf={s:sorted(ns) for s,ns in requested.items()};stamp={}
        for i,ns in missing.items():
            doc=z.db[i]
            if doc['utc']>z.epoch:raise ValueError('future source')
            version=sha(fmt([doc['title'],doc['body']]))
            if i in g.bank.docs and (g.bank.docs[i]['version']!=version or g.bank.docs[i]['at']!=doc['utc']):
                err.append('changed identity')
            stamp[i]=version
            buf[i]=sorted(set(buf.get(i,[]))|set(ns))
        fulfilled=not err and tokens(z.render(buf))<=limit
        if fulfilled:
            for i,ns in missing.items():requested[i].update(ns)
        bond=dict(at=z.epoch,proposal=proposal,previous=g.table.get(k),previous_groups=g.rules.get(k,[]),
                  missing=missing,versions={i:sha(fmt([z.db[i]['utc'],z.db[i]['title'],z.db[i]['body']])) for i in pins})
        units.append(dict(key=k,missing=missing,versions=stamp,read=fulfilled,bond=bond,ticket=fp(bond),
                          reason=err or (['over budget'] if not fulfilled else [])))
    docs={i:sorted(ns) for i,ns in requested.items()}
    body=z.render(docs)
    return dict(units=units,proof=docs,text=body,tokens=tokens(body),sha=sha(body),pending=[u['key'] for u in units])
def adjudicate(z,job,decisions):
    """Scope decisions to this single review. Require exact source, text and identity."""
    require(job['sha']==sha(z.render(job['proof']))==sha(job['text']),'wrong review material')
    lookup={u['key']:u for u in job['units']}
    require(len(lookup)==len(job['units']),'ambiguous key')
    reviewed={}
    for decision in decisions:
        k=decision['key'];org=lookup[k]
        require(org['read'] and k not in reviewed and decision['sha']==job['sha'],'unverified request')
        bond=org['bond']
        require(decision['ticket']==org['ticket']==fp(bond) and bond['at']==z.epoch
                and bond['proposal']['key'].strip()==k and bond['missing']==org['missing'],'wrong ruling')
        require(all(i in z.db and z.db[i]['utc']<=z.epoch and
                    sha(fmt([z.db[i]['utc'],z.db[i]['title'],z.db[i]['body']]))==v
                    for i,v in bond['versions'].items()),'evidence drift')
        require(decision['decision'] in ('supported','unresolved','opposed') and decision['reason'].strip(),'no ruling')
        require(all(z.db[i]['utc']<=z.epoch and sha(fmt([z.db[i]['title'],z.db[i]['body']]))==v
                    for i,v in org['versions'].items()),'source drift')
        reviewed[k]=deepcopy(decision)
    # A support ruling does not waive dependency validity in the main graph.
    return dict(reviews=reviewed,pending=sorted(k for k in lookup if reviewed.get(k,{}).get('decision')!='supported'))
