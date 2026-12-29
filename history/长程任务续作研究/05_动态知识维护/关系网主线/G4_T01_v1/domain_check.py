"""Local checks of the T01 adapters. Reads no score files or post-handoff responses."""
import csv, hashlib, io, json
from pathlib import Path
from domain import build, ROSTER, NOTICE, FIELDS, STATS, WHEN, ROOT, initial

TOP=ROOT.parents[2]/'04_第三阶段/开发实验_v3'


def encoded(view):
    return json.dumps(view,ensure_ascii=False,separators=(',',':')).encode()


def data():
    work=json.loads((TOP/'runs/G/T01/I0/final.json').read_bytes())['work']
    case=json.loads((TOP/'cases/T01.json').read_bytes())
    docs={p:s for wave in case['intake'][:2] for p,s in wave.items()}
    assert len(docs)==8
    return work,docs


def equal(work,docs):
    items={m:build(m,work,docs) for m in ('AB','I+','K','ABC')}
    assert len({encoded(r[0]) for r in items.values()})==1
    assert items['AB'][1]==items['I+'][1]==items['ABC'][1]
    net=items['AB'][2]
    assert net.links_at(len(docs))==dict(net.links)
    assert len(net.trace)==len(docs)
    for (uid,field),sinks in net.links.items():
        assert field in FIELDS
        for sink in sinks:
            assert net.get(sink)==net.get((uid,field))
            path,line=sink[0].rsplit('/L',1)
            text=work[ROSTER if path=='原稿/排班' else NOTICE].splitlines()[int(line)-1]
            assert uid in text
    return items


def probes():
    work={ROSTER:'选题号,记者,日期,开始,结束,地点,派单\n'
               '1,甲,2025-01-01,10:00,11:00,R,安排\n'
               '2,甲,2025-01-01,11:00,12:00,S,安排\n',
          NOTICE:'甲\n#1 10:00 R\n#2 11:00 S'}
    seq={}
    for i,(times,expect) in enumerate([
            (['1 10:00 11:00 R','2 11:00 12:00 S'],['安排','安排']),
            (['1 10:00 11:00 R','2 10:30 12:00 S'],['待核','待核']),
            (['1 10:00 11:00 R','1 10:30 11:30 S'],['待核','暂停']),
            ([],['暂停','暂停']),
            (['1 14:00 15:00 S','2 11:00 12:00 S'],['安排','安排'])],1):
        text=f'第{i}次收件\n会务编号\t日期\t开始\t结束\t场地\t标题\n'
        for row in times:
            uid,start,end,room=row.split()
            text+='\t'.join((uid,'2025-01-01',start,end,room,'例'))+'\n'
        seq['agenda/%03d_2024-01-01.tsv'%i]=text
        values=equal(work,seq)['AB'][0]['选题']
        assert [v['现值']['派单'] for v in values.values()]==expect
        if i==4:
            assert values['1']['现值']['地点']=='R'
            assert values['2']['现值']['开始']=='10:30'
        if i==5:
            assert values['1']['现值']['地点']=='S'
    # Test namespaced foreign relations on controlled material only.
    seen=[]
    def start(net): net.link(('总计','安排'),('probe','field'))
    def end(net,i):
        if net.children(('总计','安排')):
            seen.append(i)
    joined=build('ABC',work,seq,start,end)
    assert seen==[1,2,5] and joined[0]==build('AB',work,seq)[0]


def run():
    work,raw=data()
    original=hashlib.sha256(encoded([work,raw])).hexdigest()
    prior={}
    history=[]
    for i in range(1,len(raw)+1):
        docs=dict(list(sorted(raw.items()))[:i])
        items=equal(work,docs)
        view,trace,net=items['AB']
        key=list(docs)[-1]
        # Independently check the row references and whether a "missing" row
        # truly is absent from every line of the released full schedule.
        one=list(csv.reader(io.StringIO(docs[key]), delimiter='\t'))
        for uid,v in view['选题'].items():
            occ=[(n,r) for n,r in enumerate(one,1) if r and r[0]==uid]
            rec=v['现值']
            if len(occ)==1:
                line,row=occ[0]
                prior[uid]=(f'{key}:L{line}',row[1:5])
            last,vals=prior[uid]
            assert [rec[k] for k in WHEN]==vals and v['依据']['时地']==[last]
            assert rec['派单']==('安排' if occ else '暂停')
            assert v['依据']['派单']==([last] if occ else [key+':整版未列'])
        actual=sum(1 for row in view['选题'].values() if row['现值']['派单']=='安排')
        assert net.get(('总计','安排'))==actual
        history.append([i,len(trace[-1]['changes']),sum(len(q[3]) for q in trace[-1]['changes']),actual])
    assert hashlib.sha256(encoded([work,raw])).hexdigest()==original
    assert build('K',work,dict(reversed(list(raw.items()))))[0]==view
    probes()
    return dict(view_bytes=len(encoded(view)),sha256=hashlib.sha256(encoded(view)).hexdigest(),
                downstream=sum(map(len,net.links.values())),totals=view['总计'],
                recalculated=[d['read'] for d in items['K'][1]],seq_change_sinks_active=history,
                probes='touching, overlap, duplicate, absent, restore, callback')

if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False,indent=2))
