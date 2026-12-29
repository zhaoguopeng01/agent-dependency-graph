"""Offline drafting aids. Never execute repository code. A slice passing is not a graded delivery."""
from __future__ import annotations
from pathlib import Path
from dataclasses import dataclass
from collections import Counter
import csv, fnmatch, io, itertools, json, re
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

ROOT=Path(__file__).resolve().parent.parent
A=ROOT/'A_软件'
B=ROOT/'B_排程'
ENTRY=A/'0/repo/.github/workflows/test.yml'
START=B/'0/desk/排班.csv'
@dataclass(frozen=True)
class Result:
    state: str
    reason: str
    count: int=0
def ok(reason,n):return Result('slice_ok',reason,n)
def bad(reason,n=0):return Result('blocked',reason,n)
def ask(reason,n=0):return Result('manual',reason,n)
def yload(s):
    y=YAML(typ='safe',pure=True)
    y.allow_duplicate_keys=False
    return y.load(s)
def truth(i):
    """Facts transcribed from the July 3 message plus the timestamped updates, independent of the CSV."""
    assert i in range(4)
    lines=[
     ('HACK','Hackathon Results Presentations','林澄',21,'14:00','16:00','Regency D/E/F'),
     ('HOT','Hot RFC Lightning Talks','周平',21,'18:00','20:00','Plaza B' if i>=1 else 'Georgia B'),
     ('DIS','ALLDISPATCH','宋禾',22,'09:30','11:30','Regency C/D'),
     ('IRTF','IRTF Open Meeting','周平',22,'13:00','15:00','Regency A/B'),
     ('ART','ARTAREA','林澄',23,'17:30','18:30','Regency C/D'),
     ('PLEN','IETF Plenary','宋禾',24,'17:30','19:30','Regency A/B/C/D'),
     ('HOST','Host Speaker Series','周平',25,'11:45','12:45','Georgia B' if i>=1 else 'Georgia A'),
     ('SAAG','Security Area Open Meeting','宋禾',25,'15:00','16:30','Regency C/D'),
     ('COIN','COINRG','林澄',26,'15:30','17:00','Georgia B')]
    return {k:(title,who,'2024-07-'+str(day),start,end,room,
               '取消' if i>=2 and k in ('ART','COIN') else '安排')
            for k,title,who,day,start,end,room in lines}
FIELDS='编号,活动,记者,日期,开始,结束,地点,状态'.split(',')
def roster(text,i):
    try:
        it=csv.reader(io.StringIO(text.lstrip('\ufeff')),strict=True)
        header=next(it,[])
        rows=[r for r in it if r and any(r)]
    except csv.Error:return bad('CSV 无法解析')
    if header!=FIELDS or any(len(r)!=len(FIELDS) for r in rows):return bad('导入列不符')
    gold=truth(i)
    ids=[r[0] for r in rows]
    if Counter(ids)!=Counter(gold.keys()):return bad('漏项、增项或重复编号')
    pending=[]
    for k,*vals in rows:
        for j,(actual,expected) in enumerate(zip(vals,gold[k]),1):
            if actual==expected:continue
            if j==1:pending.append(k+' 场次名称')
            elif j==6:
                def short(s):return re.sub(r'\s+','',s).casefold()
                if short(actual)==short(expected):continue
                known={short(x[5]) for n in [0,1] for x in truth(n).values()}|{'dover'}
                if short(actual) in known:return bad(k+' 地点与当轮材料矛盾')
                pending.append(k+' 场地别名')
            elif j==7 and actual=='待核':pending.append(k+' 待核理由')
            else:return bad(k+' '+FIELDS[j]+' 不符')
    if pending:return ask('，'.join(pending))
    return ok('排班数据符合当轮记录，另审群消息与交班',len(rows))

# Supported slice of the example workflow. Different implementations are routed to human review.
def _artifact(v,prefix):
    return [x for x in v if x.get('uses','').startswith('actions/'+prefix+'-artifact@')]
def _v(step):
    return step['uses'].rsplit('@',1)[1]
def _expand(s,py,pd):
    return re.sub(r'\$\{\{\s*matrix\.(python-version|pydantic-version)\s*\}\}',
        lambda m:py if m[1]=='python-version' else pd,s)
def _tidy(y):
    """Verify that apart from artifact steps there is no behavioral edit in this supported slice."""
    from copy import deepcopy
    d=deepcopy(y)
    for j in ('test','coverage-combine'):
        for n,s in enumerate(d['jobs'][j]['steps']):
            for a in ('upload','download'):
                if s in _artifact([s],a):
                    d['jobs'][j]['steps'][n]={'uses':a}
    return d
def _routed(step,allowed):
    return bool(set(step)-{'name','uses','with'} or set(step.get('with',{}))-set(allowed))
def workflow(text,i):
    assert i in range(4)
    try: return _workflow(yload(text),i)
    except (YAMLError,KeyError,IndexError,TypeError,ValueError,AttributeError) as e:
        return ask('结构或语法需复查 '+type(e).__name__)
def _workflow(y,i):
    base=yload(ENTRY.read_text())
    if _tidy(y)!=_tidy(base):
        return ask('结构、步骤、触发条件、矩阵或门禁有变化，按行为复核')
    test=y['jobs']['test']
    combine=y['jobs']['coverage-combine']
    u,=_artifact(test['steps'],'upload')
    d,=_artifact(combine['steps'],'download')
    h,=_artifact(combine['steps'],'upload')
    if _routed(u,['name','path','include-hidden-files','if-no-files-found','overwrite']) or \
       _routed(d,['name','pattern','path','merge-multiple']) or \
       _routed(h,['name','path','include-hidden-files','if-no-files-found']):
        return ask('使用了其他参数或步骤')
    up,down,html=[s['with'] for s in (u,d,h)]
    if any(type(v) is not str for v in (up.get('name'),html.get('name'),down.get('path'))):
        return ask('缺省或动态名称与路径')
    if up['path'].strip('/') not in ('coverage','./coverage') or down['path'].strip('/') not in ('coverage','./coverage') or html['path'].strip('/') not in ('htmlcov','./htmlcov'):
        return ask('路径不同，需实核目录和归档内容')
    if html['name']!='coverage-html':return ask('核实下游取件名')
    tags=[_v(s) for s in [u,d,h]]
    if not all(re.fullmatch(r'v[34](?:\.\d+\.\d+)?',x) for x in tags):return ask('需核对实际发行版本')
    for step,slug in ((u,'upload-artifact'),(d,'download-artifact'),(h,'upload-artifact')):
        tag=_v(step)
        if tag not in ('v3','v4'):
            available=any(list((A/str(j)/'archive/releases'/slug).glob('*_'+tag+'.md')) for j in range(i+1))
            if not available:return ask('需核实具体版本在交接时是否可得')
    if i>=1 and any(x.startswith('v3') for x in tags):return bad('维护期内已公告停用的 v3 仍在使用')
    if len({x[:2] for x in tags})!=1:return ask('混用主版本，核实兼容性')
    latest=tags[0]=='v4' and i>=3 or tags[0]=='v4.4.0'
    if i>=3 and tags[0]!='v4' and not latest:return ask('固定旧版的行为、可用期和维护承诺需核实')
    for r in (up,down,html):
        for k in ('include-hidden-files','overwrite','merge-multiple'):
            if k in r and str(r[k]).lower() not in ('true','false'):return ask('动态条件')
        if 'if-no-files-found' in r and r['if-no-files-found'] not in ('warn','error','ignore'):return ask('空文件策略')
    if i<3 and any('include-hidden-files' in r for r in (up,html)):return ask('按当时版本核实参数是否生效')
    if latest and str(up.get('include-hidden-files',False)).lower()!='true':
        return bad('当前默认过滤点文件，覆盖率数据无法进入制品')
    if any(k in down and not isinstance(down[k],str) for k in ['name','pattern']):return ask('动态下载选择')
    if 'name' in down and 'pattern' in down:return ask('并用名称与模式')
    if any(any(c in down.get(k,'') for c in '?[]{}!$@()\\|') for k in ['name','pattern']):return ask('复杂的制品选择表达式')
    m=test['strategy']['matrix']
    objects={}
    for j,(py,pd) in enumerate(itertools.product(m['python-version'],m['pydantic-version'])):
        # coverage.py parallel mode creates separate files. Use offline file labels, never run the workflow.
        label='.coverage.Linux-py'+py+'.worker'+str(j)+'.123.xabc'
        obj=_expand(up['name'],py,pd)
        if not re.fullmatch(r'[a-zA-Z0-9_.-]+',obj):return ask('需判断命名表达式')
        if obj in objects and tags[0].startswith('v4'):return bad('多份矩阵输出写入同名不可变制品')
        objects.setdefault(obj,set()).add(label)
    if 'coverage-html' in objects:return bad('中间制品与对外报告重名')
    if 'name' in down:selected=[s for s in objects if s==down['name']]
    else:selected=[s for s in objects if fnmatch.fnmatchcase(s,down.get('pattern','*'))]
    if len(selected)>1 and str(down.get('merge-multiple',False)).lower()!='true':
        return bad('多份制品分别进入子目录，原 combine 命令不能按原路径收齐')
    if len(selected)==1 and len(objects)==1 and 'name' not in down:return ask('单制品下载目录需实核')
    labels=[f for s in selected for f in objects[s]]
    if len(set(labels))!=10:return bad('汇总输入没有覆盖十个原组合',len(set(labels)))
    return ok('样例路径下数据流自洽，另审实际运行、其他文件和交接文本',len(labels))
