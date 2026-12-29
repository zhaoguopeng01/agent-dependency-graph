"""Reproducible cost and item denominators. No conversion of tokens to subscription fees."""
from pairs3 import costs
from summary3 import *
from collections import Counter
from datetime import datetime
from statistics import median
def ledger(last):
    data=aggregate(last)
    hand_costs=costs(last)
    billed=[]
    stages={}
    paired=[]
    seen=set()
    for t in data['tags']:
        table=read(REPORT/t/'verdict.json')['answers']
        jobs=read(REPORT/t/'cost.json')['rows']
        index=read(QC/(t+'.H.start.json'))
        bench={}
        dates=[]
        ends=[]
        for j in jobs:
            u=j['role']+j['method']
            job=read(RUN/t/u[0]/u[1]/'final.json')
            a,b=map(datetime.fromisoformat,(job['started'],job['finished']))
            dates.append(a)
            ends.append(b)
            need(round((b-a).total_seconds(),4)==j['hardware_seconds'],u)
            persisted=sum(len(job[k].encode()) for k in ('delivery','notes')) if job['status']=='done' else 0
            bench[u]=dict(accepted=table[u]['pass_strict'],content=table[u]['content'],status=job['status'],
                sec=j['hardware_seconds'],input=j['input'],output=j['output'],cached=j['cached'],total=j['total'],
                visible_delivered_bytes=persisted,commands=j['n_commands'])
            billed.append((t,u,bench[u]))
        n=bench['WN']
        for m in ROLES:
            h,w=bench['H'+m],bench['W'+m]
            p=hand_costs['rows'][t+m]
            need(p['tokens']==[z['total']for z in (h,w,n)],(t,m))
            paired.append(dict(tag=t,method=m,current_handoff=p['has_input'],same_ok=p['both_ok'],
                 all_ok=all(p['passed']),work_minus_cold=round(w['sec']-n['sec'],4),
                 joint_minus_cold=round(h['sec']+w['sec']-n['sec'],4),
                 W=w['total'],H=h['total'],N=n['total']))
        primary={}
        for r,kk in [('H','ABCDE'),('W','1234')]:
            primary[r]={k:dict(Counter(table[r+m]['items'].get(k,'no_submission')for m in ROLES))for k in kk}
        stages[t]=dict(role=bench,items=primary,cold_items=table['WN']['items'],
          elapsed_seconds=round((max(ends)-min(dates)).total_seconds()+index['load'],4),
          index_load=index['load'],started=min(dates).isoformat(),finished=max(ends).isoformat())
    def describe(ds):
        d={k:sum(r[k]for r in ds)for k in ('H','W','N')}
        d['n']=len(ds)
        if ds:
            d.update(cheaper_W=sum(r['W']<r['N']for r in ds),cheaper_total=sum(r['W']+r['H']<r['N']for r in ds),
                median_W_net=median([r['W']-r['N']for r in ds]),median_total_net=median([r['W']+r['H']-r['N']for r in ds]),
                faster_W=sum(r['work_minus_cold']<0 for r in ds),faster_total=sum(r['joint_minus_cold']<0 for r in ds),
                median_W_sec_net=median([r['work_minus_cold']for r in ds]),median_total_sec_net=median([r['joint_minus_cold']for r in ds]))
        return d
    keep=[r for r in paired if r['current_handoff']and r['same_ok']]
    filtered={'same_pass_with_text':describe(keep),'including_first':describe(paired),
              'both_and_knowledge':describe([r for r in keep if r['all_ok']]),
              'no_rebuild_episodes':describe([r for r in keep if (r['tag'],r['method'])!=('T2','R')])}
    cuts={t:describe([r for r in keep if r['tag']==t])for t in stages}
    for role,base in [('test',RUN),('screen',HERE/'ratings'),('panel',JUDGE)]:
        for t in stages:
            for p in sorted((base/t).rglob('usage.json')):
                th=read(p)['thread']
                need(th not in seen,'repeat thread')
                seen.add(th)
    need(len(seen)==data['costs']['steps']+sum(data['billing'][k]['requests']for k in ['first_screen','double_blind']),'count usage')
    totals=dict(actual_session_seconds=round(sum(k['sec'] for _,_,k in billed),3),
                sum_of_parallel_stage_durations=round(sum(s['elapsed_seconds']for s in stages.values()),3),
                index_loads=round(sum(s['index_load']for s in stages.values()),4),
                delivery_and_note_bytes=sum(k['visible_delivered_bytes']for _,u,k in billed if u[0]=='H'),
                saved_experiment_logs_bytes=sum(v['raw_bytes'] for v in data['period_io'].values()),
                all_distinct_work_and_grader_threads=len(seen),
                all_metered_tokens=data['costs']['total']+data['billing']['client_tests']+sum(data['billing'][k]['tokens']for k in ['first_screen','double_blind']))
    return dict(stages=stages,summary=totals,comparisons=filtered,by_date=cuts,paired_seconds=paired,
        note='Sum parallel durations excludes review and time waiting for stage acceptance. Sec net uses individual job durations, excludes queue. Repeated cold comparator per same-day pairing. Storage is file content, not RAM. No server-side FLOPs/charge inference.')
if __name__=='__main__':
    v=ledger(sys.argv[1])
    if '--write'in sys.argv:put(REPORT/('ledger_'+sys.argv[1]+'.json'),v)
    print(v['summary'],v['comparisons']['same_pass_with_text'])
