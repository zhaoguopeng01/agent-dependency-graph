"""Usage from individual receipts. No new calls. Include failed and diagnostic calls separately."""
from blind import *
import repair
import bounded
import fork
import overflow
def stats(rows):
    return {k:sum(x[k] for x in rows) for k in ['input','output','cached','reason','count','wall','retries']}|{'n':len(rows)}
def main():
    threads=set()
    summary={}
    audit={}
    def add(row):
        assert row['thread'] not in threads
        threads.add(row['thread'])
    for part,window in dict(first=range(1,4),second=range(4,7),science=range(7,10),parent=range(10,14),remaining=range(14,16)).items():
        data={}
        for a in ARMS:
            p=[];tim=[];steps=[]
            for k in window:
                s=spot(k,a)
                if overflow.stopped(k).exists() and a=='G':
                    b=read(s/'maintain/usage.json');b['count']=b['input']+b['output']
                    add(b);p.append(b)
                    steps.append(dict(maint=b['count'],use=0,packet_tokens=0,unbound=[]))
                    tim.append(dict(maint=b['wall'],use=0,cpu=0))
                    audit[str(k)]=read(overflow.stopped(k))['G']
                    assert b['thread']==audit[str(k)]['usage']['thread'] and b['window']==475000
                    continue
                rec=read(s/'receipt.json')
                steps.append(rec)
                tim.append(read(s/'timing.json'))
                for key,z in rec['bill'].items():
                    add(z);p.append(z)
                    assert z['count']==z['input']+z['output'] and z['window']==475000
                    assert read(s/key/'usage.json')=={n:v for n,v in z.items() if n!='count'}
                assert rec['total']==rec['use']+rec['maint']<=128000 and rec['packet_tokens']<=16384
                if a=='G':
                    candidates=rec['packet']['本期候选']
                    headings=rec['packet']['上稿共用来源且本次应复查的事项']
                    audit[str(k)]=dict(task=rec['id'],t=rec['t'],candidates=len(candidates),
                     statuses=dict(Counter(z['状态'] for z in candidates)),rejected=rec['meta']['reject'],
                     prior_unchecked=rec['meta']['unreviewed'],flagged=headings,packet_tokens=rec['packet_tokens'],
                     visible_tokens=count(rec['visible']),trace_bytes=len(fmt(rec['trace']).encode()),
                     doc_count=len(rec['visible']['截至当前的原件']))
            data[a]=stats(p)|dict(maint=sum(x['maint'] for x in steps),use=sum(x['use'] for x in steps),
             active=sum(z['maint']+z['use'] for z in tim),cpu=sum(z['cpu'] for z in tim),
             peak_package=max(x['packet_tokens'] for x in steps),unbound=[x['unbound'] for x in steps if x['unbound']])
        summary[part]=data
    for a in ARMS:
        t=[val[a] for part,val in summary.items() if part!='total']
        if 'total' not in summary:summary['total']={}
        summary['total'][a]={key:sum(x[key] for x in t) for key in t[0] if key not in ('unbound','peak_package')}
    unique=[];variants={'P':[],'L':[]}
    for k in range(1,7):
        f=repair.ROOT2/str(k)/'result.json'
        x=read(f)
        for key,row in x['unique'].items():
            unique.append(row['bill']);add(row['bill'])
        for a,h in x['hashes'].items():variants[a].append(x['unique'][h]['bill'])
    c=bounded.check_alt()
    for b in c['bill'].values():add(b)
    carry=fork.entries()
    for x in carry:add(x['bill'])
    carry_total=stats([x['bill'] for x in carry])
    costs=dict(by_batch=summary,diag_real=stats(unique),diag_equiv={a:stats(p) for a,p in variants.items()},threads=len(threads),carry=carry_total,
                compact=stats(list(c['bill'].values()))|dict(maint=c['maint'],use=c['use'],packet=c['packet_tokens']),
                total_tokens=sum(y['count'] for y in summary['total'].values())+stats(unique)['count']+c['total']+carry_total['count'])
    costs['extra_compact']={}
    for k in (13,14,15):
        if not overflow.stopped(k).exists():continue
        r=overflow.bounded_alt(k,False)
        for b in r['bill'].values():add(b)
        costs['extra_compact'][str(k)]=stats(list(r['bill'].values()))|dict(maint=r['maint'],use=r['use'],packet=r['packet_tokens'])
        costs['total_tokens']+=r['total']
    costs['threads']=len(threads)
    assert costs['total_tokens']==sum(d['input']+d['output'] for d in map(read,ROOT.rglob('usage.json')))
    assert len(list(ROOT.rglob('usage.json')))==len(threads)
    assert len(list(ROOT.rglob('answer.json')))==len(threads)
    assert not list(ROOT.rglob('unresolved.json'))
    return costs,audit
if __name__=='__main__':
    x,y=main();print(json.dumps(x,ensure_ascii=False,indent=2))
    if '--save' in sys.argv:put(ROOT/'usage_totals.json',x);put(ROOT/'candidates.json',y)
