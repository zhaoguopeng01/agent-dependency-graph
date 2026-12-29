from cases5 import *
from replay5 import State,G5,clock,lapse,replay
from score5 import digest
from unittest.mock import patch
import archive_edits, gold_conf

def uniform(code,n=None):
    native=G5.file
    active=False;raw_count=0
    def via(g,path,text,role='source',**kw):
        nonlocal active,raw_count
        if active or role!='result':
            return native(g,path,text,role,**kw)
        assert set(kw)=={'groups'}
        active=True
        try:
            g.record_result(path,text,inputs=kw['groups'])
            raw_count+=1
        finally:active=False
    # Remove the temporary call adapter after the measurement, including on failure.
    frames=list(inputs(code))
    primary=json.loads((HERE/(code+'.json')).read_bytes())['methods']['G5']['timeline']
    with patch.object(G5,'file',via):
        start=clock()
        s=State('G5')
        for t,(name,raw) in enumerate(frames[:n]):
            try:
                ch,ran,ends=s.step(code,raw)
                s=State.load('G5',s.save())
            except Exception as e:
                return dict(count=raw_count,passed=t,error=[name,type(e).__name__,str(e)]),lapse(start)
            v=primary[t]
            assert set(ran)==set(v['ran']) and s.links==v['edges']
            assert {k:digest(s.data[k]) for k in ends}==v['values']
    return dict(count=raw_count,passed=t+1,error=None),lapse(start)

def mention_predictions(code):
    c=json.loads((V3/'cases'/(code+'.json')).read_bytes())
    def by_id(batch):
        name=max(batch,key=lambda s:int(s.split('/')[1].split('_')[0]))
        table={}
        for row in list(csv.reader(io.StringIO(batch[name]),delimiter='\t'))[2:]:
            table.setdefault(row[0],[]).append(row[1:5])
        return {k:sorted(v) for k,v in table.items()}
    prior=by_id(c['intake'][0]);picks=[]
    for t,layer in enumerate(c['intake'][1:],1):
        old=archive_edits.folder(code,archive_edits.KEYS[t-1])
        body=json.loads((old/'final.json').read_bytes())['work']['out/群通知.md']
        ids=set(re.findall(r'(?<!\d)\d+(?!\d)',body))
        now=by_id(layer)
        picks.append(sorted(k for k in ids if prior.get(k,[])!=now.get(k,[])))
        prior=now
    return picks

def report():
    logs={};times={}
    for code in PKG+CONF:
        logs[code],times[code]=uniform(code)
    start=clock()
    picks={k:mention_predictions(k) for k in CONF}
    times['mention']=lapse(start)
    scores={'hit':0,'extra':0,'miss':0}
    for k in CONF:
        ref=gold_conf.gold(k)
        for j,p in enumerate(picks[k],1):
            due={s for s in ref[j] if ref[j][s]!=ref[j-1][s]}
            scores['hit']+=len(due&set(p))
            scores['extra']+=len(set(p)-due)
            scores['miss']+=len(due-set(p))
    start=clock()
    for code in CONF:archive_edits.replay(code)
    times['historical_assembly']=lapse(start)
    return dict(entry=logs,picks=picks,summary=scores),times
if __name__=='__main__':
    res,times=report()
    for dest,v in [('entry',res),('entry_cost',times)]:
        with open(dest+'.json','x') as f:json.dump(v,f,ensure_ascii=False,indent=1)
    print(res);print(times)
