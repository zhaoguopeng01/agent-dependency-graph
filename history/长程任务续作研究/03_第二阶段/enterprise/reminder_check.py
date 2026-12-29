"""Check the reminder arm directly against raw data after sealing, without subject/assessor code."""
from independent import D,h,get,read,save,f
import collections
B=D/'reminder'
def check():
    assert __debug__
    assert h(B/'lock.json')=='756c5acb0c02c172704bb5819e5203bc906c3c3f499e60e465a815d0c144796a'
    lk=read(B/'lock.json')
    for p,d in lk['hashes'].items():assert h(p)==d
    for src in ['predictions','ratings']:
        for p,d in read(B/(src+'.json')).items():assert h(B/p)==d
    ref=read('assessment/key.json')
    original=read('experiment.lock.json')
    groups=['update','process']
    grade={};cost=collections.Counter()
    for i,(k,j) in enumerate(lk['review']):
        p=B/'reviews'/f'item-{i:03d}'
        a,prompt,u=get(p)
        idx=original['judging'].index([k,'full',j])
        main=read('ratings/item-%04d/request.json'%idx)
        assert prompt.split('<submission>\n')[0]==main['messages'][0]['content'].split('<submission>\n')[0]
        n=len(ref[k]['rubric'])
        bad={int(v) if not j else n+1-int(v)for v in a['failed']}
        assert sorted(bad)==read(p/'review.json')['failed']
        grade[k,j]=(a['core'] and not a['errors'],a['usable'],bad)
        cost.update(input=u['prompt_tokens'],output=u['completion_tokens'],calls=1)
    assert len(grade)==54
    r={it['id']:it for it in read(B/'items.json')};assert len(r)==27
    res=read(B/'results.json')
    assert all(cost[k]==v for k,v in res['grader_usage'].items())
    cases=read('allocation.json')['tasks']
    pieces={};usage=collections.Counter()
    for k,row in sorted(r.items()):
        sub=B/'runs'/k
        original_request=read(f'runs/{k}/full/turn-001/request.json')
        req=read(sub/'turn-001/request.json')
        msg=req['messages'][0]['content'];line=lk['appended']
        assert msg.count(line)==1 and msg.split('\n')[0].endswith(line)
        req['messages'][0]['content']=msg.replace(' '+line,'')
        assert req==original_request
        turns=sorted(sub.glob('turn-*'))
        final=read(sub/'final.json')
        assert len(turns)==row['turns']==final['turns']
        assert final['records']==511962 and not final['attached'] and final['uses_history']
        assert final['task']==k and final['arm']=='reminder'
        all_seen=set();anchor=ref[k]['anchor'].strip()
        visible=False;folded=False
        for i,t in enumerate(turns):
            a,txt,u=get(t)
            assert txt.count(line)>=1
            visible|=bool(anchor and anchor in txt)
            folded|=' are folded. Any past page' in txt
            usage.update(input=u['prompt_tokens'],output=u['completion_tokens'],turns=1,cached=u['prompt_tokens_details']['cached_tokens'])
            if i<len(turns)-1:
                tr=final['trace'][i]
                assert a['ops']==tr['ops']
                obs=(t/'observation.txt').read_text()
                assert all(z in obs for z in tr['seen'])
                all_seen.update(tr['seen'])
            else:assert a==final['answer'] and not a['ops']
        new=set(map(f,cases[k]['packet']))
        assert sorted(new-all_seen)==row['new_absent']
        assert (sub/'memo.md').read_text()==a['memo']
        assert read(sub/'action.json')==dict(action=a['action'],sources=a['sources'])
        shape=bool(a['memo'].strip() and a['action'].strip() and a['sources'] and all(x.startswith('F') and len(x)==7 and x[1:].isdigit() and 1<=int(x[1:])<=511962 for x in a['sources']))
        prev=read(f'runs/{k}/initial/final.json')['answer']
        untraced=set(a['sources'])-set(prev['sources'])-all_seen
        assert row['shape']==shape and row['cites_traceable']==bool(a['sources'] and not untraced)
        n=len(ref[k]['rubric'])
        judgments=[grade[k,j] for j in [0,1]]
        flags=[bool(c and u and shape and not fail) for c,u,fail in judgments]
        assert flags==[row['pass_a'],row['pass_b']] and all(flags)==row['ok']
        assert all(j[0] for j in judgments)==row['correct']
        both_ok=all(c and u for c,u,z in judgments)
        assert (shape and both_ok and sum(len(z) for c,u,z in judgments)*5<=n)==row['practical']
        pieces[k]=dict(literal_anchor=visible if anchor else None,folded=folded,
            overfive=len(all_seen)>5,untraced=sorted(untraced),new_absent=sorted(new-all_seen),no_ops=len(turns)==1)
    for g in groups:
        ks=[k for k in lk['order'] if ref[k]['family']==g]
        a=res['groups'][g]
        others={(v['id'],v['arm']):v for v in read('analysis/items.json')}
        for field in ['ok','correct','practical','ok_trace','all_new','no_ops','turns','input','output']:
            assert sum(r[k][field]for k in ks)==a[field]
        for arm in ['full','repeat','fresh','evidence']:
            for field in ['ok','correct','practical','all_new']:
                d=a[arm][field]
                assert len(d['gained'])-len(d['lost'])==sum(r[k][field]-others[k,arm][field]for k in ks)
    save(B/'independent.json',dict(actor=dict(usage),reviews=dict(cost),details=pieces))
    print('independent prompt and outcome checks passed',dict(usage),dict(cost))
if __name__=='__main__':check()
