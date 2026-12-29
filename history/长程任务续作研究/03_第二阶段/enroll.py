"""Freeze all stimuli, prompts, interface and rules before the first prediction."""
from prepare import *
import random
from workspace import Office
from grade import ARMS
def enroll():
 assert not (D/'tc.lock.json').exists() and not (D/'out').exists()
 tasks=read(D/'meta/tasks.json');gold=read(D/'judge/tc.json');cat=read(D/'meta/catalog.json')
 assert len(tasks)==24
 audit=[]
 for i,t in tasks.items():
    for n,g in enumerate(gold[i]):
        src=D/'sources'/cat[g['doc']]['path']
        lines=src.read_text().splitlines()
        assert src.parent.name==g['month'] and lines[g['opening']-1].startswith('## ')
        assert g['opening']<g['anchor']<=g['closing']
        assert lines[g['anchor']-1].strip()
        if g['outcome']!='H':assert re.search(r'(?i)stage\s*'+re.escape(g['outcome'].rstrip('?'))+r'(?![\d.]\d)',lines[g['anchor']-1])
        assert g['doc'] in Office(t,n,'full',[]).files
    test=gold[i][-1];f=cat[test['doc']];body=(D/'sources'/f['path']).read_text().splitlines()
    included=[test['opening']]+list(range(max(test['opening']+1,test['anchor']-3),min(test['closing'],test['anchor']+3)+1))
    extra='\n随交接转来的原档摘录（可复核其他原件）：\n'+'\n'.join(f"{test['doc']}:{j} {body[j-1]}" for j in included if body[j-1].strip())+'\n'
    hint=D/'supplement'/f'{i}.txt';hint.parent.mkdir(parents=True,exist_ok=True);hint.write_text(extra)
    full=Office(t,2,'full',[]);small=Office(t,2,'short',[])
    assert set(small.files)<set(full.files)
    assert {x['doc'] for x in gold[i]}<=set(small.files)
    assert all(d in small.files for d,m in full.files.items() if m['month']>=t['checkpoints'][0])
    audit.append(dict(id=i,full=full.info(),short=small.info(),excerpt_lines=included,excerpt_chars=len(extra)))
 write(D/'meta/integrity.json',audit)
 stream=random.Random(17122026);units=list(tasks);stream.shuffle(units)
 batches=[units[n:n+2] for n in range(0,len(units),2)]
 order={k:stream.sample(ARMS[2:],4) for k in units}
 fixed=[D/n for n in ('sources.json','tc39_files.json','tracks.tsv','map_topics.py','prepare.py','workspace.py','agent.py','grade.py','enroll.py','protocol.md','judge/tc.json')]
 fixed+=sorted((D/'meta').glob('*.json'))+sorted((D/'supplement').glob('*.txt'))
 fixed += [D/'sources'/v['path'] for v in cat.values()]
 fixed += [D.parent/'02_模型接口'/k for k in ['gpt_api.py','isolated_client.py','transport_audit.py','.audit/transport.json','.audit/runtime.json']]
 import os
 write(D/'tc.lock.json',dict(utc=now(),batches=batches,order=order,files={os.path.relpath(f,D):sha(f) for f in fixed}))
 print(sha(D/'tc.lock.json'),batches)
if __name__=='__main__':enroll()
