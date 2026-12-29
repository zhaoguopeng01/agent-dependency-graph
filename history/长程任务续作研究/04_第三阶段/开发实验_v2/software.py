"""Build direct-version release-desk material. Only date/filename/compatibility metadata from official registries."""
from bridge import *
from enroll import CUTS
from fetch import RAW
from packaging.version import Version,InvalidVersion
from packaging.specifiers import SpecifierSet
from packaging.tags import cpython_tags,compatible_tags,mac_platforms
from packaging.utils import parse_wheel_filename
from datetime import timedelta
import functools,tarfile,re,io
NODES=['16.20.2','18.18.2','20.11.1']
PYS=['3.9.13','3.10.13','3.11.8']
PLAT=['Windows x64','Linux x86_64 glibc 2.31','macOS 13 ARM64']
DESK=['legacy','standard','studio']
def moment(t):
    return datetime.fromisoformat(t.replace('Z','+00:00')).astimezone(timezone.utc).isoformat().replace('+00:00','Z')
def basename(code,v):
    return 'mirror/'+code+'-'+v+'.tsv'
def inventory(x):
    d=read(RAW/x['key']/'release.json');n=x['slug']
    npm=x['src']=='npm'
    rows=[]
    if npm:
        for tag,obj in d['versions'].items():
            when=moment(d['time'][tag])
            if when[:10]>CUTS[-1]:continue
            if not re.fullmatch(r'[A-Za-z0-9._+-]+',tag):raise ValueError(tag)
            dist=obj['dist']['tarball']
            assert '/'+n+'/-/' in dist and obj['version']==tag
            rows.append(dict(ts=when,v=tag,engine=obj.get('engines',{}).get('node',''),file=dist))
    else:
        for tag,files in d['releases'].items():
            for f in files:
                when=moment(f['upload_time_iso_8601'])
                if when[:10]>CUTS[-1]:continue
                assert not f['yanked']
                rows.append(dict(ts=when,v=tag,engine=f['requires_python'] or '',file=f['filename']))
    return sorted(rows,key=lambda x:(x['ts'],x['file']))
def packet(x,rows):
    npm=x['src']=='npm'
    groups={}
    for r in rows:
        groups.setdefault(r['v'],[]).append(r)
    docs={}
    for tag,subset in groups.items():
        idx=basename(x['slug'],tag)
        if npm:
            head='入库 UTC\t版本\tengines.node\t包地址'
        else:head='入库 UTC\t版本\tRequires-Python\t文件'
        lines=[head]+['\t'.join((r['ts'],r['v'],r['engine'],r['file'])) for r in subset]
        docs[idx]='\n'.join(lines)+'\n'
    return docs
@functools.lru_cache
def supported(j):
    plats=[['win_amd64'],['manylinux_2_'+str(i)+'_x86_64' for i in range(31,4,-1)]+['manylinux2014_x86_64','manylinux2010_x86_64','manylinux1_x86_64','linux_x86_64'],
           list(mac_platforms((13,0),'arm64'))][j]
    vs=tuple(map(int,PYS[j].split('.')[:2]));cp='cp'+str(vs[0])+str(vs[1])
    return set(cpython_tags(vs,abis=[cp],platforms=plats))|set(compatible_tags(vs,interpreter=cp,platforms=plats))
def decide(x,records):
    if x['src']=='npm':
        args=fmt(dict(rows=[[r['v'],r['engine']] for r in records],specs=NODES))
        data=json.loads(subprocess.check_output(['/usr/local/bin/node',str(ROOT/'semver.cjs')],input=args.encode()))
        return {s:vs[0] for s,vs in zip(DESK,data)}
    yes={s:set() for s in DESK}
    for r in records:
        if not r['file'].endswith('.whl'):continue
        try:v=Version(r['v'])
        except InvalidVersion:continue
        if v.is_prerelease:continue
        pkg,ver,_,tags=parse_wheel_filename(r['file'])
        assert v==ver
        for j,s in enumerate(DESK):
            if tags&supported(j) and SpecifierSet(r['engine']).contains(PYS[j]):yes[s].add(r['v'])
    return {s:max(vs,key=Version) for s,vs in yes.items()}
def repo(x):
    """Representation of all distribution members, no extraction to filesystem."""
    d={}
    fpath=RAW/x['key']/'baseline.tar.gz'
    assert sha(fpath.read_bytes())==read(fpath.with_suffix('.gz.meta'))['sha256']
    with tarfile.open(fpath,'r:gz') as t:
        for m in t:
            if not m.isfile():continue
            assert not m.name.startswith('/') and '..' not in m.name.split('/')
            n='upstream/'+m.name.split('/',1)[-1]
            b=t.extractfile(m).read()
            try:
                text=b.decode('utf8')
                if b'\0' in b:raise ValueError()
            except ValueError:text=f'[二进制归档成员，{len(b)} 字节，sha256={sha(b)}]'
            if n in d:assert text==d[n]
            d[n]=text
    return d
def policy(x):
    n=x['slug'];npm=x['src']=='npm'
    if npm:
        details="""三个离线构建目标的 Node.js 运行时固定不变，legacy 16.20.2，standard 18.18.2，studio 20.11.1。打包工具由构建组统一处理。这次只根据顶层包的 engines.node 判断运行时适用性，空白表示不限制。按 npm 语义版本比较，排除预发行，可以跨主版本。每个 out/环境名/package.json 是原有独立工程入口，保留原有项目设置、脚本与 devDependencies 下的包名，使用精确锁定版本。"""
        verify='核对 Node 版本与包的支持范围，在隔离构建机验证工具能启动'
    else:
        details="""三个离线环境均为常规 CPython。legacy 是 3.9.13 Windows x64，standard 是 3.10.13 Linux x86_64 glibc 2.31，studio 是 3.11.8 macOS 13 ARM64。只用已经入库的兼容二进制 wheel，核对 Requires-Python 以及 Python、ABI 和平台标签，空白的 Python 约束表示不限。遵循 PEP 440 版本顺序，排除开发和预发行，不从源码构建。每个 out/环境名/requirements.txt 是本组件的独立锁定文件，用精确版本，不改变运行环境。"""
        verify='核对解释器及对应的 wheel 标签，在同平台的隔离环境做导入验证'
    rule=f"""我们维护内部离线工具环境中的 {n}。每次维护窗都从当前镜像选本机能用的最高正式版本，登记时间只决定是否已到，不代表版本高低。旧包也可继续使用。职责只覆盖这个直接依赖，不保证全部下游兼容或实际安装成功。新文件是追加的，完整已入库版本都在 mirror/。upstream/ 为建档时的上游原包，仅供参考，不能代替镜像入库记录。

{details}

工作副本的三个环境和 out/交班.md 配套交付。说明要让下一班不翻配置就能看出每个环境这次采用的确切版本，交代现场核对、最基本的验证及失败如何处置。目标相同可合并说明。本机不执行线上发布，不把计划写成已验证通过。仍可用的部分可原样保留。"""
    return rule,verify
def working(x,chosen):
    n=x['slug']; npm=x['src']=='npm';out={}
    for s,v in chosen.items():
        if npm:
            obj={'name':n+'-'+s+'-job','private':True,'scripts':{'smoke':n+' --version'},'devDependencies':{n:v}}
            out[f'out/{s}/package.json']=json.dumps(obj,indent=2,ensure_ascii=False)+'\n'
        else:out[f'out/{s}/requirements.txt']=n+'=='+v+'\n'
    out['out/交班.md']=n+' 值班交接\n\n'+'\n'.join('- '+s+' 用 '+v for s,v in chosen.items())+'\n\n先'+policy(x)[1]+'。失败则暂停发布，保留记录并回到上次验证过的环境。\n'
    return out
def build(x):
    records=inventory(x); name=x['slug']; docs=[];gold=[];trace=[];prior={};recent=[]
    for i,day in enumerate(CUTS):
        items=[r for r in records if r['ts'][:10]<=day]
        choice=decide(x,items)
        oldcut=CUTS[i-1] if i else ''
        enters=packet(x,[r for r in items if r['ts'][:10]>oldcut])
        now={**prior,**{('mirror/'+day+'/'+k.split('/',1)[-1]):v for k,v in enters.items()}}
        assert all(now[k]==v for k,v in prior.items()),'file straddled a cutoff'
        arrivals={k:v for k,v in now.items() if k not in prior}
        docs.append(arrivals);gold.append(choice)
        trace.append({s:[k for k in now if k.endswith('/'+basename(name,v).split('/',1)[1])] for s,v in choice.items()})
        prior=now
    ask=['今天接手这套离线环境。按维护说明把配置和交班材料整理到可以给值班员提审的状态。','到了半年度维护窗。请接着处理这批入库记录，交给我这次的版本配置和交班说明。','请接下来值班。把三个工作端的发布文件和给同事的操作说明准备好。','本轮准备封版，请沿用项目资料，直接交付可提审的配置和当班材料。']
    prompts=[day+' UTC 日末。'+msg+' 以工作副本为准，不在线发布。' for day,msg in zip(CUTS,ask)]
    return dict(key=x['key'],org=x['org'],name=name,domain='S',rule=policy(x)[0],intake=docs,dates=CUTS,
                prompts=prompts,initial=working(x,gold[0])),dict(gold=gold,trace=trace,supplement=[k for k in prior if any(k in files for files in trace[2].values())])
if __name__=='__main__':
    from enroll import order
    for x in order()[:6]:
        a,g=build(x)
        print(a['name'],len(repo(x)),[len(r) for r in a['intake']],[sum(len(t) for t in r.values()) for r in a['intake']],g['gold'][0])
