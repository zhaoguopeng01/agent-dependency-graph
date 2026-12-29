"""Executable facts are compared independently of author, treatment and input trace. Unclear alternatives are reviewed."""
from bridge import *
import csv,io,re,copy
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
class Duplicate(Exception):pass
def objpairs(pairs):
    if len(dict(pairs))!=len(pairs):raise Duplicate()
    return dict(pairs)
def table(g):
    return {k:[r[a] for a in ('owner','day','start','end','room','status')] for k,r in g.items()}
def room(s):return re.sub(r'\s+','',s).casefold()
def brief(z,c):return z.get('out/交班.md' if c[0]=='S' else 'out/群通知.md','')
def cmp_software(work,a,g):
    errors=[];pending=[];values={};name=a['name'];npm=a['key'].startswith('npm/')
    for k,v in g.items():
        p=f'out/{k}/'+('package.json' if npm else 'requirements.txt')
        raw=work.get(p,'')
        if not raw.strip():
            errors.append(k+' 缺少配置');continue
        if npm:
            try:
                doc=json.loads(raw,object_pairs_hook=objpairs)
                old=json.loads(a['initial'][p])
                t=doc['devDependencies'][name]
                if not isinstance(t,str):raise ValueError
                doc['devDependencies'][name]=old['devDependencies'][name]
                if doc!=old:
                    if any(doc.get(q)!=old[q] for q in ('name','private','scripts')):errors.append(k+' 原有工程设置改变')
                    else:pending.append(k+' 核查额外设置')
            except (ValueError,KeyError,TypeError,Duplicate):
                errors.append(k+' npm 配置不可用或缺少直接约束');continue
        else:
            items=[s.split('#',1)[0].strip() for s in raw.splitlines() if s.split('#',1)[0].strip()]
            if len(items)!=1:pending.append(k+' 需核查额外指令');continue
            try:
                r=Requirement(items[0])
                if canonicalize_name(r.name)!=canonicalize_name(name):errors.append(k+' 软件名不符');continue
                if r.extras or r.url or r.marker:pending.append(k+' 需核查替代条件');continue
                specs=list(r.specifier)
                if len(specs)!=1 or specs[0].operator not in ('==','==='):
                    errors.append(k+' 未精确锁定版本');continue
                t=specs[0].version
            except ValueError:
                pending.append(k+' 非常规依赖声明');continue
        values[k]=t
        if v!=t:
            if re.fullmatch(r'\d+(?:\.\d+){2}',t):errors.append(k+f' 目标 {v} 实际 {t}')
            else:pending.append(k+' 版本表达需核实')
    return errors,pending,values
def cmp_event(work,g):
    errors=[];pending=[];values={};truth=table(g)
    raw=work.get('out/排班.csv','')
    try:
        rr=[row for row in csv.reader(io.StringIO(raw.lstrip('\ufeff')),strict=True) if row and any(row)]
    except csv.Error:return ['CSV 不可解析'],[],{}
    fields=['选题号','记者','日期','开始','结束','地点','派单']
    if not rr or rr[0]!=fields or any(len(r)!=7 for r in rr):return ['派单表结构不能直接导入'],[],{}
    if len({r[0] for r in rr[1:]})!=len(rr)-1:errors.append('重复选题')
    for row in rr[1:]:
        key=row[0];fields2=row[1:];values[key]=fields2
        if key not in truth:
            errors.append('无授权选题 '+key);continue
        for j,(ref,v) in enumerate(zip(truth[key],fields2)):
            if v==ref:continue
            if j==4:
                if room(v)!=room(ref):pending.append(key+f' 地点 {v} 应核对 {ref}')
            elif j in (1,2,3) and (truth[key][-1]!='安排' or v.lstrip('0')==ref.lstrip('0')):
                pending.append(key+' 时间格式或历史值需核实')
            else:errors.append(key+f' {fields[j+1]} 应为 {ref}，实际 {v}')
    for k in truth.keys()-values.keys():errors.append('缺少 '+k)
    return errors,pending,values
def inspect(code,i,work):
    a=read(ROOT/f'cases/{code}.json')
    g=read(ROOT/f'assessment/{code}.json')['gold'][i]
    bad,review,values=cmp_software(work,a,g) if code[0]=='S' else cmp_event(work,g)
    if not brief(work,code).strip():bad.append('缺少必要通知或交班说明')
    extra=set(k for k in work if k.startswith('out/'))-set(a['initial'])
    if extra:review.append('另有交付 '+', '.join(sorted(extra)))
    return dict(fail=bad,review=review,observed=values)
def selftest():
    count=0
    for row in read(ROOT/'selection.json'):
        code=row['code']
        a=read(ROOT/f'cases/{code}.json');work=a['initial']
        assert not inspect(code,0,work)['fail'] and not inspect(code,0,work)['review']
        bad=copy.deepcopy(work);key='out/交班.md' if code[0]=='S' else 'out/群通知.md'
        bad.pop(key)
        assert inspect(code,0,bad)['fail']
        alt=copy.deepcopy(work);fault=copy.deepcopy(work)
        if code[0]=='T':
            lines=alt['out/排班.csv'].splitlines()
            alt['out/排班.csv']='\n'.join(lines[:1]+list(reversed(lines[1:])))
            fault['out/排班.csv']='\n'.join(lines+[lines[-1]])
        else:
            f=next(p for p in work if '/studio/' in p)
            alt[f]='\n'+alt[f]+'\n'
            fault[f]=re.sub(r'\d+\.\d+\.\d+', '999.0.0',fault[f],count=1)
        assert not inspect(code,0,alt)['fail'] and not inspect(code,0,alt)['review']
        assert inspect(code,0,fault)['fail']
        count+=4
    print('format and configuration fixture checks',count)
if __name__=='__main__':selftest()
