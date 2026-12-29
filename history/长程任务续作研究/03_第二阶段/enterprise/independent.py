"""Offline cross-check from raw responses. No subject, grader or network code is imported.
The analysis augments but never edits the locked assessment. Run AFTER score.py.
"""
import collections, csv, hashlib, json, re, statistics, sqlite3
from pathlib import Path
from scipy.stats import binomtest
D=Path(__file__).resolve().parent
A=D/'analysis'
H='14b012ca10593d800879a28ba4eb4c21df7311457d12eee9c3501f4bfad361cb'
def read(path):
    return json.loads((D/path).read_text())
def h(path):
    return hashlib.sha256((D/path).read_bytes()).hexdigest()
def save(path,data):
    path=D/path
    if path.exists():
        assert read(path)==data,path
    else:
        path.write_text(json.dumps(data,ensure_ascii=False,indent=1)+'\n')
def f(n):
    return f'F{n:06d}'
def get(p):
    r=read(p/'result.json')
    audit=r['audit']
    assert r['model']=='gpt-6.2-sol' and audit['effort']=='medium' and audit['authentication']=='chatgpt'
    assert audit['base_instructions']==audit['developer_instructions']==''
    assert audit['per_call_ephemeral'] and audit['isolated_dynamic_tools']
    assert audit['tools_requested']==audit['inherited_sources']==0
    assert r['choices'][0]['finish_reason']=='stop'
    msg=read(p/'request.json')['messages']
    assert len(msg)==1 and msg[0]['role']=='user'
    return json.loads(r['choices'][0]['message']['content']),msg[0]['content'],r['usage']
def exact(x,y):
    w=sum(a>b for a,b in zip(x,y,strict=True))
    l=sum(a<b for a,b in zip(x,y,strict=True))
    n=len(x)
    p=float(binomtest(w,w+l).pvalue) if w+l else 1.
    return dict(n=n,wins=w,losses=l,ties=n-w-l,delta=(w-l)/n,p=p)
def run():
    assert __debug__ and h('experiment.lock.json')==H
    plan=read('experiment.lock.json')
    tasks=read('allocation.json')
    ref=read('assessment/key.json')
    for path,sha in plan['files'].items():
        assert h(path)==sha,path
    for name,sha in read('sealed/predictions.json').items():
        assert h(name)==sha
    data=read(A/'results.json')
    rows={(r['id'],r['arm']):r for r in read(A/'items.json')}
    assert len(rows)==162 and set(rows)==set(map(tuple,plan['schedule']))
    panels={};manifest={}
    tokens=collections.Counter();grades=collections.Counter()
    for idx,(k,a,j) in enumerate(plan['judging']):
        sub=Path('ratings')/('item-%04d'%idx)
        raw,request,u=get(sub)
        for name in ['request.json','result.json','review.json']:
            manifest[str(sub/name)]=h(sub/name)
        grades.update(input=u['prompt_tokens'],output=u['completion_tokens'],n=1)
        n=len(ref[k]['rubric'])
        failed={n+1-int(i) if j else int(i) for i in raw['failed']}
        assert failed<=set(range(1,n+1))
        assert sorted(failed)==read(sub/'review.json')['failed']
        assert f"Question: {tasks['tasks'][k]['question']}\n" in request
        assert not re.search(r'\bF\d{6}\b',request.split('<submission>\n')[-1])
        assert (k,a,j) not in panels
        panels[k,a,j]=(bool(raw['core'] and not raw['errors']),raw['usable'],failed)
    assert len(panels)==324 and all(data['grader_usage'][x]==v for x,v in grades.items())
    checks={};extra={};features=[]
    groups={'update':[],'process':[]}
    for k,t in tasks['tasks'].items():
        groups[ref[k]['family']].append(k)
        prior=read(f'runs/{k}/initial/final.json')['answer']
        new=set(map(f,t['packet']))
        anchor=ref[k]['anchor'].strip().replace('\\n','\n').replace('\r','')
        for a in ('initial','small','full','repeat','fresh','evidence'):
            row=rows[k,a];sub=Path('runs')/k/a
            final=read(sub/'final.json')
            turns=sorted((D/sub).glob('turn-*'))
            assert len(turns)==row['turns']
            observed=set(map(f,t['packet'])) if a=='evidence' else ({f(t['initial'])} if a=='initial' else set())
            hits=set();prior_visible=(a not in ('initial','fresh'));counts=collections.Counter()
            has_anchor=False;folded=False;seen_in_tools=set();streams={}
            for i,p in enumerate(turns):
                output,prompt,u=get(p)
                tokens.update(input=u['prompt_tokens'],output=u['completion_tokens'],turns=1,cached=u['prompt_tokens_details']['cached_tokens'])
                assert ('Previous work in this case (retained verbatim):\n'+prior['memo']+'\n' in prompt)==prior_visible
                has_anchor|=bool(anchor and anchor in prompt)
                folded|=' are folded. Any past page' in prompt
                if i==len(turns)-1:
                    assert not output['ops'] and output==final['answer']
                    break
                assert output['ops']==final['trace'][i]['ops']
                counts.update(o.split()[0].lower() if o.split() else '(blank)' for o in output['ops'])
                obs=(p/'observation.txt').read_text()
                seen=set(final['trace'][i]['seen'])
                # within emits the name once at stream creation. A later page can begin mid-document.
                made=[op for op in output['ops'] if op.strip().split(' ')[0].lower() not in ('page','more')]
                streams.update(zip(final['trace'][i]['created'],made,strict=True))
                for doc in seen-set(re.findall(r'\bF[0-9]{6}\b',obs)):
                    assert doc in seen_in_tools
                    parts=re.split(r'(?m)^Stream (\d+) / page \d+ [^\n]*\n',obs)
                    matching=[body for ix,body in zip(parts[1::2],parts[2::2],strict=True)
                              if streams[ix].lower().startswith('within '+doc.lower()+' ') and 'more '+ix in output['ops']]
                    assert matching,(k,a,doc)
                    db=sqlite3.connect((D/'assets/office.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True)
                    body=db.execute('select raw from docs where id=?',(int(doc[1:]),)).fetchone()[0]
                    db.close()
                    body=body.replace('\\n','\n').replace('\r\n','\n').replace('\r','\n')
                    assert all(len(text.strip())>=80 and text.strip()[:80] in body for text in matching)
                seen_in_tools.update(seen)
                observed.update(seen)
                hits.update(new&seen)
            cites=set(output['sources'])
            def in_scope(s):
                if not re.fullmatch('F[0-9]{6}',s):return False
                i=int(s[1:])
                if a=='initial':return i in tasks['background'][:511] or i==t['initial']
                if a=='small':return i in tasks['background'][:5119-len(new)] or s in new or i==t['initial']
                return 0<i<=511962
            shape=bool(output['memo'].strip() and output['action'].strip() and cites and all(map(in_scope,cites)))
            assert len(observed)==row['exposed'] and sorted(new-observed)==row['new_absent']
            traced=bool(cites and cites<=observed.union(prior['sources'] if prior_visible else []))
            both=[panels[k,a,j] for j in (0,1)];n=len(ref[k]['rubric'])
            sound=all(c and active for c,active,z in both)
            passed=[bool(shape and c and active and not z) for c,active,z in both]
            omitted=[z for c,active,z in both]
            missing=sum(map(len,omitted))
            check=dict(ok=all(passed),ok_no_format=sound and missing==0,ok_either=any(passed),
                ok_trace=all(passed) and traced,practical=shape and sound and 5*missing<=n,
                pass_a=passed[0],pass_b=passed[1],disagree=(passed[0]!=passed[1]),shape=shape,
                correct=all(c for c,active,z in both),both_core_fail=not any(c for c,active,z in both),
                missed_by_either=sorted(set.union(*omitted)),missed_by_both=sorted(set.intersection(*omitted)),
                fact_agree=n-len(omitted[0]^omitted[1]),new_seen=len(observed&new),cites_traceable=traced)
            for key,v in check.items():assert v==row[key],(k,a,key,row[key],v)
            assert abs(row['fulfilled']-(2*n-missing)/(2*n))<1e-10
            checks[k,a]=check
            diag=dict(id=k,arm=a,history=prior_visible,no_operation=(len(turns)==1),ops=sum(counts.values()),
                  tools_docs=len(seen_in_tools),tools_new=len(hits),overfive=len(seen_in_tools)>5,
                  cites_unobserved=sorted(cites-observed-set(prior['sources'] if prior_visible else [])),
                  literal_anchor=has_anchor if anchor else None,has_folded=folded,
                  new_absent=sorted(new-observed),core_disagree=both[0][0]!=both[1][0],
                  same_memo=(prior['memo']==output['memo']),inherited_only=bool(prior_visible and cites and cites<=set(prior['sources'])))
            extra[k,a]=diag
            features.append(diag)
    assert all(data['actor_usage'][x]==v for x,v in tokens.items())
    out={}
    for g,ks in groups.items():
        report=data[g];n=len(ks);assert n==report['n']
        stable=[];ms={}
        for k in ks:
            if all(checks[k,a]['both_core_fail'] and not checks[k,a]['ok'] for a in ('full','repeat')) and set(extra[k,'full']['new_absent'])&set(extra[k,'repeat']['new_absent']):
                stable.append(k)
        assert sorted(stable)==report['stable_candidates']
        for xy,vals in report['paired'].items():
            x,y=xy.split('_vs_')
            for var,comparison in vals.items():
                values=[[int(checks[k,a][var]) for k in ks] for a in [x,y]]
                comp=exact(*values)
                assert all(abs(comp[t]-comparison[t])<1e-10 for t in comp)
        for a in report['arms']:
            subset=[extra[k,a] for k in ks]
            arm={key:sum(bool(r[key]) for r in subset) for key in ('no_operation','overfive','literal_anchor','has_folded','cites_unobserved','core_disagree','same_memo','inherited_only')}
            arm.update(ops=sum(r['ops'] for r in subset),max_tools_docs=max(r['tools_docs'] for r in subset),
                       never_received_new=sum(bool(r['new_absent']) and rows[r['id'],a]['new_seen']==0 for r in subset),
                       coverage_fail_strict=sum(not r['new_absent'] and not checks[r['id'],a]['ok'] for r in subset))
            if g!='update':del arm['literal_anchor']
            ms[a]=arm
        out[g]=dict(stable=stable,arms=ms,
           twice_no_operation=[k for k in ks if all(extra[k,a]['no_operation'] for a in ('full','repeat'))],
           twice_not_all_new=[k for k in ks if all(extra[k,a]['new_absent'] for a in ('full','repeat'))],
           same_missing=[k for k in ks if set(extra[k,'full']['new_absent'])&set(extra[k,'repeat']['new_absent'])],
           full_repeat_agree={v:sum(checks[k,'full'][v]==checks[k,'repeat'][v] for k in ks) for v in ['ok','correct']})
    pv={g:data[g]['paired']['evidence_vs_full']['ok']['p'] for g in groups}
    for g,x in pv.items():
        assert abs(max(x,min(1,2*min(pv.values())))-data[g]['holm'])<1e-10
    save('sealed/ratings.json',manifest)
    save('analysis/exposure_checks.json',features)
    save('analysis/independent.json',dict(groups=out,actor=dict(tokens),review=dict(grades),prediction_seal=h('sealed/predictions.json'),rating_seal=h('sealed/ratings.json')))
    print('Independent verification OK:',len(checks),'deliverables,',len(panels),'blind reviews,',len(groups),'families')
if __name__=='__main__':run()
