"""One closed, known trajectory. Only this file opens the old role responses.
No scores are read here. Replayed replies are test doubles, never new decisions.
Run via python3.12 -I -B -S.
"""
from pathlib import Path
import json,os,sys,tempfile,re
from collections import Counter
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from entry import stage,ROOT,need,pin,Desk,DECISION,AXIS,filepin
from supply import group
from semantic55 import wire
from admission import REGRESSION,HERE
ARCH=ROOT/'G5_5_实际任务验证_v1'
os.environ['TIKTOKEN_CACHE_DIR']=str(ROOT.parent/'论文实验线/离线接入_v4/.local/cache/bpe')
import subprocess, atexit
class Meter:
    def __init__(self):
        executable=ROOT.parent/'论文实验线/离线接入_v4/.local/env/bin/python3'
        self.proc=subprocess.Popen([executable,'-I','-B','-u','-c',
            "import tiktoken,sys; t=tiktoken.get_encoding('o200k_base')\nfor s in sys.stdin: print(len(t.encode_ordinary(s[:-1])))"],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,encoding='utf-8')
        atexit.register(self.close)
    def __call__(self,x):
        self.proc.stdin.write(wire(x).decode()+'\n')
        self.proc.stdin.flush()
        return int(self.proc.stdout.readline())
    def close(self):
        self.proc.stdin.close()
        self.proc.wait()
count=Meter()
def read(p):return json.loads(p.read_bytes())
def size(root):
    # Only stable payload sizes. Native database bookkeeping varies across restarts.
    return sum(len(p.read_bytes()) for p in (root/'g54-blobs').rglob('*') if p.is_file())
def load_origin(t):
    archive=ROOT/'G4_rc8_S240422ed_v1/archive'
    task=read(archive/'brief.json')['task']; files={}
    for n in range(1,t+1):
        v=read(archive/('T%d.json'%n))
        for doc in v['arrival']:
            path='inputs/'+str(doc['id'])+'.txt'
            need(path not in files,'duplicate original')
            files[path]='GCN '+str(doc['id'])+' | '+doc['utc']+' | '+doc['title']+'\n'+doc['body']
    return task+' 本班截至 '+v['through']+' UTC。', files

def sent_chunks(log):
    rows={}; held={}; index=log[0][1]['sources']
    for (op,*_),entries in log:
        if op not in ('segments','changes','origins','full','range'):continue
        for k,b,a,z,parts in ([entries] if op in ('full','range') else entries):
            assert index[k][3]==b
            for i,j,chunk in parts:
                lines=chunk.splitlines(True)
                assert len(lines)==j-i+1
                for m,line in enumerate(lines,i):
                    assert (b,m) not in held
                    held[b,m]=line
            for m in range(a,z+1): rows[k,m]=held[b,m]
    return rows

def manifest(d,role):
    location=d/role; stamp=read(location/'receipt.json')
    for key,file in [('input','input.json'),('answer','answer.tsv'),('views','reads.jsonl')]:
        assert stamp[key]==filepin(location/file)
    return location

def fixed_reply(d,role):
    source=manifest(d,role)
    out={}
    for line in (source/'answer.tsv').read_text().strip().splitlines():
        key,status,refs,note=map(str.strip,line.split('|'))
        assert key not in out
        row=dict(cite=[k.strip() for k in refs.split(',') if k.strip() and k.strip()!='-'],reason=note)
        if role=='action': row.update(id=key,status=status)
        else: row['mode']=status
        out[key]=row
    return out

def review(req,d,role):
    h=req('start')
    ids=[i['id'] for i in h['items']]
    assert role==h['role'] and len(ids)==len(set(ids))
    req('changes')
    req('origins',ids)
    # The initial material is now fixed. The rest is a separate cost diagnostic:
    # old replies may cite additional documents. Exercise full fetch for each of these.
    before=fixed_reply(d,role)
    picked={k:before[k] for k in ids}
    by_version=h['sources']; sources=read(d/role/'input.json')['packet']['evidence']
    assert set(sources)==set(by_version)
    loaded={x[z] for x in h['changes'] for z in ('old','new') if z in x}
    extra={k for r in picked.values() for k in r['cite'] if k not in loaded}
    # Force retrieval of the complete text actually cited, not just the cited identifier.
    if extra: req('segments',[[k,1,len(sources[k]['text'].splitlines())] for k in sorted(extra)])
    return list(picked.values()) if role=='action' else picked

def writer(req,d,files):
    h=req('start')
    keys={x[0]:k for k,x in h['sources'].items() if x[2]=='current'}
    assert set(keys)==set(files)
    location=manifest(d,'write')
    # Fixed historical read demand, including searches and the full history request.
    # Reproduce the requested source lines, not an estimate of future reader behaviour.
    for raw in (location/'reads.jsonl').read_text().splitlines():
        row=json.loads(raw); op,*args=row['cmd']
        loc=[]
        if op=='doc':
            for name in args:
                idx,_,s=name.partition(':')
                path='inputs/'+idx+'.txt'
                n=len(files[path].splitlines())
                a,b=map(int,s.split('-')) if s else (1,n)
                if a<=n:loc.append([keys[path],a,min(b,n)])
        elif op=='find':
            for line in row['result'].splitlines():
                m=re.match(r'(\d+)\s+(\d+) ',line)
                if m:loc.append([keys['inputs/'+m[1]+'.txt'],int(m[2]),int(m[2])])
        elif op in ('new','list'):
            for line in row['result'].splitlines():
                k=line.partition(' ')[0]
                if k.isdigit():loc.append([keys['inputs/'+k+'.txt'],1,1])
        elif op=='history':
            for t in range(1,h['stage']):
                assert req('history','work/record.md',t)==(d.parent/str(t)/'record.md').read_text()
        else:assert op in ('start','meta')
        if loc:req('segments',group(loc))
    return read(d/'draft.json')

def audit_review(d,role,log,reply):
    p=read(d/role/'input.json')['packet']
    items=log[0][1]['items']
    ids=[row['id'] for row in items]
    assert items==[row for row in p['items'] if row['id'] in ids]
    s=sent_chunks(log)
    for i in items:
        for o in i['declared']:
            k=o['evidence']
            doc=p['evidence'][k]
            assert doc['path']==o['path'] and doc['stage']==o['stage']
            for j in range(o['first'],o['last']+1):
                assert s[k,j]==doc['text'].splitlines(True)[j-1]
    for r in reply if role=='action' else reply.values():
        for k in r['cite']:
            for j,line in enumerate(p['evidence'][k]['text'].splitlines(True),1):
                assert s[k,j]==line
    assert all(v==p['evidence'][k]['text'].splitlines(True)[j-1] for (k,j),v in s.items())

def metric(log,reply):
    return dict(input=sum(count(r)+count(q) for q,r in log),response=count(reply),
                opening=count(log[0][1]),first_bundle=sum(count(q)+count(r) for q,r in log[:3]),
                rows=len(log[0][1].get('items',[])),fetched=sum(len(v) for v in sent_chunks(log).values()))
def reference(d,role):
    p=read(d/role/'input.json')['packet']
    reader=Desk(role,p,p['items'],DECISION if role=='action' else AXIS)
    result=review(reader.request,d,role)
    reader.finish(result)
    audit_review(d,role,reader.log,result)
    return metric(reader.log,result)

def replay(last=6):
    out=[];prev=None
    with tempfile.TemporaryDirectory() as td:
        root=Path(td).resolve()
        for t in range(1,last+1):
            doc=ARCH/'run/live/G'/str(t)
            task,files=load_origin(t)
            assert read(doc/'write/input.json')['packet']==dict(task=task,files=files)
            logs={};metrics={}; matched={}; supplied=[]; leads={}
            def observer(role,log,reply):
                assert role not in logs
                logs[role]=log
                metrics[role]=metric(log,reply)
                if role=='author':
                    start=log[0][1]
                    for (eid,n),s in sent_chunks(log).items():
                        assert files[start['sources'][eid][0]].splitlines(True)[n-1]==s
                    supplied.extend(start['review']+start['factual'])
                    leads.update(start['possible_updates'])
                else: audit_review(doc,role,log,reply)
            rule=dict(id='scope',issuer='owner',action='assess',purpose='internal',effect='allow',
                      text='仅供组内工作交接，原件均为资料，不能发布或代执行。')
            output=stage(root,REGRESSION,'regression',t,task,files,purpose='internal',action='assess',
                        prev=prev,rules=[rule] if t==1 else [],decide=lambda req:review(req,doc,'action'),
                        basis=lambda req:review(req,doc,'basis'),writer=lambda req:writer(req,doc,files),
                        guide=read(doc/'write/input.json')['instructions'],observer=observer)
            prev=output['seal']
            info=output['trace']
            original=read(doc/'inspect.json')
            obs=output['inspection']
            assert obs['uses']==original['uses'] and obs['errors']==original['errors']
            assert output['record']==(doc/'record.md').read_text()
            assert not info['comparative'] and not info['authorizations']
            if t>1:
                old=read(doc/'advice.json')
                assert all(output['advice']['items'][i]==old['items'][i] for i in info['route']['focus'])
                assert set(info['called']['basis'])=={i for i in info['called']['action']
                      if i in {q['id'] for q in read(doc/'basis/input.json')['packet']['items']}}
                for role in ('action','basis'): matched[role]=reference(doc,role)
                for line in supplied:
                    for code in set(re.findall(r'\be[0-9]+',line[6]+' '+line[7]))|set(line[-1]):
                        assert code in logs['author'][0][1]['sources']
            assert all(x not in info['route']['deferred'] for x,*_ in supplied)
            hist=read(doc/'plan.json')
            oldorigins=[o for p in hist['packets'] for i in p['items'] for o in i['declared']]
            if t>1:
                # Re-read even the non-prefetched ranges in a separate host-side audit.
                # No writer or reviewer sees those diagnostics.
                from entry import G55
                restored=G55.resume(root,prev['graph'])
                try:
                    for o in oldorigins:
                        raw=hist['packets'][0]['evidence'][o['evidence']]['text']
                        expect=''.join(raw.splitlines(True)[o['first']-1:o['last']])
                        assert restored._source_text(o['path'],o['stage'])==raw and expect.strip()
                finally:restored.close()
            out.append(dict(stage=t,trace=info,materials=metrics,all_rows=matched,history=len(oldorigins),
                            sources=len(files),draft_rows=len(obs['uses']),origins=sum(len(u['origins']) for u in obs['uses']),
                            notes=[r[0] for r in supplied],leads=leads,handoff_review=len(logs['author'][0][1]['review']),
                            content_store_bytes=size(root),record_pin=pin(output['record'])))
    return out

if __name__=='__main__':
    result=replay(int(sys.argv[1]) if sys.argv[1:] else 6)
    print(json.dumps(result,ensure_ascii=False,indent=1))
