"""Descriptive costs for the same timepoint. No independent sampling assumptions."""
from summary3 import *
from statistics import median
from collections import Counter
def seen_once(t,r,m):
    # Only displayed source rows with identical full locator and identical text,
    # excluding archived traces of our own private notes.
    base=RUN/t/r/m
    got=set()
    slots=[base/'opening.json',*sorted(base.glob('step*/observation.json'))]
    for file in slots:
        if file.is_file():
            for key,i,off,n,h in read(file)['seen']:
                if n and re.match(r'^[a-f0-9]{10}/|^event/',key):
                    got.add((key,i,off,n,h))
    return got
def costs(last):
    data=aggregate(last)
    def stats(ds):
        def spec(xs):
            return dict(sum=sum(xs),median=median(xs)if xs else None,lower=sum(x<0 for x in xs),higher=sum(x>0 for x in xs))
        return dict(n=len(ds),H=sum(q['tokens'][0]for q in ds),W=sum(q['tokens'][1]for q in ds),cold_reused=sum(q['tokens'][2]for q in ds),
            tags=sorted(set(q['tag'] for q in ds)),executor=spec([q['executor_minus_cold']for q in ds]),workflow=spec([q['workflow_minus_cold']for q in ds]),
            no_queries=sum(q['queries'][1]==0 for q in ds),
            H_and_W_shared=sum(q['same_version_chars']for q in ds),W_visible=sum(q['work_chars']for q in ds))
    pairs=data['pairs']
    mat={}
    for q in pairs:
        t=q['tag']
        m=q['method']
        h,w,n=q['passed']
        avail=q['has_input']
        a=seen_once(t,'H',m)
        b=seen_once(t,'W',m)
        chars=lambda s:sum(x[3]for x in s)
        q['same_version_chars']=chars(a&b)
        q['work_chars']=chars(b)
        q['shared_files']=len({x[0]for x in a&b})
        q['work_files']=len({x[0]for x in b})
        q['both_ok']=w and n
        q['outcome']=['both_fail','cold_only','route_only','both_pass'][2*int(w)+int(n)]
        source=read(REPORT/t/'cost.json')['rows']
        q['w_repeated_bytes']=next(it['redelivery_bytes'] for it in source if it['role']=='W' and it['method']==m)
        mat[t+m]=q
    def section(xs):
        return dict(counts=dict(Counter(q['outcome'] for q in xs)),
                    all=stats(xs),
                    both=stats([q for q in xs if q['both_ok']]),
                    all_three_pass=stats([q for q in xs if all(q['passed'])]),
                    no_query=stats([q for q in xs if q['queries'][1]==0]),
                    delivered=stats([q for q in xs if q['passed'][1]]))
    return dict(tags=data['tags'],all=section(pairs),with_text=section([q for q in pairs if q['has_input']]),
                continuing=section([q for q in pairs if q['tag']!='T1' and q['has_input']]),
                routes={m:section([q for q in pairs if q['method']==m and q['has_input']]) for m in ROLES},
                by_time={t:section([q for q in pairs if q['tag']==t and q['has_input']]) for t in data['tags']},rows=mat,
                units="tokens including cached inputs. Shared characters count exact source rows by path with abbreviated revision or event, line, offset, length and 16 hex SHA prefix. Each source location counted once per job. Repeated prompts excluded. Does not estimate unnecessary reads. Same cold order reused across routes in each timepoint.")
if __name__=='__main__':
    v=costs(sys.argv[1])
    if '--write'in sys.argv:put(REPORT/('paired_'+sys.argv[1]+'.json'),v)
    print(v['with_text']['counts'],v['with_text']['both'])
