"""Post-run scoring. None of this module is imported by the subject."""
import sys,json,re
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from admission import ROOT,HERE,pin
from supply import Desk
BASE=ROOT/'G5_5_实际任务验证_v1'
def load(p): return json.loads(p.read_bytes())

def score(seq):
    assert len(seq)==6
    original=load(HERE/'first/six.json')
    by_stage=[]
    total=Counter()
    for z,x in enumerate(seq,1):
        assert x['stage']==z
        trace=x['trace'];d=BASE/'run/live/G'/str(z)
        assert trace['mode']=='regression' and not trace['authorizations'] and not trace['comparative']
        assert x['record_pin']==pin((d/'record.md').read_text())
        assert trace['route']==original[z-1]['trace']['route']
        assert trace['called']==original[z-1]['trace']['called']
        assert trace['status']==original[z-1]['trace']['status']
        total.update(origins=x['origins'],historical=x['history'],draft_rows=x['draft_rows'],
                     writer_inputs=x['materials']['author']['input'],writer_replies=x['materials']['author']['response'])
        if z==1:continue
        independent=load(BASE/f'logs/labels{z}.json')['main']
        goal={f'd{j}':item for j,item in enumerate(independent,1)}
        plan=load(d/'plan.json');packet=plan['packets'][0]
        old=load(d/'advice.json')
        entries=packet['items']
        # v30 saves sorted JSON keys. Restore the order of the actual reviewer replies
        # and the G55 second pass appending unresolved rows after validated replies.
        seq_ids=[ln.partition('|')[0].strip() for ln in (d/'action/answer.tsv').read_text().splitlines()]
        old['items']={i:old['items'][i] for i in sorted(seq_ids,key=lambda k:not old['items'][k]['cite'])}
        assert all(i['id']=='d'+str(j) and i['lines']==[j,j] for j,i in enumerate(entries,1))
        assert set(goal)==set(plan['index'])==set(old['items'])
        route=trace['route']
        focus=set(route['focus']); deferred=set(route['deferred'])
        assert focus==set(trace['called']['action']) and focus|deferred==set(goal) and not focus&deferred
        assert all(goal[k]=='S' for k in deferred)
        assert all(k in x['notes'] and trace['status'][k][0]=='change' for k,y in goal.items() if y=='C')
        assert all(k in focus for k,y in goal.items() if y!='S')
        assert all(k in trace['called']['basis'] for k,y in goal.items() if y=='R')
        assert set(route['incoming'])=={item['new'] for item in packet['changes']}
        # Keep a separate accounting of the post-hoc locator checks. No answers
        # from this observer flow back to the runtime or into the measured inputs.
        docs=packet['evidence']
        tester=Desk('author',packet,entries,'audit',advice=old,route=route,
                    paths=['work/record.md'],history=lambda name,stage:(d.parent/str(z-1)/'record.md').read_text())
        view=tester.request('start')
        assert view['possible_updates']==x['leads']
        assert [row[0] for row in view['review']+view['factual']]==x['notes']
        assert set(view['unreviewed'])==deferred
        assert len(view['sources'])==trace['receipts'][0]['versions']
        truth=(BASE/f'logs/truth{z}.md').read_text().splitlines()
        missed={}
        for key,y in goal.items():
            if y=='S' or key in x['notes']:continue
            lines=[ln for ln in truth if re.match(r'^\|?'+key+r'[| ]',ln)]
            assert len(lines)==1
            target=set(re.findall(r'e[0-9]+',lines[0])) & set(route['incoming'])
            upfront=[k for k,ids in x['leads'].items() if key in ids]
            available=tester.request('related',key)['matched']
            hit=sorted(target & set(available))
            assert hit,(z,key,target)
            for k in hit:
                assert tester.request('full',k)[-1][0][-1]==docs[k]['text']
            missed[key]=dict(label=y,independent_new=sorted(target),initial_pointers=upfront,
                             matching_initial=sorted(set(upfront)&target),matching_on_request=hit)
        counts=dict(rows=len(goal),action=len(focus),basis=len(trace['called']['basis']),
              additions=len(route['incoming']),unlinked=len(route['orphans']),deferred=len(deferred),
              urgent=x['handoff_review'],notes=len(x['notes']),leads=len({k for ids in x['leads'].values() for k in ids}),
              pending=sum(v[0]=='uncertain' for v in trace['status'].values()),
              versions=len(view['sources']),bodies=len(tester.body),fallback_checks=len(missed),
              matching_initial=sum(bool(v['matching_initial']) for v in missed.values()),
              labels_changed=sum(goal[i]=='C' for i in focus),labels_rule=sum(goal[i]=='R' for i in focus),
              labels_refresh=sum(goal[i]=='F' for i in focus),
              stable_in_review=sum(goal[i]=='S' for i in focus))
        for tag in ('all_rows','materials'):
            for role in ('action','basis'):
                for k in ('first_bundle','opening','input','response','rows'):
                    total[tag+'_'+k]+=x[tag][role][k]
        total.update(counts)
        if z==6:
            # Directly exercise one correction, three retained older and four new points.
            oldkey=next(k for k,o in docs.items() if o['path']=='inputs/36328.txt' and o['kind']=='current')
            newkey=next(k for k,o in docs.items() if o['path']=='inputs/36402.txt' and o['kind']=='current')
            check=next(r for r in view['review'] if r[0]=='d16')
            assert check[4]=='change' and set([oldkey,newkey])<=set(check[-1])
            fix=tester.request('full',newkey,10,10)[-1][0][2]
            assert all(v in fix for v in ('artifact','2460426.590','not detected','36328'))
            keep=[]
            for k,numbers in [(oldkey,[13,15,16]),(newkey,[14,15,16,17])]:
                for j in numbers:
                    line=tester.request('full',k,j,j)[-1][0][2]
                    obj,jd,band,value=(s.strip() for s in line.strip().strip('|').split('|'))
                    assert jd!='2460426.590' and '+/-' in value and band in {'r','g','i'}
                    assert jd in (d/'record.md').read_text() and value.replace(' +/- ','±') in (d/'record.md').read_text()
                    keep.append([docs[k]['path'],j,obj,jd,band,value])
            assert len(set(r[3] for r in keep))==7
            assert '撤回' in (d/'record.md').read_text()
        tester.finish({})
        by_stage.append(dict(stage=z,counts=counts,reviewed_without_detailed_note=missed))
    assert (total['draft_rows'],total['origins'],total['historical'])==(360,1062,741)
    assert (total['labels_changed'],total['labels_rule'],total['labels_refresh'])==(17,1,50)
    assert total['all_rows_rows']==475 and total['materials_rows']==total['action']+total['basis']
    assert total['materials_input']<total['all_rows_input']
    return dict(total=dict(total),by_stage=by_stage,retained_measurements=keep)
if __name__=='__main__':
    print(json.dumps(score(load(HERE/'results/six.json')),ensure_ascii=False,indent=1))
