"""Audit costs, documents, and incremental predicates after output freeze. No paid calls."""
from study import *
from collections import Counter
import statistics

def evaluate():
    lock=check()
    sources=read(BOX)
    expected=read(P/'audit/expected.json')
    assert sources==inputs()
    assert digest(LOCK)==read(P/'gate.json')['lock']
    for k,raw in sources['agendas'].items():
        assert sha(raw)==expected['source'][k]['tsv_sha256']
    result={}
    threads=set();requests=set()
    pred=read(DIR/'ABC/hold.json')['audit']['discovery']
    actual=read(DIR/'ABC/hold.json')['packet']['原稿依赖复核']
    assert pred['verified']==actual['已核对位置']
    claims=[]
    for x in pred['verified']:
        f=x['file'];idx=x['line']
        line=sources['work'][f].splitlines()[idx-1]
        assert x['quote'] in line
        if x['subject']=='总计':
            def count_status(table):
                return len(table) if x['field']=='总数' else sum(row[-1]==x['field'] for row in table.values())
            before,after=map(count_status,[expected['initial'],expected['expected']])
        else:
            pos=domain.FIELDS.index(x['field'])
            before=expected['initial'][x['subject']][pos]
            after=expected['expected'][x['subject']][pos]
        good=(str(before)==x['equals'] and str(after)==x['now'] and
              (before==after)==(x['verdict']=='原义仍成立'))
        claims.append(dict(line=idx,phrase=x['quote'],field=x['field'],subject=x['subject'],
                           was=before,now=after,ok=good,action=x['verdict']))
    req=[]
    for m in lock['order']:
        p=DIR/m;h=read(p/'hold.json');r=read(p/'result.json')
        assert read(P/'gate.json')['holds'][m]==digest(p/'hold.json')==r['hold']
        assert h['issue']=='' and not r['issue'] and r['parent']==digest(FIRST) and r['visible']==digest(BOX)
        assert read(P/'audit/blind'/(read(P/'key.json')[m]+'.json'))==r['work']
        if m=='U':
            docs,raw=u.project(sources['rule'],sources['agendas'])
            assert all(x in docs for x in h['packet']['docs'])
            assert {v for v in expected['basis'].values()}<={x['file'] for x in h['packet']['docs']}
        else:
            common=h['packet']['值班资料']
            assert sha(fmt(common))==lock['view']
            for k,v in common['选题'].items():
                assert [v['现值'][q] for q in domain.FIELDS]==expected['expected'][k]
                assert v['依据']['时地'][0].split(':')[0]==expected['basis'][k]
        assert r['calls'][:len(h['calls'])]==h['calls']
        assert {f.parent.name for f in p.glob('*/usage.json')}=={x['step'] for x in r['calls']}
        assert not list(p.rglob('unresolved.json'))
        calls=r['calls'];sums={k:sum(c[k] for c in calls) for k in ('input','output','cached','reason','retries','wall')}
        assert sums['input']+sums['output']==r['total']<=BUDGET
        for call in calls:
            assert call['thread'] not in threads and call['structured']<=OUTPUT
            threads.add(call['thread']);requests.add(call['request_sha256'])
            assert call['window']==475000
            rec=read(p/call['step']/'request.json')
            if call['step']=='index':
                assert rec['messages'][0]['content'].endswith(fmt(dict(岗位规则=sources['rule'],工作稿=c.numbered(sources['work']))))
            if call['step']=='backcheck':
                assert rec['messages'][0]['content'].endswith(fmt(dict(岗位规则=sources['rule'],本期委托=sources['goal'],
                    原工作稿=c.numbered(sources['work']),当前资料=h['packet']['值班资料'])))
            if call['step']=='writer_1':
                req.append((m,call['request_sha256']))
        assert all((p/file).read_text()==s for file,s in r['work'].items())
        hist=r['after']['consulted']
        lookups=[v for turn in hist for v in turn['requests']]
        times=[read(p/(name+'_time.json')) for name in ('hold','write')]
        result[m]=dict(maint=h['total'],writer=r['total']-h['total'],total=r['total'],packet=h['packet_tokens'],
            calls=len(calls),reads=len(hist),requests=len(lookups),files=sorted({d['path'] for d in lookups}),
            cpu=round(sum(z['cpu'] for z in times),4),active=round(sum(z['wall'] for z in times),4),
            stage_seconds=[round(z['wall'],4) for z in times],model_seconds=round(sums.pop('wall'),4),
            first_writer=calls[len(h['calls'])]['input']+calls[len(h['calls'])]['output'],
            extra_turns=sum(z['input']+z['output'] for z in calls[len(h['calls'])+1:]),
            hold_bytes=(p/'hold.json').stat().st_size,work_bytes=sum(len(s.encode()) for s in r['work'].values()),**sums)
    assert len({v for m,v in req if m in ('I+','AB','K')})==1
    return dict(model=lock['pins']['client'],calls=len(threads),unique_requests=len(requests),
                total=sum(d['total'] for d in result.values()),order=lock['order'],old_setup=read(FIRST)['cost']['total'],
                first_writer_hash=dict(req),account=result,predicates=claims)

if __name__=='__main__':
    q=evaluate()
    if '--save' in sys.argv:put(P/'audit/cost.json',q)
    assert q==read(P/'audit/cost.json')
    print(q['calls'],q['total'],q['unique_requests'])
    for m,v in q['account'].items():print(m,v['maint'],v['writer'],v['total'],v['reads'],v['active'],v['files'])
