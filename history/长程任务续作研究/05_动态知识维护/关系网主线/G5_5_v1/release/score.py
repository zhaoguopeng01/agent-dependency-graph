"""Check fixed independent opinions after committing recommendations. No labels in graph calls."""
import sys,json,re,hashlib
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from packets import previous_packet,ROOT,SRC,require,graph,dataset,wire,mark,PROMPT
from control import plain
AUDIT=ROOT/'audit'
def parse(path,packets,partial=False):
    keys={'c':'change','r':'replace','u':'uncertain','k':'keep'}
    out={}
    for row in path.read_text().splitlines():
        if not row.strip():continue
        name,*items=row.strip().split('|');name=name.strip()
        require(name in packets and name not in out,(name,'bad name'))
        p=packets[name]
        require(len(items)==len(p['items']),(name,len(items)))
        answers=[]
        for item,decision in zip(p['items'],items):
            hit=re.fullmatch(r'([cruk])\s*(\d+(?:,\d+)*)\s+(.+)',decision.strip())
            require(hit is not None,(name,decision))
            action,refs,note=hit.groups()
            ids=['e'+x for x in refs.split(',')]
            require(all(k in p['evidence'] for k in ids),(name,decision,'no source'))
            answers.append(dict(id=item['id'],status=keys[action],cite=ids,reason=note))
        out[name]=answers
    require(partial or set(out)==set(packets),'incomplete opinions')
    return out
def labels():
    from checks.frozen_cases import P,rubric
    out={}
    for prefix,sub in [('A','independent'),('B','independent_b'),('C','independent_c')]:
        for k,row in json.loads((SRC/sub/'gold.json').read_bytes()).items():out[prefix+k[-2:]]=row
    for k,row in rubric().items():
        out['D'+k]={'need':[P[i] for i in row[2]],'safe':[p for i,p in enumerate(P) if i not in row[2]],
                    'uncertain':[],'edit':[P[i] for i in row[3]]}
    return out
def grade(opinions,packets):
    truth=labels(); buckets={}; errors=[]
    for name,answers in opinions.items():
        gold=truth[name];target={p:k for k in ('need','uncertain','safe') for p in gold[k]}
        c=buckets.setdefault(name[0],Counter())
        require(len(target)==len(answers),name)
        for item,a in zip(packets[name]['items'],answers,strict=True):
            q=item['path']; k=target[q]; v=a['status']
            c[k]+=1;c[k+'_'+v]+=1
            wanted={'need':{'change','replace'},'safe':{'keep'},'uncertain':{'uncertain'}}[k]
            if name[0]=='D' and k=='need':
                wanted={'change'} if q in gold['edit'] else {'replace'}
            if v not in wanted:errors.append([name,item['id'],k,v,a['reason']])
    return dict(groups=buckets,differences=errors)
def conduct(opinions,packets):
    checked={};scores={};issues=[];details={}
    for row in dataset():
        tag=row[0]
        with graph(row) as g:
            start=g.review()
            plan=g.prepare_review('working',since=1)
            require(len(plan['packets'])==1 and plan['complete'] and previous_packet(plan['packets'][0])==packets[tag],tag)
            def reviewer(prompt,provided):
                require(previous_packet(provided)==packets[tag],'blind replay drift')
                return opinions[tag]
            result=g.record_review(plan,{'b1':reviewer(PROMPT,plan['packets'][0])})
            require(start==g.review() and result['authorizations']==0 and
                   all(g.read(p)==s for p,s in row[4].items()),'unauthorized edit')
            active=[]
            for a in opinions[tag]:
                got=result['items'][a['id']]
                if got['status']!=a['status']:issues.append([tag,a['id'],got['reason']])
                active.append(got)
            checked[tag]=active
            details[tag]={'stats':plan['stats'],'raw':start['union'],'ticket':plan['ticket'],'suggestions':result}
            c=scores.setdefault(tag[0],Counter())
            c.update(plan['stats'])
            c['output_bytes']+=result['reply_bytes']
            c['log_bytes']+=len(wire(result))
            seal=g.end_stage()
            require(seal['version']=='G5.5','bad version')
    return checked,scores,issues,details
def main():
    pkg=json.loads((AUDIT/'inputs.json').read_bytes())
    raw=plain()
    require(raw==json.loads((AUDIT/'plain.json').read_bytes()),'control drift')
    require(raw['prompt']==pkg['prompt']==PROMPT,'review instructions')
    p=pkg['cases'];q=raw['cases']
    opt='--preview' in sys.argv
    out={}
    for stem,source in [('g',p),('plain',q)]:
        if opt and not (AUDIT/(stem+'.tsv')).exists():continue
        answers=parse(AUDIT/(stem+'.tsv'),source,opt)
        if opt:
            print(stem,len(answers),grade(answers,source)['differences']);continue
        if stem=='g':
            accepted,stats,issues,details=conduct(answers,p)
            out.update(recorded=grade(accepted,p),costs=stats,protocol_issues=issues,
                       advice=details)
        out[stem]=grade(answers,source)
        out[stem]['packet_bytes']=sum(len(wire(v)) for v in source.values())
        out[stem]['response_bytes']=sum(len(wire({'b1':a})) for a in answers.values())
        out[stem]['reviewer_record']=mark(answers)
    if not opt:
        print(json.dumps(out,ensure_ascii=False,sort_keys=True,indent=1))
if __name__=='__main__':main()
