"""All operations run in memory. Only source materials and fixed task rules here."""
import csv, io, json, re, tarfile, tomllib
from pathlib import Path
from packaging.requirements import Requirement
from packaging.markers import Marker
from packaging.utils import canonicalize_name

HERE = Path(__file__).resolve().parent
B = HERE.parents[1] / 'B_第二批_v1' / 'data'
V3 = HERE.parents[2] / '04_第三阶段' / '开发实验_v3'
PKG = ('P3','P1')
CONF = ('T02','T03','T04','T05','T06')
FIELDS = ('name','summary','version','requires-python','classifiers','urls','extras','requires','body','install')
def packages(code):
    rows=json.loads((B/'selection.json').read_bytes())[code]['rows']
    data=[B/code/r['name'] for r in sorted(rows,key=lambda r:r['utc']) if r['v'].startswith('2.')]
    assert len(data)==10 and set(data)==set((B/code).glob('*-2.*.tar.gz'))
    return data

def unpack(path):
    need={'pyproject.toml','README.md'}
    need.update({'pydantic/version.py','HISTORY.md'} if path.name.startswith('pydantic') else
                {'meson.build','generate_version.py','_version_meson.py'})
    files={}
    with tarfile.open(path,'r:gz') as a:
        for m in a:
            name=m.name.partition('/')[2]
            if name in need:
                assert m.isfile() and name not in files
                files[name]=a.extractfile(m).read().decode()
        assert set(files)==need
    return files

def inputs(code):
    if code in PKG:
        for p in packages(code):
            yield p.name,unpack(p)
    else:
        case=json.loads((V3/'cases'/(code+'.json')).read_bytes())
        for i,layer in enumerate(case['intake']):
            yield str(i), (case['initial']['out/排班.csv'] if not i else None,layer)

def prepare(code, raw, prior, coarse):
    if code in PKG:
        src=raw.copy()
        if not coarse:
            cfg=tomllib.loads(src.pop('pyproject.toml'))
            src.update({'project/'+k:v for k,v in cfg['project'].items()
                        if k in {'name','description','dependencies','classifiers','urls','optional-dependencies','requires-python','readme'}})
            if code=='P3':
                hatch=cfg['tool']['hatch']
                hook=hatch['metadata']['hooks']['fancy-pypi-readme']
                src.update({'hatch/'+k:hook[k] for k in ('fragments','substitutions')})
                src['hatch/path']=hatch['version']['path']
        return src
    table,layer=raw
    if table:
        people={row[0]:row[1] for row in list(csv.reader(io.StringIO(table)))[1:]}
        src={'owners':people,**{'slots/'+k:[] for k in people}}
    else:
        src={k:v for k,v in prior.items() if k=='owners' or k.startswith('slots/')}
    # Keep every transition in the selected topics' information, including absence.
    for name in sorted(layer,key=lambda s:int(s.split('/')[1].split('_')[0])):
        by={k:[] for k in src['owners']}
        for row in list(csv.reader(io.StringIO(layer[name]),delimiter='\t'))[2:]:
            if row[0] in by:by[row[0]].append(row[1:5])
        for k,v in by.items():
            p='slots/'+k
            if not src[p] or v!=src[p][-1]:src[p]=src[p]+[v]
    return src

def package_jobs(code,coarse):
    # Execute calculations through get. No dependency manifest is supplied.
    parsed={}
    def config(get,key):
        if not coarse:return get(key)
        data=get('pyproject.toml')
        if data not in parsed:parsed[data]=tomllib.loads(data)
        cfg=parsed[data]
        ns,k=key.split('/')
        if ns=='project':return cfg['project'][k]
        h=cfg['tool']['hatch']
        return h['version']['path'] if k=='path' else h['metadata']['hooks']['fancy-pypi-readme'][k]
    def version(get):
        if code=='P3':
            src=get(config(get,'hatch/path')); key='VERSION'
        else:
            assert 'generate_version.py' in get('meson.build')
            assert '_version_meson' in get('generate_version.py')
            src=get('_version_meson.py'); key='__version__'
        return re.search(r'^'+key+r"""\s*=\s*['"]([^'"]+)""",src,re.M)[1]
    def collect(get):
        parts=[]
        for item in config(get,'hatch/fragments'):
            data=get(item['path']) if 'path' in item else item['text']
            parts.append(re.search(item['pattern'],data,re.S)[1] if 'pattern' in item else data)
        return ''.join(parts)
    def body(get):
        if code=='P1':return get(config(get,'project/readme'))
        data=get('fragments')
        for s in config(get,'hatch/substitutions'):
            data=re.sub(s['pattern'],s['replacement'],data)
        return data
    def requires(get):
        reqs=map(Requirement, config(get,'project/dependencies'))
        return sorted([canonicalize_name(r.name),str(r.specifier),str(r.marker or '')] for r in reqs)
    def install(get):
        env={'python_version':'3.11','python_full_version':'3.11.8','sys_platform':'darwin',
             'platform_machine':'arm64','platform_system':'Darwin','implementation_name':'cpython',
             'implementation_version':'3.11.8','extra':'','os_name':'posix','platform_python_implementation':'CPython'}
        return sorted([name,spec] for name,spec,cond in get('requires') if not cond or Marker(cond).evaluate(env))
    jobs={'fragments':collect} if code=='P3' else {}
    jobs.update({'name':lambda g:config(g,'project/name'),'summary':lambda g:config(g,'project/description'),
        'version':version,'requires-python':lambda g:config(g,'project/requires-python'),
        'classifiers':lambda g:sorted(config(g,'project/classifiers')),
        'urls':lambda g:sorted([k.lower(),v] for k,v in config(g,'project/urls').items()),
        'extras':lambda g:sorted(map(canonicalize_name,config(g,'project/optional-dependencies'))),
        'requires':requires,'body':body,'install':install})
    return jobs,list(FIELDS)

def conference_jobs(people):
    def last(get,k):
        return next(events[0] for events in reversed(get('slots/'+k)) if len(events)==1)
    def act(get,k):
        owners=get('owners')
        new=get('slots/'+k)[-1]
        slot=new[0] if len(new)==1 else get('last/'+k)
        status='暂停' if not new else '待核' if len(new)>1 else '安排'
        if len(new)==1:
            d,start,end,_=slot
            for peer,owner in owners.items():
                if peer==k or owner!=owners[k]:continue
                others=get('slots/'+peer)[-1]
                if len(others)==1:
                    day,a,b,_=others[0]
                    if day==d and a<end and b>start:status='待核'
        return [owners[k]]+slot+[status]
    return ({**{'last/'+k:lambda g,k=k:last(g,k) for k in people},
             **{k:lambda g,k=k:act(g,k) for k in people}}, list(people))
def recipe(code,src,coarse):
    return package_jobs(code,coarse) if code in PKG else conference_jobs(src['owners'])
