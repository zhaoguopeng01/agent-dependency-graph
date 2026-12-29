"""Paired cross-draft tests, version changes and conditional fallbacks. No formal task."""
import sys,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from replay import Review,GraphAdapter,require,sha,canonical,write,HERE
from impact import citations
from collections import Counter

def pair(op,order,delay,index):
    terms=['The amber cart carries twelve numbered audio receivers.\n','The grey cart carries twelve numbered video receivers.\n']
    paths=['work/w1.md','work/w2.md']
    rows={'work/m1.md':'Set out twelve receivers from the amber trolley.',
          'work/m2.md':'Set out twelve receivers from the grey trolley.',
          'work/m3.md':'Assign twenty-four handsets across the two loads.',
          'work/m4.md':'Switch on the reading desk lamp.',
          'work/m5.md':'Packing memo\n'+terms[0],'work/m6.md':'Packing memo\n'+terms[1]}
    public={'inputs/calendar.md':'Keep the room inventory current.\n'}
    task='Maintain the instrument register and the internal notes.'
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        r=Review(GraphAdapter(root))
        try:
            r.start(1,public,task)
            for p,t in zip(paths,terms):r.write(p,t)
            for p,t in rows.items():
                for k in order:
                    path=paths[k]
                    if op=='open':r.observe(path,r.g.query('open',path=path)['text'],via='native-open')
                    if op=='read':r.read(path)
                r.write(p,t)
            r.g.query('list')
            if delay:
                r=Review.resume(root,*r.close_stage())
                r.start(2,public,task)
            r.write(paths[index],terms[index].replace('twelve','nine'))
            result=r.review()
            require(not r.g.snapshot()['reviews'],'no approvals')
            r.g.end_stage()
            return {k:[p for p in v if p in rows] for k,v in result.items() if k in ('first','native','union')}
        finally:r.g.close()

def pairs():
    out={}
    for op in ['read','open','neither']:
        tally={k:Counter() for k in ['first','native','union']}
        for order in [[0,1],[1,0]]:
            for restart in [False,True]:
                for index in [0,1]:
                    answers=pair(op,order,restart,index)
                    gold={'paraphrase':f'work/m{1+index}.md','total':'work/m3.md','quote':f'work/m{5+index}.md'}
                    for method,marked in answers.items():
                        for k,v in gold.items():tally[method][k]+=int(v in marked)
                        tally[method]['extra']+=len(set(marked)-set(gold.values()))
        out[op]=tally
    return out

def bounds():
    # Existing published format only; no scored keys or hidden history.
    sample=HERE.parents[1]/'论文实验线/准备_v3_待审/科研任务/对外样例'
    text=(sample/'work/sources.csv').read_text()
    docs={'inputs/'+p.relative_to(sample/'inputs').as_posix():p.read_text() for p in (sample/'inputs').rglob('*') if p.is_file()}
    refs,errors=citations(text,docs)
    require(len(refs)==8 and not errors,'sample citations')
    require(len({x['doc'] for x in refs if x['topic']=='route'})==4,'preserve parallel sources')
    require(not citations('a.md:1',{'a.md':'b','inputs/a.md':'c'})[0],'ambiguous')
    require(not citations('../a.md:1',docs)[0],'traversal')
    require(not citations('T01/protocol.md:9999',docs)[0],'range')
    return dict(refs=len(refs),rejected=3,topic_roles_not_inferred=True)

def changes():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        r=Review(GraphAdapter(root))
        p='inputs/a.md';w='work/x.md'
        a='Heading\nRed catalog has 33 objects.\nEnd\n'
        b='Heading\nEnd\n'
        c='Heading\nRed catalog has 52 objects.\nEnd\n'
        allfiles={1:{p:a},2:{p:b},3:{p:c}}
        def perform(op,path,stage=None,lo=1,hi=None):
            require(op=='read','only reads')
            return ''.join(allfiles[stage or r.stage][path].splitlines(True)[lo-1:hi])
        try:
            r.start(1,{p:a},'Prepare the catalog.')
            require('33' in r.public_read(perform,p,lo=2,hi=2),'partial')
            r.write(w,'Red catalog: 33 objects. (a.md:2)')
            require(any(x['read_span'] and not x['read'] for x in r.bindings[w]['links']),'read state')
            data,pin=r.close_stage()
            try:r=Review.resume(root,data+' ',pin)
            except ValueError:pass
            else:raise AssertionError('forged state')
            r=Review.resume(root,data,pin)
            r.start(2,{p:b},'Different work order.')
            report=r.review()
            require(w in report['unresolved'] and any(x['text']==b and x['line'] is None for x in report['checks'][w]),'wrong line on deletion')
            require('33' in r.public_read(perform,p,stage=1,lo=2,hi=2) and not r.seen(),'previous')
            try:r.public_read(lambda *args,**kw:'changed',p,stage=1)
            except ValueError:pass
            else:raise AssertionError('wrong old body')
            r.write(w,'Red catalog: record withdrawn.')
            r=Review.resume(root,*r.close_stage())
            r.start(3,{p:c},'Check again.')
            post=r.review()
            require(w in post['unresolved'] and r.retired and r.retired[0]['head']!=sha(r.work[w]),'unresolved prior after rewrite')
            r.g.end_stage()
        finally:r.g.close()
    return 'partial, prior, tamper, deletion, three orders, rewrite, unresolved'

def page():
    with tempfile.TemporaryDirectory() as tmp:
        p='inputs/volume.md';s='旧版核验.\n'+'abcde '*1800+'end\n'
        r=Review(GraphAdapter(Path(tmp).resolve()))
        try:
            r.start(1,{p:s},'Review document.')
            rev=r.pointers()[p]['rev']
            require(r.fetch(p,rev)==s and r.records[0]['pages']>1,'continuation')
            r.g.end_stage();return r.records[0]
        finally:r.g.close()

if __name__=='__main__':
    out={'pairs':pairs(),'sample':bounds(),'changes':changes(),'page':page()}
    print(canonical(out))
    if '--save' in sys.argv:write(HERE/'evidence/edges.json',out)
