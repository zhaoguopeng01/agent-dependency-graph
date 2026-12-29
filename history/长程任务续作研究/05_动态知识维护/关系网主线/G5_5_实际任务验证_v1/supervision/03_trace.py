"""Read-only reconstruction of both live tracks. Reader requests replay in independent temporary folders."""
from pathlib import Path as P
import re,sys,runpy,json
from collections import defaultdict,Counter
sup=P(__file__).resolve().parent
lib=runpy.run_path(str(sup/'02_check.py'))
base,arc,h,load,digest,packet=(lib[k] for k in ('base','arc','h','load','digest','packet'))
live=base/'run/live'
def contents(t):
    docs={};dates={}
    for n in range(1,t+1):
        a=load(arc/f'archive/T{n}.json')
        new=[]
        for r in a['arrival']:
            key=str(r['id'])
            name='inputs/'+key+'.txt'
            docs[name]=f'GCN {key} | {r["utc"]} | {r["title"]}\n{r["body"]}'
            dates[name]=n
            new.append(key)
    task=load(arc/'archive/brief.json')['task']+' 本班截至 '+a['through']+' UTC。'
    return docs,dates,new,task

def roles(t,arm):
    d=live/arm/str(t)
    if arm=='G' and t>1:
        yield d/'action'
        if (d/'basis').is_dir():yield d/'basis'
    yield d/'write'

def mapped_reads(q):
    data=load(q/'input.json')
    p=data['packet']
    docs={P(k).stem:s for k,s in p['files'].items()} if 'files' in p else {k:v['text'] or '' for k,v in p['evidence'].items()}
    out=defaultdict(set)
    for row in (q/'reads.jsonl').read_text().splitlines():
        query=json.loads(row)
        cmd,*args=query['cmd']
        if cmd=='doc':
            for arg in args:
                key,_,select=arg.partition(':')
                lo,hi=map(int,select.split('-')) if select else (1,10**8)
                out[key].update(range(max(1,lo),min(hi,len(docs[key].splitlines()))+1))
        if cmd in ('new','list'):
            for key in (data['new'] if cmd=='new' else docs.keys()):out[key].add(1)
        if cmd=='find':
            for key,s in docs.items():
                for i,line in enumerate(s.splitlines(),1):
                    if re.search(args[0],line,re.I):out[key].add(i)
    return out

def check(t,arm):
    docs,dates,new,task=contents(t)
    d=live/arm/str(t)
    history=[(d.parent/str(j)/'record.md').read_text() for j in range(1,t)]
    scope=load(d/'scope.json')
    assert scope['files']=={p:digest(s) for p,s in docs.items()} and scope['old']==[digest(s) for s in history]
    w=load(d/'write/input.json')
    assert w['packet']==dict(task=task,files=docs) and w['new']==new and w['history']==history
    assert w['instructions']==load(base/'run/pre/G/1/write/input.json')['instructions']
    assert set(w)=={'instructions','packet','history','new','notes'}
    if arm=='R' or t==1:assert not w['notes']
    result=dict(stage=t,arm=arm,sources=len(docs),new=len(new),readers=[])
    end=load(d/'end.json')
    prev=scope['start'][0]
    if t>1: assert prev>=load(d.parent/str(t-1)/'end.json')['time'][0]
    for q in roles(t,arm):
        page=packet(q)
        assert prev<=float((q/'READY').read_text())
        prev=page['receipt']['at']
        page['out_bytes']=(q/'answer.tsv').stat().st_size
        page['input_file_bytes']=(q/'input.json').stat().st_size
        result['readers'].append(page)
    assert prev<=end['time'][0]
    result['seconds']=end['time'][0]-scope['start'][0]
    result['cpu_seconds']=end['time'][1]-scope['start'][1]
    alltext=[];uses=[];unread=[];missing=[];parts=[]
    seen=mapped_reads(d/'write')
    for i,row in enumerate((d/'write/answer.tsv').read_text().strip().splitlines(),1):
        text,refs=row.split('|')
        alltext.append(text.strip())
        if refs.strip()=='-':missing.append(i);continue
        orig=[]
        for ref in refs.split(','):
            k,a,b=re.fullmatch(r'(\d+):(\d+)-(\d+)',ref.strip()).groups()
            a,b=int(a),int(b)
            path=f'inputs/{k}.txt'
            assert 1<=a<=b<=len(docs[path].splitlines())
            gaps=[j for j in range(a,b+1) if j not in seen[k] and docs[path].splitlines()[j-1].strip()]
            if gaps:unread.append([i,ref,gaps])
            orig.append(dict(path=path,first=a,last=b))
            parts.append([i,k,a,b,dates[path]])
        uses.append(dict(purpose='internal',action='assess',first=i,last=i,origins=orig))
    text='\n'.join(alltext)
    assert dict(text=text,uses=uses)==load(d/'draft.json')
    assert text==(d/'record.md').read_text()==end['result']['text']
    result.update(lines=len(alltext),labels=len(uses),direct_ranges=len(parts),nonblank_gaps=unread,unlabelled_lines=missing,
                  cited_older=sum(x[-1]<t for x in parts),opened_docs=sum(any(i>1 for i in seen[k]) for k in seen))
    if arm=='G':
        inspection=load(d/'inspect.json')
        assert inspection['head']==digest(text) and len(uses)==len(inspection['uses'])
        for u,v in zip(uses,inspection['uses'],strict=True):
            assert u['first']==v['first'] and u['last']==v['last'] and not v['confirmed']
            for f,g in zip(u['origins'],v['origins'],strict=True):
                assert all(g[k]==a for k,a in f.items())
                assert g['stage']==t and g['head']==digest(docs[f['path']]) and g['read'] and not g['confirmed']
        plan=load(d/'plan.json')
        pin=plan.pop('ticket')
        assert pin==digest(json.dumps(plan,ensure_ascii=False,sort_keys=True,separators=(',',':')))
        assert plan['complete'] and not plan['omitted'] and not plan['gaps'] and not plan['undelivered'] and not plan['unresolved_ids']
        assert plan['stage']==t and plan['since']==t-1
        seal=load(d/'seal.json'); assert seal['stage']==t and seal['version']=='G5.5'
        if t>1:
            a=load(d/'action/input.json')['packet']
            assert plan['packets']==[a] and a['task']==task
            assert {v['path']:v['text'] for v in a['evidence'].values() if v['kind']=='current'}==docs
            old=history[-1].splitlines(True)
            covered=set()
            for item in a['items']:
                m=plan['index'][item['id']]
                assert m['head']==digest(history[-1]) and m['constraint'] in (None,'allow')
                assert ''.join(old[m['first']-1:m['last']])==item['text']
                covered.update(range(m['first'],m['last']+1))
            assert covered==set(range(1,len(old)+1))
            def answers(role):
                raw=(d/role/'answer.tsv').read_text().strip().splitlines()
                data=[list(map(str.strip,row.split('|'))) for row in raw if row.strip()]
                assert len(set(z[0] for z in data))==len(data)
                return {z[0]:z[1:] for z in data}
            act=answers('action')
            remain=[x for x in a['items'] if act.get(x['id'],[''])[0] in ('keep','replace')]
            if remain:
                assert load(d/'basis/input.json')['packet']==dict(a,items=remain)
                b=answers('basis')
            else:
                assert not (d/'basis').exists()
                b={}
            advice=load(d/'advice.json')
            assert advice['ticket']==pin and advice['requests']==1+bool(remain) and not advice['authorizations']
            assert set(advice['items'])==set(plan['index'])
            expected=[]
            for key,v in advice['items'].items():
                expected.append('前稿第%s-%s行 %s / %s %s %s %s'%(v['first'],v['last'],v['status'],v['basis']['mode'],v['reason'],v['basis'].get('reason',''),','.join(r['path'] for r in v['evidence'])))
            assert sorted(w['notes'])==sorted(expected)
            result['review']=dict(items=len(plan['index']),actions=len(act),basis_required=len(remain),basis_received=len(b),
                statuses=dict(Counter(v['status'] for v in advice['items'].values())),modes=dict(Counter(v['basis']['mode'] for v in advice['items'].values())),
                changes_on_ingest={i:[act.get(i,['missing'])[0],v['status'],v['reason']] for i,v in advice['items'].items() if act.get(i,['missing'])[0]!=v['status']})
    result['files']={str(f.relative_to(base)):h(f) for f in sorted(d.rglob('*')) if f.is_file()}
    return result
if __name__=='__main__':
    assert load(sup/'02_checks.json')['lock']==h(base/'task/lock.json')
    for p,v in load(base/'task/lock.json').items():assert h(base/p)==v
    first,last=map(int,sys.argv[1:3])
    result=[check(t,j) for t in range(first,last+1) for j in ['R','G']]
    print(json.dumps(result,ensure_ascii=False,indent=1))
