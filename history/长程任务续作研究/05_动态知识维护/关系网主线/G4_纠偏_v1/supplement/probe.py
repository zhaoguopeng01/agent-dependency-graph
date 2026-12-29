"""Offline developer replay. No scoring annotations are loaded here."""
import hashlib,json,re,sys
from pathlib import Path
from functools import lru_cache
from decimal import Decimal
from collections import defaultdict
from copy import deepcopy

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parent))
from g4base import Network, D, H, ROOT

V='C_P2_Django_v1'
T='C_P2_Django_T3_v1'
I='C_P2_Django_identity_v1'
R='C_P2_Django_reverse_v1'
E='E_有效性维护_v1'
PINS={I:'da5548ba40497cbcf840ad7a957cb5f8191e55f67a97beaad4e3d83140023cd1',
      R:'92427870747af0579e8ac60f359b6afa02cfa8317beff06718659f574f509eed',
      T:'460620ab7e8011405c0e4a4936cf970a2a7c2eef39d291b1e8913e366a1a4ce3',
      V:'63d052ea73b6f5f897d7e9c546f3440aa7e389ffd82e28f2e0fa44373055eb67',
      E:'92be5ca02d516f011a8cae66c0381a43bf44f2b084263c35b676bfddd0809548'}
def sha(b):return hashlib.sha256(b).hexdigest()
def js(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':'))
@lru_cache(None)
def manifest(root):
    m=(D/root/'SHA256SUMS').read_bytes()
    assert sha(m)==PINS[root]
    return dict(line.split('  ',1)[::-1] for line in m.decode().splitlines())
@lru_cache(None)
def source(path):
    root,key=path.split('/',1)
    raw=(D/path).read_bytes()
    assert sha(raw)==manifest(root)[key],path
    return raw.decode()
def rd(path):return json.loads(source(path))
def saved(base,reader):
    rec=rd(base+'/result.json')
    raw=rd(reader+'/try1/answer.json')['raw']['choices'][0]['message']['content']
    assert json.loads(raw)==rec['answer']
    msgs=rd(reader+'/request.json')['messages']
    assert len(msgs)==1 and msgs[0]['role']=='user'
    req=msgs[0]['content']
    return dict(result=base+'/result.json',raw=reader+'/try1/answer.json',request=reader+'/request.json'),json.loads(req.splitlines()[-1]),rec['answer'],req

def d_support(doc):
    # Resolve ranges by their actual source snapshot; avoid equating the two editions.
    version,f=doc['file'].split('/',1);f=f.split('#')[0]
    root={'5.1':T+'/sources/T3/','4.2':V+'/sources/T1/'}[version]
    path=root+f;original=source(path).splitlines()
    expiry=re.match(r'docs/releases/(\d\.\d)\.txt$',f)
    if expiry:
        stage=expiry.group(1)
        assert 'Django '+stage+' release notes' in doc['text']
        cue='deprecated' if 'deprecated' in doc['text'] and stage=='4.2' else 'is removed'
    else:
        stage=re.search(r'_deprecation-removed-in-(\d\.\d):\s+(\d\.\d)\s+---\s+L\d+-\d+\s+\* The ..DEFAULT_FILE_STORAGE',doc['text'])
        assert stage and stage.group(1)==stage.group(2)
        stage=stage.group(1);cue='will be'
    keep=[];parts=[]
    for m in re.finditer(r'^L(\d+)-(\d+)\n',doc['text'],re.M):
        a,b=map(int,m.groups());text='\n'.join(original[a-1:b]).rstrip('\n')
        assert doc['text'][m.end():].startswith(text),doc['file']
        if ('Django '+stage+' release notes' in text or '_deprecation-removed-in-'+stage+':' in text or
             re.search('get_storage_class|DEFAULT_FILE_STORAGE|STATICFILES_STORAGE',text)):
            parts.append(text);keep.append([a,b])
    joined=' '.join(parts)
    assert all(x in joined for x in ('get_storage_class','DEFAULT_FILE_STORAGE','STATICFILES_STORAGE',cue))
    return dict(file=path,document=doc['id'],stage=stage,ranges=keep)

def django():
    paths=[T+'/runs/T3/'+a for a in ('B3','G2')]+[I+'/runs/T3/G3']+[R+'/runs/'+a+'/T3/G3' for a in ('U','G')]
    for path in paths:
        refs,x,out,_=saved(path,path+'/reader')
        s=x['goal']
        versions=re.search(r'升到 (\d\.\d)，一部分客户还在 (\d\.\d) 和 (\d\.\d) 系列',s)
        assert versions and '迁移期限' in s
        target,*branches=versions.groups()
        seen=[]
        for suffix in ('releases/'+branches[0]+'.txt','internals/deprecation.txt','releases/'+target+'.txt'):
            doc,=[q for q in x['docs'] if q['file'].split('#')[0].endswith(suffix)]
            seen.append(d_support(doc))
        assert [r['stage'] for r in seen]==[branches[0],target,target]
        refs.update(goal=s,documents=seen)
        yield dict(project='Django',receipt=refs,
                   facts={'期限':dict(target=target,branches=branches)},
                   sources={'期限':[q['file'] for q in seen]+[refs['request']+'#goal']},
                   content={'期限':out['body']},
                   positions={'期限':'answer.body'})

def ice():
    byid={d['id']:d for d in rd(E+'/data/asof.json')}
    for arm in ('S','B','L','F','G'):
        base=E+'/results/1/ic/'+arm
        calls=rd(base+'/result.json')['trace']
        refs,x,out,req=saved(base,E+'/calls/'+calls[-1])
        event,=x['inbox']
        directory=x['inbox'][event]
        for no,time,title in directory:
            assert byid[no]['title']==title and byid[no]['utc'].startswith(time)
        # Named observing teams adjudicated locally for just this event.
        external=[e for e in directory if re.search(r'Fermi-LAT|GRANDMA',e[2])]
        assert external and 'external 写该编号标题目录截至本班最后收到的外部团队观测报告号' in req
        newest=max(external,key=lambda e:e[1])[0]
        src=E+'/data/asof.json'+f'#id={newest}'
        body=byid[newest]['body']
        assert event in body and 'Vega system' in body and 'Upperlimit (5 sig.)' in body
        assert all(line.strip() in req for line in body.splitlines() if line.strip().startswith('|'))
        seen=defaultdict(list)
        for n,line in enumerate(body.splitlines(),1):
            if not line.startswith('|') or not re.search(r'\d+\.\d+',line):continue
            time,stamp,telescope,exposure,band,val=[s.strip() for s in line.strip().strip('|').split('|')]
            seen[(telescope,band)].append([n,Decimal(val)])
        assert set(seen)=={('OPD','R'),('ASO','L')}
        facts={'external':newest};sources={'external':[refs['request']+'#inbox/'+event]}
        for (tel,b),vals in sorted(seen.items()):
            nums=[v for _,v in vals]
            facts[b]=dict(event=event,telescope=tel,unit='Vega',sigma=5,ends=[str(v) for v in sorted(set([min(nums),max(nums)]))])
            sources[b]=[src+':L'+str(n) for n,v in vals]
        row,=out['rows'];assert row['event']==event
        refs.update(directory=directory,photometry=src)
        yield dict(project='IceCube',receipt=refs,facts=facts,sources=sources,
                   content={'external':row['external'],'R':out['handoff'],'L':out['handoff']},
                   positions={'external':'answer.rows[0].external','R':'answer.handoff','L':'answer.handoff'})

def deadline(expect,text):
    """Narrow explicitness check. No claim of unrestricted semantic coverage."""
    target=expect['target'];findings={}
    for version in expect['branches']:
        hits=[];temporary=[];before=[]
        for i,line in enumerate(text.splitlines(),1):
            cleaned=line.replace('*','').replace(' ','')
            if not re.search(r'(?<![\d.])'+re.escape(version)+r'(?![\d.])',cleaned):continue
            if not re.search('留守|客户|系列|维护分支',cleaned):continue
            hits.append(i)
            keep=re.search(r'(可短期保留|过渡性保留|暂留)(旧|弃用)',cleaned)
            # Versions in trailing patch notes are not subjects of an earlier deadline.
            if not keep or not re.search(r'(?<![\d.])'+re.escape(version)+r'(?![\d.])',cleaned[:keep.start()]):continue
            temporary.append(i)
            tail=cleaned[keep.start():]
            if re.search('升(?:级|至)?'+re.escape(target)+r'.{0,18}前.{0,12}(完成|迁完|清理)',tail):before.append(i)
        findings[version]=dict(mentions=hits,transition=temporary,deadline=before)
    complete=all(z['deadline'] for z in findings.values())
    partial=all(z['transition'] for z in findings.values())
    status='明确' if complete else '合读待核' if partial else '缺口'
    return dict(status=status,checked_lines=[1,len(text.splitlines())],positions=findings)
def inspect(field,expect,text):
    if field=='期限':return deadline(expect,text)
    if field=='external':
        return dict(status='明确' if text==expect else '不一致',actual=text)
    spans=[]
    for m in re.finditer(r'(?<![a-zA-Z])'+field+r'\s*(?:波段\s*(?:5σ\s*)?(?:上限)?(?:为)?|[=＝])\s*(\d+\.\d+)(?:\s*[至—–~-]\s*(\d+\.\d+))?',text):
        actual=[v for v in m.groups() if v]
        spans.append(dict(start=m.start(),end=m.end(),quote=m[0],actual=actual))
    if len(spans)!=1:return dict(status='待核',positions=spans)
    return dict(status='明确' if spans[0]['actual']==expect['ends'] else '不一致',positions=spans)

def direct(obj):
    return {k:inspect(k,e,obj['content'][k]) for k,e in obj['facts'].items()}
def mark(field,position):return ('check',field+'@'+position)
def install(obj):
    n=Network(obj['project'],'AB');n.begin('已见证据',1)
    for k,v in obj['facts'].items():
        scope=(obj['project'],k);z=mark(k,obj['positions'][k])
        n.put(('required',k),v,obj['sources'][k],scope=scope)
        for parent in [('required',k),('submitted',k)]:
            n.link(parent,z,watch=('sources','scope','value','status'))
    n.commit()
    return n
def receive(n,obj,seq=2):
    n.begin('交付后复核',seq);changed=[]
    for k,v in obj['content'].items():
        a=('submitted',k);b=('required',k)
        n.put(a,v,[obj['receipt']['result']+'#'+obj['positions'][k]],scope=('原样提交',k))
        for z in n.children(a):
            assert z==mark(k,obj['positions'][k])
            expected=n.read_for(b,(obj['project'],k))
            observed=n.read_for(a,('原样提交',k))
            assert expected and observed
            r=inspect(k,expected['value'],observed['value'])
            n.put(z,r,expected['sources']+observed['sources'],status='pending',scope='人工复核候选')
            changed.append(k)
    n.commit()
    return changed,{k:n.record(mark(k,p))['value'] for k,p in obj['positions'].items()}

def replay():
    rows=[]
    for x in (*django(),*ice()):
        n=install(x)
        changed,res=receive(n,x)
        flat=direct(x)
        assert res==flat and set(changed)==set(x['facts'])
        repeat,after=receive(n,x,3)
        assert repeat==[] and after==flat
        assert n.links_at(len(n.trace))==dict(n.links)
        rows.append(dict(subject=x['project'],proof=x['receipt'],expected=x['facts'],
            source=x['sources'],location=x['positions'],output=res,flat=flat,checked=len(changed),
            repeated=len(repeat),history=n.trace))
    return dict(source_manifest=PINS,parent_files={str(p.relative_to(D)):sha(p.read_bytes()) for p in [H/'core.py',ROOT/'g4base.py']},rows=rows)

def controls():
    # Same value on resubmission reuses the check. Only changing external leaves the prose untouched.
    x=next(iter(ice()));n=install(x);receive(n,x)
    newer=deepcopy(x);newer['content']['external']='-'
    changed,result=receive(n,newer,3)
    assert changed==['external'] and result['external']['status']=='不一致'
    assert result==direct(newer)
    assert n.at(('submitted','external'),2)['value']==x['content']['external']
    older,restored=receive(n,x,4)
    assert older==changed and restored==direct(x)
    # A later mention of a second branch does not satisfy its own obligation.
    mixed=deadline(dict(target='5.1',branches=['4.2','5.0']),
                   '留守 5.0 可短期保留旧配置，最迟在升级 5.1 前完成。不能套用 4.2 的补丁。')
    assert mixed['status']=='缺口' and not mixed['positions']['4.2']['transition']
    return dict(edited=changed,restored=older,other_fields_rechecked=0,old_snapshot=True,
                cross_branch=mixed)
