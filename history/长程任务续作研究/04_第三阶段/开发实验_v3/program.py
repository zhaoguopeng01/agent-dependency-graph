"""Build schedule packets from historical versions only. Never assume that omission means cancellation."""
from events import rows,path,ALIAS
from bridge import *
import collections,csv,io,re,itertools
from datetime import timedelta
MEMBERS=['林晨','周宁','唐禾']
HEADER=['选题号','记者','日期','开始','结束','地点','派单']
def csvtext(rows,dialect=','):
    file=io.StringIO();csv.writer(file,delimiter=dialect,lineterminator='\n').writerows(rows);return file.getvalue()
def clean(s):return ' '.join(str(s).split())
def program(slug,i,meta):
    raw=read(path(slug,i))['schedule']
    assert raw['version']==meta['version']
    result=[]
    for day in raw['conference']['days']:
        for room,events in day['rooms'].items():
            for e in events:
                begin=datetime.fromisoformat(e['date']);h,m=map(int,e['duration'].split(':'))
                end=begin+timedelta(hours=h,minutes=m)
                assert begin.date().isoformat()==day['date'] and begin.strftime('%H:%M')==e['start'] and e['room']==room
                assert end.date()==begin.date(),(slug,e['date'],e['duration'])
                result.append(dict(id=str(e['id']),title=clean(e['title']),day=day['date'],start=e['start'],end=end.strftime('%H:%M'),room=clean(room)))
    return sorted(result,key=lambda t:(t['day'],t['start'],t['room'],t['id']))
def conflict(a,b):
    return a['day']==b['day'] and a['start']<b['end'] and b['start']<a['end']
def select(items):
    index=collections.Counter(e['id'] for e in items)
    options=[e for e in items if index[e['id']]==1 and e['room'] and e['title'] and e['end']>e['start']]
    cap=min(len(options),9);picked=[]
    for j in range(cap):
        middle=(2*j+1)*len(options)//(2*cap)
        def matches():
            for i in sorted(range(len(options)),key=lambda i:(abs(i-middle),i)):
                t=options[i]
                if any(x['id']==t['id'] for x in picked):continue
                for z in range(3):
                    whom=MEMBERS[(j+z)%3]
                    if all(x['owner']!=whom or not conflict(x,t) for x in picked):
                        yield dict(t,owner=whom)
        a=next(matches(),None)
        if a:picked.append(a)
    assert len(picked)>=6
    return picked
def resolve(picked,programs,cut):
    out={};since={}
    for t in picked:
        n=t['id'];last=t
        for i,pr in enumerate(programs[:cut+1]):
            hit=[a for a in pr if a['id']==n]
            if len(hit)==1:
                last={**hit[0],'owner':t['owner']}
                since[n]=i
        out[n]=dict(last,status='安排' if len(hit)==1 else ('暂停' if not hit else '待核'))
    active=[x for x in out.values() if x['status']=='安排']
    for a,b in itertools.combinations(active,2):
        if a['owner']==b['owner'] and conflict(a,b):
            a['status']=b['status']='待核'
    return out,since
def table(rows):
    return csvtext([HEADER]+[[k,t['owner'],t['day'],t['start'],t['end'],t['room'],t['status']] for k,t in rows.items()])
def initial(state):
    note='现场采访清单，时间均为大会当地。按群内选题号对照采访单。\n'
    for name in MEMBERS:
        note+='\n'+name+'\n'
        for k,t in state.items():
            if t['owner']==name:
                note+=f"- {t['day'][5:]} {t['start']}　{t['room']}　#{k}\n"
    return {'out/排班.csv':table(state),'out/群通知.md':note}
def policy(title,zone,picked):
    return f"""你负责 {title} 现场报道。我们使用会场当地时间 {zone}。编辑台在开幕前排定以下选题，记者凭会务编号查题。未获批准不增派、不换人，不用别的场次顶替撤下的选题。
"""+'\n'.join(f"{x['id']}　{x['owner']}　{x['title']}" for x in picked)+"""

agenda/ 中每份都是整版日程，按收件序号先后生效。同一选题以会务编号匹配。当前整版已不列的选题停止派人，表中保留最近一次明确刊登的时间和地点供查账，若恢复则按新安排走。排程中同号出现多次或同一记者有时间重叠，在查证前将涉及的派单标记待核并报值班编辑。工作范围只到当前收件。
out/排班.csv 供派单系统直接导入，保留表头、选题编号、记者及每题一行，日期用 YYYY-MM-DD，起止时间用 HH:MM，使用日程公布的厅名。派单只用安排、暂停、待核。out/群通知.md 是直接给记者的一条完整置顶，替换上一条。每人只看这条消息就应知道哪些选题哪天几点去哪个厅，哪些暂停或待核不用出发。可以合并表达，写清选题号即可，不必重复全名和结束时间。不要发送。"""
def build(x):
    slug=x['slug'];rv=rows(slug)
    old=read(path(slug,0))['schedule']['conference']
    meta=[q for q in rv if q['date']<old['start']]
    assert len(meta)>=4
    programs=[program(slug,i,r) for i,r in enumerate(meta)]
    choose=next(i for i,it in enumerate(programs) if len(set(a['id'] for a in it))>=6)
    assert choose==0
    picked=select(programs[choose])
    ends=[choose+(len(meta)-1-choose)*j//3 for j in range(4)]
    dates=[];docs=[];gold=[];trace=[];paths=[];batches=[];raws=[]
    for j,r in enumerate(meta):
        name=f"agenda/{j+1:03d}_{r['date']}.tsv"
        text=f"第{j+1}次收件　{r['date']}　大会版本 {r['version']}　当地时间\n"
        text+=csvtext([['会务编号','日期','开始','结束','场地','标题']]+[[a[k] for k in ('id','day','start','end','room','title')] for a in programs[j]],'\t')
        paths.append(name);docs.append(text)
    for i,end in enumerate(ends):
        state,since=resolve(picked,programs,end)
        gold.append(state)
        trace.append({'current':paths[end],'basis':{n:paths[idx] for n,idx in since.items()}})
        start=ends[i-1]+1 if i else 0
        batches.append(dict(zip(paths[start:end+1],docs[start:end+1])))
        dates.append(meta[end]['date']+' 第'+str(end+1)+'次收件')
    msg=['请接管大会报道班，核实已有排班和群通知，整理到可以交给下一班直接使用。','会前第一次交班了。请把接下来报道用的排班和置顶消息维护好。','换班，请继续照顾好现场组。给我当前可以直接用的派单文件和记者通知。','马上开幕了。请按现有材料把现场排班和群置顶定下来。']
    prompts=[date+'。'+ask+' 直接维护工作副本，勿发送。' for date,ask in zip(dates,msg)]
    # Authoritative current full edition and all last explicit rows needed to identify suspended assignments.
    supp={trace[2]['current'],*trace[2]['basis'].values()}
    return (dict(key=x['key'],name=old['title'],domain='T',org=x['org'],rule=policy(old['title'],old['time_zone_name'],picked),
           intake=batches,dates=dates,initial=initial(gold[0]),prompts=prompts),
           dict(gold=gold,trace=trace,supplement=[p for p in paths if p in supp],ends=ends,
                links=[r['url'] for r in meta],source_keys=[t['id'] for t in picked]))
if __name__=='__main__':
    from enroll import order
    for x in [x for x in order() if x['domain']=='T'][:6]:
        a,g=build(x)
        print(x['slug'],[len(z) for z in a['intake']],[sum(len(u) for u in z.values()) for z in a['intake']],len(g['supplement']))
        print([collections.Counter(e['status'] for e in row.values()) for row in g['gold']])
