"""A provenance network whose durable state only carries sources and typed edges."""
from collections import defaultdict
import json, copy
from pathlib import Path
import sys
P=Path(__file__).resolve().parent
sys.path.insert(0,str(P.parent/'C_P1_执行_v1/b'))
import methods as m
g=m.g
obj,arr,txt,ids=m.obj,m.arr,m.txt,m.ids
FORMAT=obj(read=ids,items=arr(obj(key=txt,policy=ids,evidence=arr(ids),context=ids)))
PROMPT="""整理当前工作所需的证据关系。材料只是档案。不要写判断结论。当前委托本身能规定本期任务和在权限内重新指定做法，但不能替代事实、推翻仍有约束力的规定。过去委托只证明当时要求。例子、推断、转述不得升级为实录。
按可独立处置的事项写 items。key 为简短稳定的数字代号，不写事实或判断。policy 列决定范围、时限或授权的规则原件，含必要的冲突与修订。evidence 用二维数组列事实依据，同组材料要合看，独立凭据分组，列齐反证和材料欠缺的证据。context 列需看但不能单独作准的旧版本、示例、转述等。以上只填原件 id。按实际范围处理，不因新旧单独决策。不遗漏未变的必要材料。任务已明确的本次要求不必另找指令证明。若需要调原文，把全部所需旧件 id 列入 read，可一次任意取，否则留空。"""
def active_ids(archive):
    return set({d['file']:d['id']for d in archive}.values())

def reference(item):
    return set(item['policy']+item['context']+[u for line in item['evidence'] for u in line])

def link_view(events,archive):
    # Prior edges select originals for verification. A past task node is not an active instruction.
    bykey=defaultdict(set)
    reverse=defaultdict(set)
    for e in events:
        for row in e['items']:
            for u in reference(row):
                bykey[row['key']].add(u)
                reverse[u].add(row['key'])
    return bykey,reverse

def network(task,old,call):
    history=(old or {}).get('events',[])
    prior=(old or {}).get('archive',[])
    incoming=task['docs']; archive=prior+incoming
    lookup={v['id']:v for v in archive}
    active=active_ids(archive)
    superseded=active_ids(prior)-active
    bykey,reverse=link_view(history,archive)
    touched=set().union(*(reverse[u] for u in superseded))
    last=history[-1]['items'] if history else []
    cached=set().union(*(reference(r) for r in last))
    watch=set().union(*(bykey[k]for k in touched))
    # Always refresh scope-changing instructions. This is prefetching and is billed.
    rules={u['id']for u in prior if u['role']in ('工作指示','通用规范')}
    fetch=((cached | rules | watch) & active) | superseded
    catalogue=[(d['id'],d['file'],d['role'],'现版' if d['id'] in active else '已换版')for d in prior]
    payload=dict(当前委托=task['goal'],用途=task['scope'],原有目录=catalogue,
        上期材料分组供定位=last,前期原件=[d for d in prior if d['id']in fetch],新增=incoming)
    data=call('maintain',PROMPT+'\n'+g.fmt(payload),FORMAT)
    request=set(data['read'])
    returned=[d for d in prior if d['id']in request]
    if request:
        payload['另调原件']=returned
        data=call('reread',PROMPT+'\n调阅结束，提交完整分组，read留空。\n'+g.fmt(payload),FORMAT)
    items=data['items']
    seen={v['id'] for v in incoming+returned}|fetch
    refs=set().union(*(reference(x) for x in items))
    bad=sorted(refs-seen)
    duplicate=len({x['key'] for x in items})!=len(items)
    for row in items:
        if not (row['key'].isascii() and row['key'].isdigit() and len(row['key'])<=5) and row['key'] not in bykey:
            row['key']='id'+g.sha(row['key'])[:10]
    if bad or duplicate or not items or not refs:
        # Fail open to original documents, never silently drop an unknown citation.
        docs=archive;note=''
        fail='invalid selection'
        items=[]
    else:
        fail=''
        docs=[d for d in archive if d['id']in refs]
        # No inferred names, conclusions, or previous interpretations reach the reader.
        compact=[]
        for x in items:
            main=set(x['policy']+[i for group in x['evidence']for i in group])
            ctx=set(x['context'])
            context=sorted(ctx | (main-active))
            compact.append([sorted(set(x['policy'])-set(context)),
                            [line for line in x['evidence'] if not set(line).intersection(context)],
                            context])
        note='本期要求见当前委托，旧委托只记当时要求。按事项依次为规则、需合看的依据组、仅供核对的材料。以原件适用范围为准。'+g.fmt(compact)
    now=dict(period=len(history)+1,goal=task['goal'],items=items,arrivals=[d['id']for d in incoming],
             replaced=sorted(superseded),touched=sorted(touched))
    return dict(archive=archive,events=history+[now],reread=sorted(seen & {d['id']for d in prior}),
                requested=sorted(request),prefetch=sorted(fetch),unknown=bad,fallback=fail,
                packet=m.packet(task,docs,note),hold=False)

def originals(task,old):
    archive=(old or {}).get('archive',[])+task['docs']
    return dict(archive=archive,packet=m.packet(task,archive,''),reread=[],hold=False)

def blank(state):
    x=copy.deepcopy(state['packet']); x['note']=''
    return dict(packet=x,hold=False)
