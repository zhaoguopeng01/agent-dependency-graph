"""End-to-end deterministic replay of two independent semantic audiences per arm.
Use scope-specific advice only. Gold files are not opened until both graphs and scoring
controls finish. Score the original attempts and corrected explicit zero-delta notice."""
from pathlib import Path
import sys,json
from copy import deepcopy
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from score import AUDIT,parse
from final_score import score
from packets import dataset,graph,previous_packet,mark,wire,require
from semantic55 import AXIS,PROMPT
def get_axis(filename,packets,subset=False):
    results={}
    for line in (AUDIT/filename).read_text().splitlines():
        if not line.strip():continue
        k,i,mode,*rest=[s.strip() for s in line.split('|')]
        p=packets[k];row=dict(mode=mode)
        require(i in {it['id'] for it in p['items']} and i not in results.setdefault(k,{}),filename)
        if mode!='stable':
            refs,note=rest
            row.update(cite=['e'+x for x in refs.split(',')],reason=note)
            require(note and set(row['cite'])<=p['evidence'].keys(),'unresolved source')
        results[k][i]=row
    if not subset:
        require(set(results)==set(packets) and all(set(results[k])=={q['id'] for q in p['items']}
                for k,p in packets.items()),'missing opinion')
    return results
def run(stem):
    raw=json.loads((AUDIT/('inputs.json' if stem=='g' else 'plain.json')).read_bytes())
    axis=json.loads((AUDIT/(stem+'_axis.json')).read_bytes())
    require(axis['prompt']==AXIS and raw['prompt']==PROMPT,stem)
    p=raw['cases']; q=axis['cases']; first=parse(AUDIT/(stem+'.tsv'),p)
    second=get_axis('axis_'+stem+'.tsv',q)
    extras=get_axis('axis_g_unchanged.tsv',q,True) if stem=='g' else {}
    committed={};initial={};log={};cost=Counter();old={}; detail={}
    for record in dataset():
        tag,oldfiles,newfiles=record[:3]
        unmodified=oldfiles==newfiles
        first_axis=deepcopy(second[tag])
        if tag in extras:
            require(unmodified and all(first_axis[i]['mode']=='uncertain' for i in extras[tag]),'undocumented correction')
            second[tag].update(extras[tag])
        approved=[]
        def reader(instruction,packet):
            primary=(instruction==PROMPT)
            require(primary or instruction==AXIS,'prompt')
            old_p=(p if primary else q)[tag]
            require(previous_packet(packet)==old_p,'unexpected evidence drift '+tag)
            if tag in extras:require('coverage' in packet,'missing negative confirmation')
            payload=(first if primary else second)[tag]
            cost['packet']+=len(wire(packet));cost['prompt']+=len(instruction.encode())
            cost['reply']+=len(wire(payload))
            cost['first_review' if primary else 'basis_review']+=len(packet['items'])
            cost['logical_batches']+=1
            cost['separate_packets']+=sum(len(wire({**packet,'items':[i]})) for i in packet['items'])
            return deepcopy(payload)
        initial[tag]={}
        for a,item in zip(first[tag],p[tag]['items'],strict=True):
            initial[tag][item['path']]=dict(a,basis=first_axis.get(a['id'],{}))
        if stem=='plain':
            a=reader(PROMPT,p[tag]); b=reader(AXIS,q[tag])
            committed[tag]={v['path']:dict(s,basis=b.get(s['id'],{})) for s,v in zip(a,p[tag]['items'],strict=True)}
        else:
            with graph(record) as g:
                before=g.review()
                res=g.assess('working',reader,since=1)
                require(g.current_advice('working',since=1)==res and res['requests']==len(res['steps'])==2 and
                        not res['authorizations'] and g.review()==before,'review changed state')
                require(all(g.read(path)==value for path,value in record[4].items()),'unexpected revision')
                old[tag]=before['union']
                committed[tag]={v['path']:v for v in res['items'].values()}
                log[tag]=res
                cost['stored']+=len(wire(res))
                g.end_stage()
    if log:
        require(sum(x['input_bytes'] for x in log.values())==cost['packet']+cost['prompt'] and
                sum(x['reply_bytes'] for x in log.values())==cost['reply'],'cost reconciliation')
    return (initial,committed),dict(cost=cost,decisions=log,prior=old)
if __name__=='__main__':
    reports={}; base={}
    for k in ('g','plain'):base[k],reports[k]=run(k)
    from score import labels
    gold=labels()
    for k in ('g','plain'):
        reports[k].update(first_axis=score(base[k][0]),accepted=score(base[k][1]))
    old=reports['g']['prior']
    shift={}
    for k,l in gold.items():
        urgent={p for p,v in base['g'][1][k].items() if v['status'] in ('change','replace') or v['basis']['mode']=='rule'}
        shift[k]=dict(recovered=sorted(set(l['need'])-set(old[k])),raw_extra=len(set(l['safe'])&set(old[k])),
            final_extra=len(set(l['safe'])&urgent),family=k[0],unrecovered=sorted(set(l['need'])-urgent))
    reports['changes']=shift
    print(json.dumps(reports,indent=1,ensure_ascii=False,sort_keys=True))
