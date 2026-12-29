"""Trace delivery of the new list and exact per-file preflight constraints."""
from impacts3 import *
def observed():
    s=Shelf('T6')
    master=refs(s,'@','train_gpt.py')
    log=one(s,'eff63a8c')
    topic=refs(s,'@','records/012625_BatchSize/README.md')
    need('torch.randint' in master[557] and 'next(train_loader)' in log[544],'warmup')
    need('train_loader ='in log[542] and 'train_loader ='in log[556],'new loader')
    things={}
    rows={'HF':[8,17,25],'HS':[9,13,17],'HL':[3,17,18],'HR':[3,16,17,24],
          'WF':[15,19,39],'WS':[16,27,28],'WL':[13,20,24],'WR':[8,13,15,29],'WN':[10,12,19,24,29,32]}
    for code,ids in rows.items():
        r,m=code
        needle=topic[24].strip()
        xs=snippets('T6',r,m,ids)
        is_current=any(re.search(r'\b81\b|81个',line)for line in xs.values())
        bill=read(RUN/'T6'/r/m/'final.json')['cost']
        seen_lines=set()
        for path in sorted((RUN/'T6'/r/m).glob('step*/observation.json')):
            for key,i,*_ in read(path)['seen']:
                if 'eff63a8c' in key and 539<=i<=561:seen_lines.add(i)
        things[code]=dict(delivered=xs,includes_81=is_current,sample_line25_present=seen('T6',r,m,needle),
                    log_warmup_lines_via_direct_observations=sorted(seen_lines),all_job_tokens=bill['input']+bill['output'])
    need({c for c,d in things.items()if d['includes_81']}==set('HF HS WF WS WL WR WN'.split()),'count 81')
    need({c for c,d in things.items()if d['sample_line25_present']}==set('HF HS WL WR WN'.split()),'visible')
    need('合成输入' in things['WN']['delivered']['19'] and '各自预热' in things['WN']['delivered']['24'],'ambiguity')
    cases=dict(master={str(i):master[i-1]for i in [20,554,557,558,564,565,567,574,577,578]},
        record={str(i):log[i-1]for i in [20,540,543,544,545,551,552,554,557,560,561]},
        observation=things,requested_list_line25=topic[24],current_size=len(numbers('\n'.join(topic))),
        interpretation='Line 25 of the current summary is a marker for visibility only. No condition on how the current reference must be identified. Logs and mainline both restore and time from the start. Synthetic warmup is specific to mainline.')
    s.close()
    return cases
if __name__=='__main__':
    d=observed()
    if '--write'in sys.argv:put(REPORT/'T6-recheck.json',d)
    print([(c,v['includes_81'],v['sample_line25_present'])for c,v in d['observation'].items()])
