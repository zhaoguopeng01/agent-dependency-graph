"""Exploratory post-score process checks. Do not use cycle marks to change the frozen endpoint."""
from bridge import *
from collections import Counter
def repeats(labels):
    # Exact periodic return pattern of operation list, status, working files, attachment cursor.
    out=[]
    for start in range(len(labels)):
        for period in range(1,(len(labels)-start)//3+1):
            pattern=labels[start:start+period]
            if None in pattern:break
            if len(set(pattern))==1 and period>1:continue
            times=1
            while labels[start+times*period:start+(times+1)*period]==pattern:times+=1
            if times>=3:
                out.append(dict(start=start+1,end=start+period*times,period=period,cycles=times,size=period*times))
    # Take only the longest maximal run. Never sum overlapping cycles as independent wasted actions.
    return max(out,key=lambda z:(z['size'],-z['period'],-z['start'])) if out else None
def detail(model,code,key):
    d=ROOT/'runs'/model/code/key;v=read(d/'final.json')
    old=v['start']['work_hash'];seq=[];h=[];dups=0
    seen=set();costs=[];visible=[];physical=[];read_only=0;invalid=0
    rawbytes=0;duplicatebytes=0;start=None
    for j in range(1,v['steps']+1):
        p=d/f'step{j:03d}';u=read(p/'usage.json');a=read(p/'action.json');op=a['action']
        q=read(p/'request.json')['messages'][0]['content']
        repeated=bool(a['work_hash']==old and not a['invalid'] and op['ops'] and not op['writes'])
        label=sha(fmt([op['ops'],op['status'],old,a['sent']])) if repeated else None
        seq.append(label)
        read_only+=int(repeated);invalid+=int(a['invalid'])
        if op['writes'] and start==None:start=j
        prev=sha(a['observation']);l=len(a['observation'].encode())
        if repeated:
            rawbytes+=l
            if prev in seen and l>0:dups+=1;duplicatebytes+=l
            seen.add(prev)
        h.append(prev)
        costs.append([u['input']+u['output'],u['wall']])
        visible.append(a['visible_steps']);physical.append(len(q.encode()))
        old=a['work_hash']
    run=repeats(seq)
    if run:
        after=run['start']-1+run['period']
        run['repeated_tokens']=sum(x[0] for x in costs[after:run['end']])
        run['repeated_wall']=sum(x[1] for x in costs[after:run['end']])
        run['identical_observations']=sum(h[j]==h[j-run['period']] for j in range(after,run['end']))
        run['visible_last_time']=sum(j+1-run['period'] in visible[j] for j in range(after,run['end']))
    return dict(model=model,code=code,key=key,steps=len(seq),status=v['status'],bad=invalid,read_rounds=read_only,identical_observations=dups,
         same_result_bytes=duplicatebytes,observed_result_bytes=rawbytes,first_write=start,peak_bytes=max(physical),cycle=run)
def summary(records):
    def group(v):
        passes=[d for d in v if d['cycle']]
        return dict(n=len(v),with_cycle=len(passes),median_longest=sorted([d['cycle']['size'] for d in passes])[(len(passes)-1)//2] if passes else 0,
            cycle_stop=sum(d['status']!='done' for d in passes),loop_one=sum(d['cycle']['period']==1 for d in passes),
            loop_multi=sum(d['cycle']['period']>1 for d in passes),no_write=sum(not d['first_write'] for d in v),
            malformed=sum(d['bad']>0 for d in v),malformed_stop=sum(d['bad']>0 and d['status']!='done' for d in v),
            clean_stop=sum(not d['bad'] and d['status']!='done' for d in v),
            repeated_seconds=sum(d['cycle']['repeated_wall'] for d in passes),
            repeated_tokens=sum(d['cycle']['repeated_tokens'] for d in passes))
    return {m:{k:group([r for r in records if r['model']==m and r['key'][:-1] in a]) for k,a in
        [('all',set(r['key'][:-1] for r in records)),('primary',set('FBMR')),('free',{'F'}),('ordinary',{'B'}),('proposed',{'M'}),('whole',{'R'})]} for m in 'QG'}
def test():
    assert repeats([])==None and repeats(['X',None]*3)==None and repeats(['a','a','a'])['size']==3
    assert repeats(list('a12121212cc'))==dict(start=2,end=9,period=2,cycles=4,size=8)
    assert repeats(list('abeabeabeabc'))==dict(start=1,end=9,period=3,cycles=3,size=9)
    assert repeats(list('oooooo'))['period']==1 and not repeats(['u','v']*2)
    print('periodicity fixtures checked')
if __name__=='__main__':
    test()
    if 'analysis' in sys.argv:
        from release import all_valid
        all_valid()
        rows=[detail(z['model'],z['code'],z['key']) for z in read(ROOT/'findings/delivery-records.json')]
        put(ROOT/'findings/cycles.json',rows)
        put(ROOT/'findings/cycle-tally.json',summary(rows))
