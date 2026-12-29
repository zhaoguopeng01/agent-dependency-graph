"""Historical materials only. Domain adapters do not get gold answers."""
from check51 import *
from cases5 import CONF,V3
from archive_edits import folder,read,KEYS,TEAM
import csv,re,io
from itertools import chain

BULLET='out/群通知.md'
LIST='out/排班.csv'
FIELDS=('日期','开始','结束','场地')
ID=re.compile(r'(?<![A-Za-z0-9_#])#([0-9]+)(?![A-Za-z0-9_./-])')
NEG=re.compile(r'暂停|撤销|不再|取消|不用|待核|勿|不要|并非|不去|改为|未列|待定|不在|不按|并不|非本|改期|拒绝|取消|否认|已撤')
CLOCK=re.compile(r'(?<!\d)((?:[01]?\d|2[0-3]):[0-5]\d)(?!\d)')

def roster(line):
    if not re.match(r'^\d+,',line):return []
    k,person,day,a,b,room,status=next(csv.reader([line],strict=True))
    return [(k,dict(zip(FIELDS,[day,a,b,room])),status)]

def memo(line):
    keys=ID.findall(line)
    if not keys:return []
    times=CLOCK.findall(line)
    parts={}
    when=NEG.search(line)
    if len(keys)==1 and len(times)==1 and not when:
        parts['开始']=times[0].zfill(5)
    return [(k,parts,('qualified' if when else 'mention')) for k in keys]

def extract(code):
    n=G51();case=read(V3/'cases'/(code+'.json'))
    history=read(PARENT/'archive.json')['tracks'][code]
    n.file(TEAM,case['rule'])
    epoch=0;updates=[];writes=[]
    for t,key in enumerate(KEYS):
        for name in sorted(case['intake'][t],key=lambda s:int(s.split('/')[1].split('_')[0])):
            text=case['intake'][t][name];n.file(name,text);epoch+=1
            n.publish_table(code,epoch,name,key='会务编号',fields=FIELDS,header=2,complete=True)
        if t:
            # Before opening any current agent output.
            pending=n.next_checks('复核')['object_reviews'].get(BULLET,[])
            updates.append(dict(t=t,alerts=pending,from_version=n.links51[BULLET]['version']))
        d=folder(code,key)
        for i,step in enumerate(sorted(d.glob('step*/action.json'))):
            record=read(step)
            # Only the sealed visible-file list for the actual request. No grade or future text.
            seen=history[t]['requests'][i]['seen']
            for w in record['action']['writes']:
                path=w['path']
                res=n.record_edit(path,dict(file=Path(path).name,mode='set',text=w['text']),seen=seen,scope=code,decoder=roster if path==LIST else memo)
                assert not res['explicit'] and n._body14(path)==w['text']
                entries=res['objects']
                pending=n.object_pending(path)
                assert all(n.trace_hint(path,item['object'])['needs_review'] for item in pending)
                writes.append(dict(t=t,path=path,entries=entries,pending=pending,ver=n._heads[path]['version']))
        for path in n.links51:
            assert n._body14(path)==read(d/'final.json')['work'][path]
        n=G51.restore(n.checkpoint())
    return dict(writes=writes,updates=updates)

def report(codes=CONF):
    import gold_conf
    blind={code:extract(code) for code in codes}
    old=read(PARENT/'entry.json')
    cnt=Counter(); extra=[]
    for code,run in blind.items():
        ref=gold_conf.gold(code)
        case=read(V3/'cases'/(code+'.json'))
        for step in run['writes']:
            t=step['t'];items=step['entries']
            cnt['writes']+=1
            cnt['intake_pending']+=len(step['pending'])
            truth=ref[t]
            have=[x['object'] for x in items]
            cnt.update(mentions=len(have),missing_ids=len(set(truth)-set(have)),extra_ids=len(set(have)-set(truth)),
                       repeats=len(have)-len(set(have)))
            for x in items:
                hit=x['evidence'];k=x['object'];cnt[hit['state']]+=1
                assert not x['can_authorize']
                if hit['state']=='unique':
                    number,actual=hit['rows'][0]
                    raw=case['intake'][t][hit['source']].splitlines()[number-1]
                    identity,*rest=next(csv.reader([raw],delimiter='\t'))
                    assert k==identity and actual==rest[:4] and actual==truth[k][1:5]
                    cnt['fields']+=len(x['checks']);cnt['field_mismatch']+=list(x['checks'].values()).count(False)
                    cnt['rows_with_fields']+=bool(x['checks'])
                    cnt['prose_start']+=int(step['path']==BULLET and bool(x['checks'].get('开始')))
                    cnt['roster_fields']+=int(step['path']==LIST)*len(x['checks'])
                elif hit['state']=='unlisted':
                    assert truth[k][-1]=='暂停'
                    cnt['qualified_absence']+=x['qualifier'] in ('暂停','qualified')
        for row in run['updates']:
            t=row['t'];wanted={k for k,v in ref[t].items() if v!=ref[t-1][k]}
            picks={a['object'] for a in row['alerts']}
            plain=set(old['picks'][code][t-1])
            cnt.update(due=len(wanted),stable=len(ref[t])-len(wanted),hit=len(picks&wanted),miss=len(wanted-picks),
                       extra=len(picks-wanted),id_hit=len(plain&wanted),id_extra=len(plain-wanted))
            if picks!=wanted:extra.append([code,t,sorted(picks^wanted)])
    return dict(totals=cnt,errors=extra,projects=blind)
if __name__=='__main__':
    x=report()
    print(dict(x['totals']),x['errors']);save('documents_final.json',x)
