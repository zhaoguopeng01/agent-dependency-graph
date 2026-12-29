"""G3.3-U, T01 adaptation. Receives only the visible prefix. No provider or scoring calls."""
from copy import deepcopy
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
from types import FunctionType, MappingProxyType

ROOT = Path(__file__).resolve().parents[2]
PINS = {
    'C_P1c_执行_v1/g3.py': 'ef4c1655e6839a44390a421a6d328998a3e4286c5ca45f69e5af5d141ca9cf70',
    'C_P1_执行_v1/b/methods.py': '9a6b6b3691d4d1bb9c399dbfdeeaac0df08e2dfc7c83e8d24db3394abee2e06f',
    'C_P2_Django_feedback_v2/feedback_run.py': '82d4c09aeab875e7fbae5ecf2c4067cfefed4aa3f2ada753d4e3d9843ccc4e28',
    'C_P2_Django_identity_v1/equivalence.py': '8e3e61de1394bcf2e2a0c34d2edaf01ea0f14ce9b3c2cb859f5574b85479e549',
}
for name, pin in PINS.items():
    if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != pin:
        raise ValueError('G3 source drift: '+name)
_path, _cache = sys.path[:], os.getenv('TIKTOKEN_CACHE_DIR')
try:
    sys.path[:0] = [str(ROOT/k) for k in ('C_P1c_执行_v1', 'C_P2_Django_feedback_v2', 'C_P2_Django_identity_v1')]
    import g3
    import feedback_run as fb
    import equivalence as eq
    assert all(Path(mod.__file__).resolve() == ROOT / key for mod,key in
               zip((g3,g3.m,fb,eq),PINS,strict=True))
finally:
    sys.path[:] = _path
    if _cache is None:
        os.environ.pop('TIKTOKEN_CACHE_DIR',None)
    else:
        os.environ['TIKTOKEN_CACHE_DIR'] = _cache


def _controller(count):
    # Bind the common counter to the original frozen code without altering the old module.
    env = dict(vars(fb),count=count)
    for key in ('cost','measure','aid','offer'):
        f = getattr(fb,key)
        env[key] = FunctionType(f.__code__,env,key)
    return env


def project(rule,tsves):
    """One document per edition, no joins between editions, no hand-labelled changed rows."""
    topics = re.findall(r'^(\d+)\s',rule,re.M)
    if not topics or len(set(topics)) != len(topics) or len(tsves)!=8:
        raise ValueError('T01 topic list or cutoff')
    docs, hashes = [], {}
    for n,(filename,raw) in enumerate(sorted(tsves.items()),1):
        if not filename.startswith(f'agenda/{n:03d}_') or not raw.startswith(f'第{n}次收件'):
            raise ValueError('not the first natural handover')
        rows = list(csv.reader(io.StringIO(raw),delimiter='\t'))
        if rows[1] != ['会务编号','日期','开始','结束','场地','标题'] or any(len(r)!=6 for r in rows[2:]):
            raise ValueError('TSV layout changed')
        lines = raw.splitlines()
        if len(lines)!=len(rows):
            raise ValueError('multiline fields need a separate locator')
        hits = [(i,r[0]) for i,r in enumerate(rows[2:],3) if r[0] in topics]
        absent = [u for u in topics if all(x!=u for _,x in hits)]
        meta = f'按原选题号筛选，整版共 {len(rows)-2} 条。该版未见的委托编号：'+('、'.join(absent) or '无')
        body = '\n'.join([lines[0],meta,'原行\t'+lines[1]]+[f'{i}\t{lines[i-1]}' for i,_ in hits])
        hashes[filename] = hashlib.sha256(raw.encode()).hexdigest()
        docs.append(dict(id=f'D{n:03d}',file=filename,role='按选题号完整摘录',text=body))
    return docs, hashes


def build(rule,goal,work,tsves,ask,count):
    ctrl = _controller(count)
    docs, hashes = project(rule,tsves)
    # These are extracts, never full-document aliases, including between identical editions.
    index = eq.Index(MappingProxyType({d['id']:eq.stamp(d) for d in docs}),
                     MappingProxyType({}),MappingProxyType({}))
    base = docs[0]['id']
    init = dict(period=1,goal='接管首版工作稿',items=[
        dict(key='0',policy=[],evidence=[[base]],context=[])],arrivals=[base],replaced=[],touched=[])
    prior = dict(archive=docs[:1],events=[init])
    task = dict(goal=rule+'\n'+goal,scope='内部',docs=docs[1:])
    description = ('你是上一班的资料交接员。只交材料分组，程序附上所选原件摘录，不写成稿。'
        '日程按收件序号生效，目录的现版只标该路径的文件存在，不代表旧安排现在有效。'
        '每个 D 编号对应一版按委托选题号筛出的全部原行，含整版未见项；只按材料 id 选件。'
        '同事另有委托、原工作稿和八版完整日程的查档权限。过往稿件只供核对，不替代原始事实。'
        '工作稿如下。\n'+g3.g.fmt(work)+'\n')
    meter = {d['id']:count(d) for d in docs}
    steps=[]
    def invoke(part,prompt,schema):
        raw=ask(part,prompt,schema)
        steps.append(dict(part=part,prompt_tokens=count(prompt),raw=deepcopy(raw)))
        return raw

    def select(part,prompt,schema):
        payload=json.loads(prompt.splitlines()[-1])
        present=payload['前期原件']+payload['新增']+payload.get('另调原件',[])
        seen={x['id']:x for x in present}
        assert payload['前期原件']==prior['archive'] and payload['新增']==docs[1:]
        index.visible(list(seen.values()))
        full=ctrl['aid'](part,description+prompt,meter,ask.spent)
        choice=invoke(part,full,schema)
        if part=='maintain' and choice['read']:
            return choice
        return checked(choice,list(seen.values()))

    def checked(choice,visible):
        try:
            clean,info=index.resolve(choice,visible)
        except ValueError as exc:
            items=choice['items']
            if items and len(set(x['key'] for x in items))==len(items):raise
            clean,info=choice,dict(may_compile=False,error=str(exc))
        assert clean==choice
        steps[-1]['check']=info
        return clean

    st=g3.network(task,prior,select)
    initial=ctrl['measure'](st['packet'])
    issue=''
    if initial['remaining']<0:
        before=deepcopy(steps)
        retry=invoke('reselect',ctrl['offer']('G3',task,st,before[-1]['raw'],meter,ask.spent),g3.FORMAT)
        if retry['read']:
            issue='invalid_reselect'
        else:
            clean=checked(retry,docs)
            sequence=iter(before)
            def replay(part,prompt,schema):
                original=next(sequence)
                assert part==original['part']
                return deepcopy(clean if original is before[-1] else original['raw'])
            st=g3.network(task,prior,replay)
            assert next(sequence,None) is None
    assert st['prefetch']==[base] and st['archive']==docs and st['events'][0]==init
    packet={k:st['packet'][k] for k in ('note','docs')}
    final=ctrl['measure'](st['packet'])
    index.visible(packet['docs'])
    assert count(packet)==final['tokens']
    if not issue and final['remaining']<0:issue='over_packet'
    if ask.spent>fb.BUD:issue='budget'
    return packet,dict(state=st,input_sha256=hashes,reselect=initial['remaining']<0,issue=issue,
                       packet_tokens=count(packet),steps=steps,initial=initial,final=final,
                       inherited='one I0 topic-filtered document reference',pins=PINS)
