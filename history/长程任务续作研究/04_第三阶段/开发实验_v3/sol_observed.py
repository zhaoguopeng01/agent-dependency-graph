"""Exploratory audit of which source rows were in the actual core requests. Never a score."""
from sol_stats import ROOT,EARLY,D,read,put,rule,Counter,sys
from pathlib import Path
import re
def compute(rows):
    data=[];roll={}
    for r in rows:
        if not r['receipts']:continue
        c,k,a,i=r['code'],r['key'],r['arm'],r['i']
        p=ROOT/r['file'];cur=read(p);first=read(p.parent/'step001/request.json')['messages'][0]['content']
        prev=read(p.parents[1]/(a+str(i-1) if i>1 else 'I0')/'final.json')
        prevnotes=[t for fname,t in prev['work'].items() if fname.startswith('notes/') and t.strip()]
        prevout=[t for fname,t in prev['work'].items() if fname.startswith('out/') and t.strip()]
        note=any(t.strip() in first for t in prevnotes)
        handoff=all(t.strip() in first for t in prevout)
        missing=[]
        for slot,x in r['receipts'].items():
            if x['equivalent']:continue
            v=rule(c,i)[slot]
            same=rule(c,i-1)[slot]==v
            opt={}
            if c[0]=='S':
                opt.update(current_version=v,version_in_previous_notice=v in prev['work']['out/交班.md'],
                    version_in_previous_note=any(v in t for t in prevnotes))
            missing.append(dict(slot=slot,unchanged=same,**opt))
        data.append(dict(code=c,key=k,arm=a,i=i,previous_work_in_first_request=handoff,
            previous_note_exists=bool(prevnotes),previous_note_visible=note,
            fields_lacking_observable_source=missing,
            active_review=cur['review_count'],tokens=r['cost']['total'],time=r['cost']['wall'],calls=r['steps'],
            obsbytes=r['tools']['obs_bytes'],ops=r['tools']['ops'],notes_writes=r['tools']['notes_writes']))
    def agg(records):
        out={k:sum(x[k] for x in records) for k in ['previous_work_in_first_request','previous_note_exists','previous_note_visible',
          'active_review','tokens','time','calls','obsbytes','ops','notes_writes']}
        m=[t for x in records for t in x['fields_lacking_observable_source']]
        return dict(n=len(records),**out,missed_row=len(m),changed_among_missed=sum(not v['unchanged'] for v in m))
    for arm in ('B','M'):
        part=[x for x in data if x['arm']==arm]
        roll[arm]={'total':agg(part)}
        for d in ('S','T'):roll[arm][d]=agg([x for x in part if x['code'][0]==d])
        for i in range(1,4):roll[arm][str(i)]=agg([x for x in part if x['i']==i])
    return dict(summary=roll,details=data)
if __name__=='__main__':
    if sys.argv[1]=='export':
        v=compute(read(D/'handoffs.json'))
        assert len(v['details'])==72
        put(D/'prior-observations.json',v)
    else:
        from sol_stats import summarise
        v=compute(summarise(int(sys.argv[1]))[1])
    print('rounds B,M',[(a,[v['summary'][a][str(i)]['tokens'] for i in (1,2,3)]) for a in 'BM'])
    for a in 'BM':print(a,v['summary'][a]['total'])
    print([(a['code'],a['key'],[m['slot'] for m in a['fields_lacking_observable_source']]) for a in v['details'] if a['fields_lacking_observable_source']])
