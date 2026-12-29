"""Advisory coverage, changed warrant, action and abstention are scored separately."""
from pathlib import Path
import sys,json,re
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from packets import dataset,graph,require,wire,ROOT
from score import labels,AUDIT
from semantic55 import JOINT
from compact55 import expand,compact_reviewer
def parse(name,data,partial=False):
    answers={}
    for line in (AUDIT/(name+'.tsv')).read_text().splitlines():
        if not line.strip():continue
        case,*fields=line.strip().split('|')
        case=case.strip()
        require(case not in answers and case in data,case)
        p=expand(data[case])
        require(len(fields)==len(p['items']),(case,'count',len(fields)))
        rows=[]
        for field,item in zip(fields,p['items'],strict=True):
            match=re.fullmatch(r'([crukft])\s*(\d+(?:,\d+)*)\s+(.+)',field.strip())
            require(match,(case,field))
            c,refs,reason=match.groups()
            keys=['e'+x for x in refs.split(',')]
            require(all(k in p['evidence'] for k in keys),(name,case,field,'unknown reference'))
            action={'c':'change','r':'replace','u':'uncertain'}.get(c,'keep')
            opinion=dict(id=item['id'],status=action,cite=keys,reason=reason)
            if c in 'rkft':
                mode=dict(r='replace',k='stable',f='refreshed',t='rule')[c]
                opinion['basis']=dict(mode=mode,cite=keys,reason=reason)
            rows.append(opinion)
        answers[case]=rows
    require(partial or answers.keys()==data.keys(),'missing cases')
    return answers
def score(items):
    key=labels();diff=[];stats=Counter();groups={};cases=0
    for tag,assessment in items.items():
        row=key[tag]
        old_errors=len(diff)
        g=groups.setdefault(tag[0],Counter())
        for path,a in assessment.items():
            truth=next(kind for kind in ('need','safe','uncertain') if path in row[kind])
            status=a['status'];basis=a.get('basis',{}).get('mode')
            group='uncertain' if status=='uncertain' or basis in ('uncertain','unexamined') else (
                'need' if status in ('change','replace') or basis=='rule' else 'safe')
            for table in (stats,g):
                table[truth]+=1;table[truth+'_'+group]+=1;table['total']+=1
                table[status]+=1 if status!='uncertain' else 0
                if basis:table['basis_'+basis]+=1
            if group!=truth or ('edit' in row and ((path in row['edit'])!=(status=='change'))):
                diff.append((tag,path,truth,group,status,basis,a['reason']))
        require(set(assessment)==set().union(*(row[k] for k in ('need','safe','uncertain'))),tag)
        cases+=int(old_errors==len(diff))
    return dict(groups=groups,overall=stats,correct_sets=cases,differences=diff)
def analyze(name,partial=False):
    doc=json.loads((AUDIT/(name+'.json')).read_bytes())
    require(doc['prompt']==JOINT,'instruction drift')
    pkts=doc['cases']
    replies=parse(name,pkts,partial)
    initial={tag:{q['path']:a for a,q in zip(answers,pkts[tag]['items'],strict=True)}
             for tag,answers in replies.items()}
    if partial:return score(initial)['differences']
    stats=Counter();accepted={};precedent={};receipts={}
    for tag,p in pkts.items():
        stats['packet']+=len(wire(p));stats['response']+=len(wire({'b1':replies[tag]}))
        stats['instructions']+=len(JOINT.encode())
        stats['single_packets']+=sum(len(wire({**p,'items':[r]})) for r in p['items'])
    summary=dict(raw=score(initial),bytes=stats,count=len(pkts))
    if name=='final_plain':return summary
    if name=='expanded':
        from expanded import batches
        series=batches()
    else:series=dataset()
    for row in series:
        tag=row[0]
        with graph(row) as g:
            before=g.review()
            def model(prompt,p):
                require(prompt==JOINT and p==pkts[tag],tag+' input drift')
                return replies[tag]
            result=g.review_with('working',compact_reviewer(model) if name=='expanded' else model,since=1)
            require(g.current_advice('working',since=1)==result and g.review()==before and not result['authorizations'],'gate')
            require(all(g.read(k)==v for k,v in row[4].items()),'draft edited')
            accepted[tag]={v['path']:v for v in result['items'].values()}
            receipts[tag]=result
            precedent[tag]=dict(raw=before['union'],outside=sorted(set(accepted[tag])-set(before['union'])))
            stats['advice_stored']+=len(wire(result))
            seal=g.end_stage()
            require(seal['version']=='G5.5','wrong entry')
    truth=labels()
    summary.update(accepted=score(accepted),details=receipts,old=precedent)
    summary['missed_before']={tag:sorted(set(truth[tag]['need'])-set(x['raw'])) for tag,x in precedent.items()
                              if set(truth[tag]['need'])-set(x['raw'])}
    summary['old_extra']=sum(len(set(truth[tag]['safe'])&set(x['raw'])) for tag,x in precedent.items())
    return summary

if __name__=='__main__':
    if '--preview' in sys.argv:
        for name in ['final_g','final_plain','expanded']:
            if (AUDIT/(name+'.tsv')).exists():print(name,analyze(name,True))
    else:
        print(json.dumps({n:analyze(n) for n in sys.argv[1:]},sort_keys=True,indent=1,ensure_ascii=False))
