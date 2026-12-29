"""An archival adjacency is not an authorization. A view over the same AB log."""
from blind import *
from collections import defaultdict
from time import process_time
from statistics import median

class Current:
    def __init__(self):
        self.rows={};self.index=defaultdict(dict);self.end=0
    def append(self,event):
        assert event['time']==1+self.end//2
        for p in event['patch']:
            k=tuple(p['key']);before=self.rows.get(k);after=p['after']
            assert before==p['before']
            self.rows[k]=after
            if k[0]!='condition':continue
            if before:
                for s in before['sources']:
                    self.index[s].pop(k[1],None)
            if after['scope']=='历史未复核':continue
            claim=after['value']
            assert after['status']==('revoked' if claim['状态']=='已驳回' else 'pending')
            assert after['scope']==claim['适用范围']
            assert sorted({v['id'] for v in claim['依据']})==after['sources']
            for z in claim['依据']:
                label=z['id']
                src=self.rows[('source',label)]['value']
                assert src[z['start']:z['end']]==z['quote']
                self.index[label][k[1]]=claim
        self.end+=1
    def lookup(self,source,active_only=True):
        return [dict(condition=name,scope=v['适用范围'],state=v['状态'],value=v['仅指此条件'],
                     spans=sorted((e['start'],e['end']) for e in v['依据'] if e['id']==source),authority=False)
                for name,v in sorted(self.index.get(source,{}).items()) if not active_only or v['状态']=='本期适用']

def direct(r):
    """Rebuild from raw proposals rather than trace or delivered list."""
    x=r['visible']
    docs={a['id']:a['text'] for a in x['截至当前的原件']}
    docs.update(RULE=x['共同委托'],TASK=x['当前任务'])
    raw=r['answer']['items']
    out=defaultdict(list)
    keys=Counter(z['key'] for z in raw)
    for c in raw:
        name=c['key']
        if keys[name]>1 or not c['evidence'] or not all(c[i].strip() for i in ['key','scope','claim']):continue
        refs=defaultdict(list)
        for e in c['evidence']:
            s,q=e['source'],e['quote']
            if not q.strip() or s not in docs or q not in docs[s]:break
            a=docs[s].index(q)
            refs['TASK.'+str(r['t']) if s=='TASK' else s].append((a,a+len(q)))
        else:
            for s,at in refs.items():
                out[s].append(dict(condition=name,scope=c['scope'],state=c['state'],value=c['claim'],
                                spans=sorted(at),authority=False))
    return {s:sorted(v,key=lambda x:x['condition']) for s,v in out.items()}

def sample(k):
    loc=ROOT/'bounded' if k==9 else spot(k,'G')
    if k!=9 and gate(k).with_name('stop.json').exists():loc=gate(k).with_name('bounded')
    return read(loc/'receipt.json')
def test(k):
    r=sample(k)
    net=Network(r['id'],'AB');net.trace=r['trace']
    now=Current()
    for t in range(1,r['t']+1):
        s=sample(stepnum(r['id'],t))
        assert s['trace']==net.trace[:2*t]
        for e in s['trace'][-2:]:now.append(e)
        expected=direct(s)
        full={(p[1],c[1]) for p,v in net.links_at(2*t).items() if p[0]=='source' for c in v if c[0]=='condition'}
        active=set();reviewed=set();labels=set()
        for label in expected.keys() | {p[0] for p in full} | now.index.keys():
            q=now.lookup(label,False);positive=now.lookup(label)
            assert q==expected.get(label,[])
            assert positive==[a for a in q if a['state']=='本期适用']
            active.update((label,z['condition']) for z in positive)
            reviewed.update((label,z['condition']) for z in q)
            labels.update(z['condition'] for z in q)
        assert active<=reviewed<=full
        assert labels=={z['事项'] for z in s['packet']['本期候选']}
        omitted={k[1] for k,a in now.rows.items() if k[0]=='condition' and a['scope']=='历史未复核'}
        assert omitted==set(s['meta']['unreviewed'])
        assert not labels.intersection(omitted)
    return dict(at=r['t'],archive=len(full),reviewed=len(reviewed),positive=len(active),omissions=sorted(omitted),
            replaced=sorted([list(p) for p in full-reviewed if p[1] in labels]),
            unchecked=sorted([list(p) for p in full-reviewed if p[1] not in labels]),direct_diff=0)

def capture(keys):
    return {('compact-' if gate(k).with_name('stop.json').exists() else '')+str(k):test(k) for k in keys}
def bench():
    rows=[sample(i) for i in range(1,16) if not gate(i).with_name('stop.json').exists()]
    def current():
        for r in rows:
            s=Current()
            for e in r['trace']:s.append(e)
            for name in s.index:s.lookup(name,False)
    def comparison():
        for r in rows:direct(r)
    def timing(f):
        times=[]
        for i in range(21):
            t=process_time()
            for j in range(20):f()
            times.append((process_time()-t)*1000/20)
        return median(times)
    return dict(replay_ms=timing(current),direct_ms=timing(comparison),n=len(rows),cycles=20,reps=21)
if __name__=='__main__':
    keys=list(map(int,sys.argv[1:])) or list(range(1,16))
    x=capture(keys)
    for k,v in x.items():print(k,v['archive'],v['reviewed'],v['positive'],len(v['replaced']),len(v['unchecked']))
    if not sys.argv[1:]:
        put(ROOT/'current.json',x)
        costs=bench();put(ROOT/'local_time.json',costs);print(costs)
