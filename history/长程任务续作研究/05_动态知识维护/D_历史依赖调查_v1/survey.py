"""Historical distribution. The shadow decision probes and real subsequent actions are kept separate."""
from review import *
import itertools, math
B1=OUT/'batch1'
def save_csv(path,rows):
    f=io.StringIO();w=csv.DictWriter(f,fieldnames=rows[0].keys())
    w.writeheader();w.writerows(rows)
    freeze(path,f.getvalue().encode('utf-8-sig'))
def dt_s(x,y):return int((DT.fromisoformat(y['ts'])-DT.fromisoformat(x['ts'])).total_seconds())
def ids(str_list):return str_list.split() if str_list!='-'else []
def candset(b):return set(re.findall(r'https://pypi\.org/project/apache-airflow-providers-([\w.-]+)/([0-9.]+(?:rc\d+)?)/',b))
def stable(v):return re.sub(r'rc\d+$','',v)
def witness_kind(r):
    return 'announced' if r['kind']=='release'and r['status']in ('pass','partial') else 'next_candidate' if r['kind']=='release'else 'action'
def candidates(X,rows):
    titles=[]; matched=set()
    extra=[]
    for p in P:
        for x in events(p):
            s=x['subject'];rid=x['id']
            if VOTE.search(s):
                kind='follow_up' if RE.match(s) else 'outcome' if RESULT.search(s)else 'launch'
                if kind=='launch':matched.add(rid)
                titles.append(dict(id=rid,project=p,utc=x['ts'],thread=x['thread'],case=kind,title=s))
            else:
                b=flat(re.sub(r'(?m)^>.*','',x['body']))
                m=re.search(r'(?i)(?:\[\s*\]\s*[-+]1|cast your vote|vote will be open|vote is open|[Cc]all.{0,14}\bvote\b|lazy consensus vote|requested to vote|start.{0,8}a vote|open.{0,8}a vote|please vote|[1-9]\d hours.{0,33}vote|vote.{0,33}[1-9]\d hours|formally vote|formal vote)',b)
                if m:extra.append(dict(id=rid,title=s,match=m.group(),thread=x['thread']))
    assert {r['start']for r in rows}==matched,matched.symmetric_difference({r['start']for r in rows})
    return titles,extra
def evidence_check(X,row):
    a=row['start'];d=row['decision'];y=row['prior']
    if not ids(y):return
    b=X[y]['body'];quoted=flat(b.replace('>',''))
    if a in ('F22455','F22797','F22954','F23129'):
        assert candset(b)==candset(X[a]['body']) and candset(b)
    else:
        needs=dict(F23165=['1.16.0rc1'],M144089=['final release','read only'],S37288=['framework','explicitly'],S37631=['TIME(n) WITHOUT TIME ZONE'],S37881=['4.0.x','justification'],S37963=['optional','SPARK-51207'])
        assert all(sub in quoted and sub not in X[d]['body'] for sub in needs[a]),(a,y)
def table(X):
    rows=input_rows();titles,extra=candidates(X,rows)
    peer={r['start']:r for r in csv.DictReader((ROOT/'audit/independent/逐轮判定.csv').open(encoding='utf-8-sig'))}
    assert set(peer)==set(r['start']for r in rows)
    result=[];after=[];gates=[]
    for r in rows:
        a=r['start'];p=X[a]['project'];u=r['prior'];d=r['decision'];o=X.get(d);z=r['witness'];w=X.get(z)
        ls=prior(r,X);chain=[q['id']for q in ls]
        assert ls[0]==X[a] and (not o or X[a]['j']<o['j'])
        evidence_check(X,r)
        rank=chain[::-1].index(u)+1 if u!='-'else 0
        dep=('none' if not o else 'unknown' if r['status']=='unclear' else
             'current' if rank==0 else 'previous' if rank==1 else 'earlier')
        # A sole variation is whether to restate how to turn on the previous framework.
        core=dep if a!='S37288'else'current'
        assert (peer[a]['decision']or'-')==d and peer[a]['dependency']==core,(a,peer[a])
        assert peer[a]['needed']==(''if a=='S37288'else u.strip('-'))
        assert {'closed':'unclear','postpone':'defer','pass_disputed':'pass'}.get(peer[a]['status'],peer[a]['status'])==r['status']
        if w:
            assert o and w['project']==p and 0<dt_s(o,w)<=30*86400,(a,z)
            after.append(dict(start=a,decision=d,witness=z,type=witness_kind(r),decision_utc=o['ts'],observed_utc=w['ts'],elapsed_s=dt_s(o,w),subject=w['subject'],note=r['note']))
        y=None if dep!=core else X.get(u)
        result.append(dict(project=p,start=a,start_utc=X[a]['ts'],decision=d,decision_utc=o['ts'] if o else '',kind=r['kind'],status=r['status'],
            scope=r['action'],core=core,required=y['id']if y else '',rank=rank if y else '',
            gap_seconds=dt_s(y,o)if y else '',gap_inbox=o['j']-y['j']if y else '',
            head_scope_only='current' if a in ('S37631','S37963','M144089')else core,
            stricter=dep,extra_strict_only=u if dep!=core else '',required_in_same_header_thread=bool(y and o['thread']==y['thread']) if y else '',
            thread_len_before=len(chain),same_header_thread=bool(o and o['thread']==a) if o else '',
            witness=z,note=r['note']))
        if y:
            assert y['ts']<o['ts']
            slots={str(hours):sum(0<=dt_s(x,o)<=hours*3600 for x in load(p)if x['j']<o['j'])for hours in (24,72)}
            gates.append(dict(start=a,decision=d,required=u,rank=rank,global_distance=o['j']-y['j'],elapsed_h=round(dt_s(y,o)/3600,3),inside24=dt_s(y,o)<=86400,inside72=dt_s(y,o)<=259200,
                within_decision_thread=o['thread']==y['thread'],within_launch_thread=y['thread']==a,report=o['subject'],evidence=y['subject'],**slots))
    return result,after,gates,titles,extra
def manifest_check(X):
    out=[]
    for r in input_rows():
        if r['start'][0]!='F' or r['kind']!='release':continue
        a,d,z=(r[k]for k in ('start','decision','witness'));src=candset(X[a]['body'])
        if not src:continue
        omit={'F22954':{'amazon'},'F23129':{'amazon','openlineage'}}.get(a,set())
        assert len(src)==len(dict(src))
        confirmed=candset(X[z]['body']) if r['status']!='cancel'else set()
        assert {(k,stable(v))for k,v in src if k not in omit and r['status']!='cancel'}==confirmed
        for k,v in sorted(src):
            cond='canceled' if r['status']=='cancel' else 'excluded' if k in omit else 'announced'
            out.append(dict(start=a,decision=d,provider=k,rc=v,action=cond,witness=z,announced=dict(confirmed).get(k,'')))
    return out
def voter(X):
    # Positive votes explicitly designated binding in-scope *by sender*. Not actual historical PMC eligibility.
    explicit={r['start']:r for r in input_rows('explicit.tsv')}
    out=[];by_item=[]
    for r in input_rows():
        if r['kind']!='release':continue
        a=r['start'];d=r['decision'];u=X[a];p=u['project']
        line=explicit.get(a)
        if not line:assert p=='maven'
        yes=ids(line['explicit_binding_yes']) if line else []
        neg=ids(line['opposition_or_withdrawal']) if line else []
        pos=prior(r,X);keys=[k['id']for k in pos]
        assert all(y in keys for y in yes+neg)
        assert len(set(X[y]['author']for y in yes))==len(yes)
        for y in yes:
            assert '+1' in X[y]['body'] and 'binding' in X[y]['body'].lower(),(y,a)
        # independent broad signal scan on original speakers, no counting quoted responses
        for m in pos:
            b=flat(re.sub(r'(?m)^>.*','',m['body']))
            ptn=r'(?i)(?:\+\s*1\W{0,5}binding\b|(?<!non-)(?<!non )\bbinding\W{0,5}\+\s*1)'
            signal=bool(re.search(ptn,b[:180] if m['id']!=a else b))
            if signal and m['id']not in yes+['F22456']:assert m['id']=='F22531'  # threshold, not the sender's own binding vote
            by_item.append(dict(start=a,id=m['id'],ts=m['ts'],explicit=m['id']in yes,
                          negative_or_withdrawal=m['id']in neg,cue=signal))
        last3=sorted(yes,key=lambda i:X[i]['j'])[-3:]
        span=len(pos)-keys.index(last3[0])if len(yes)>=3 else 0
        out.append(dict(start=a,project=p,decision=d,status=r['status'],explicit_yes_ids=' '.join(yes),n_explicit=len(yes),three=len(yes)>=3,span=span,
             negative_or_withdrawal=' '.join(neg),note=line['notes'] if line else '未逐票自注约束身份，不把未注明当非约束票'))
    return out,by_item
def run(save=True):
    X=db();rows,after,extra,titles,omitted=table(X)
    actions=manifest_check(X);votes,marks=voter(X)
    summary={}
    for p in P+('all',):
        s=[r for r in rows if r['project']==p or p=='all']
        support=[r for r in votes if r['project']==p or p=='all']
        summary[p]=dict(n=len(s),status=dict(Counter(r['status']for r in s)),kind=dict(Counter(r['kind']for r in s)),
              dep=dict(Counter(r['core']for r in s)),affirmed=sum(r['witness']!='-'for r in s),
              explicit_three=sum(r['three']for r in support),release=len(support))
    stats=dict(projects=summary,n_rows=len(rows),unique_next=len(set(r['witness']for r in after)),
        elapsed_seconds_max=max(r['gap_seconds']or 0 for r in rows),
        totals={field:dict(Counter(r[field]for r in rows))for field in ('core','head_scope_only','stricter')},
        versions=dict(Counter(r['action']for r in actions)),future=dict(Counter(r['type']for r in after)),
        explicit_status=dict(Counter(r['status'] for r in votes if r['three'])),
        matched_quarter=len(titles),archive=len(X),quarter=sum(C0<=x['ts']<C1 for x in X.values()))
    if save:
        for name,items in zip('rounds outcomes gaps subjects alternative components rollcall ballots'.split(),[rows,after,extra,titles,omitted,actions,votes,marks]):
            save_csv(B1/(name+'.csv'),items)
        record(B1/'summary.json',stats)
    print(json.dumps(stats,ensure_ascii=False));print('additional',[(r['id'],r['match']) for r in omitted])
    return stats
if __name__=='__main__':run('--dry'not in sys.argv)
