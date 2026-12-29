"""Summarize saved timepoint records, checking counts directly against outcome hashes."""
import json
from collections import Counter
from cases5 import HERE,PKG,CONF
def load(name):
    return json.loads((HERE/(name+'.json')).read_bytes())
def totals(codes):
    reports={c:load(c) for c in codes}
    result={'edges':{},'methods':{}}
    counts=Counter()
    links=set()
    changed=[]
    for c,r in reports.items():
        counts.update(r['edges']['totals'])
        ref=r['methods']['full']['timeline']
        g=r['methods']['G5']['timeline']
        for i,step in enumerate(g):
            for k,src in step['edges'].items():
                links.update((c,k,p) for p in src)
                if i and g[i-1]['edges'][k]!=src:changed.append([c,i,k])
        for m,table in r['methods'].items():
            raw=table['timeline']
            for i in range(1,len(raw)):
                now,previous=raw[i],raw[i-1]
                differ=lambda a,b:{k for k in a if a[k]!=b[k]}
                due=differ(ref[i]['values'],ref[i-1]['values'])
                bad=differ(ref[i]['values'],now['values'])
                old=differ(ref[i-1]['values'],previous['values'])
                assert sorted(due)==now['due'] and sorted(bad)==now['bad']
                assert sorted(bad&due)==now['miss'] and sorted(bad-due-old)==now['harm']
                assert sorted(set(now['ran']).intersection(now['values'])-due)==now['extra']
                assert sorted(bad&old)==now['old_wrong_again']
            result['methods'].setdefault(m,Counter()).update(table['totals'])
    result['edges']=dict(counts,distinct=len(links),changed_inputs=changed)
    return result
def report():
    a={desc:totals(codes) for desc,codes in [
        ('packages',PKG),('meetings',CONF),('combined',PKG+CONF),('packages_whole',('P3_whole','P1_whole'))]}
    a['archive']=load('archive')['summary']
    a['entry']=load('entry')
    a['cost']=load('cost')['median']
    a['faults']=load('faults')['stats']
    return a
if __name__=='__main__':
    data=report()
    print(data['combined']['edges'])
    with open('summary.json','x') as out:json.dump(data,out,ensure_ascii=False,indent=1)
