"""Build isolated work materials and separate evaluator facts, then cross-check raw feeds."""
from enroll import *
from fetch import RAW
import program,software
from events import path,ALIAS
from collections import Counter
CASES=ROOT/'cases';REF=ROOT/'assessment'
def picks():
    matches=order()
    return {domain+str(i+1).zfill(2):o for domain in ['S','T'] for i,o in enumerate([r for r in matches if r['domain']==domain][:6])}
def case(code):return read(CASES/(code+'.json'))
def reference(code):return read(REF/(code+'.json'))
def make():
    e=read(ROOT/'enrollment.json')
    assert order()==e['candidates'] and e['protocol_sha']==sha((ROOT/'取样约定.md').read_bytes())
    assert e['code']==sha((ROOT/'enroll.py').read_bytes())
    idx=picks()
    assert len({x['org'] for x in idx.values()})==12
    dossier=[]
    for code,x in idx.items():
        a,g=(program if code.startswith('T') else software).build(x)
        paths=[]
        if code.startswith('S'):
            paths=[RAW/x['key']/k for k in ('release.json','baseline.tar.gz')]
            arch=len(software.repo(x))
        else:
            paths=[path(x['slug'],0).parent/'changes.html']+[path(x['slug'],i) for i in range(g['ends'][-1]+1)]
            arch=0
        for p in paths:assert read(p.with_suffix(p.suffix+'.meta'))['sha256']==sha(p.read_bytes())
        public=[{'path':str(p.relative_to(ROOT)),'url':read(p.with_suffix(p.suffix+'.meta'))['url'],'sha':sha(p.read_bytes())} for p in paths]
        assert len(set(k for layer in a['intake'] for k in layer))==sum(map(len,a['intake']))
        assert set(g['supplement'])<=set(k for layer in a['intake'][:3] for k in layer)
        put(CASES/(code+'.json'),a);put(REF/(code+'.json'),g)
        put(REF/(code+'_supplement.json'),g['supplement'])
        def line(f):
            if code[0]=='S':return f
            return {k:[t[q] for q in ('owner','day','start','end','room','status')] for k,t in f.items()}
        truth=list(map(line,g['gold']))
        changes=[sum(l[k]!=r[k] for k in l) for l,r in zip(truth,truth[1:])]
        dossier.append(dict(code=code,source=x['key'],name=a['name'],org=x['org'],rank=x['rank'],cuts=a['dates'],incoming=list(map(len,a['intake'])),
             baseline_archive=arch,observations=public,changed_units=changes,assessed_units=len(truth[0])))
    put(ROOT/'selection.json',dossier)
    for k in 'ST':
        series=[n for z in dossier if z['code'][0]==k for n in z['changed_units']]
        print(k,'handovers',len(series),'unchanged',series.count(0),'changed units',sum(series))
if __name__=='__main__':make()
