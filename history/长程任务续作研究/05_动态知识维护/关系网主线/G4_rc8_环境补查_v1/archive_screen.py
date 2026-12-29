"""Eligibility only. Rebuild from NASA's archived original GCN items, not any answer, label or G."""
from pathlib import Path
from datetime import datetime,timezone
from hashlib import sha256
from collections import defaultdict,Counter
import os,sys,tarfile,json,re,csv,io
P=Path(__file__).resolve().parent
E=P.parents[1]/'E_有效性维护_v1'
sys.path.insert(0,'/private/tmp/p2_django_meter313_1219')
os.environ['TIKTOKEN_CACHE_DIR']=str(P.parents[1]/'C_P2_Django_v1/meter_cache')
import tiktoken
enc=tiktoken.get_encoding('o200k_base')
def tok(s):return len(enc.encode_ordinary(s))
def read(f):return json.loads(f.read_bytes())
def sha(b):return sha256(b).hexdigest()
DAYS=['2024-'+s for s in ['04-23','04-24','04-25','04-26','05-02','05-09']]
def date(ms):return datetime.fromtimestamp(ms/1000,timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
def save(name,v,create=False):
    path=P/name
    b=v.encode() if isinstance(v,str) else (json.dumps(v,ensure_ascii=False,indent=1)+'\n').encode()
    if create:
        with path.open('xb') as f:f.write(b)
    assert path.read_bytes()==b,path
def csvtext(rows):
    buf=io.StringIO()
    w=csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator='\n')
    w.writeheader();w.writerows(rows)
    return '\ufeff'+buf.getvalue()
def originals():
    f=E/'raw/gcn.tar.gz';origin=read(E/'data/origins.json')
    assert sha(f.read_bytes())==origin['archive']=='6f10390b50e36b2e5eb43fdb5ce11d8e9cb13dd1a2fcc24316e23129b2d02fad'
    prior=read(E/'data/asof.json')
    allseen={};excluded={};rawmeta={}
    with tarfile.open(f,'r|gz') as z:
        for item in z:
            if not item.isfile():continue
            b=z.extractfile(item).read();r=json.loads(b)
            if date(r['createdOn'])[:10]>DAYS[-1] or date(max(r['createdOn'],r.get('editedOn',0)))[:10]<'2024-04-22':continue
            k=str(r['circularId']);h=sha(b)
            utc=date(max(r['createdOn'],r.get('editedOn',0)))
            if k not in origin['sources'] or (date(r['createdOn'])[:10]<'2024-04-22' and utc[:10]>DAYS[-1]):
                assert utc[:10]>DAYS[-1] or date(r['createdOn'])[:10]<'2024-01-01' and not re.search('S240422ed|EP240426a',r['subject']+r['body'],re.I)
                continue
            assert origin['sources'][k]['sha256']==h and k not in allseen and k not in excluded
            if utc[:10]>DAYS[-1]:
                excluded[k]=utc;continue
            text=re.sub(r'[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}','[email]',r['body'])
            allseen[k]=dict(id=k,title=r['subject'],utc=utc,body=text)
            rawmeta[k]=dict(sha256=h,origin=date(r['createdOn']),edited=bool(r.get('editedOn')),eventTag=r.get('eventId'))
    pool=sorted(allseen.values(),key=lambda x:x['utc'])
    assert pool==[d for d in prior if '2024-04-22'<=d['utc'][:10]<=DAYS[-1]]
    assert '36326' in excluded and len({r['utc'] for r in pool})==len(pool)
    return pool,rawmeta,excluded
def qualifying(pool):
    # The survey stream is a static archival inventory, never a hint list for a solver.
    members={};ids=defaultdict(list);objects=set()
    tables={};rows=[];scope=[];counts=Counter()
    for d in pool:
        k=d['id'];content=d['title']+'\n'+d['body']
        t=next(j for j,end in enumerate(DAYS,1) if d['utc'][:10]<=end)
        def hit(field):return bool(re.search('S240422ed',field,re.I))
        rule='title' if hit(d['title']) else 'body' if hit(d['body']) else ''
        ep=bool(re.search(r'EP240426a\b',content,re.I)) and '36313' in members
        current=sorted(set(s.lower() for s in re.findall(r'\bAT\s*2024(h[a-z]+)\b',content,re.I)))
        if not rule and ep:rule='sibling_EP240426a'
        if not rule and objects.intersection(current):rule='object'
        if not rule:continue
        scope.append(d)
        counts[rule]+=1
        members[k]=t
        if re.search(r'on behalf of the GW-MMADS team',d['body'],re.I):
            for name in current:
                if name in objects:continue
                objects.add(name)
            tables[k]=current
        for name in current:
            if name in objects:ids[name].append(k)
        rows.append(dict(期=t,原件=k,可见UTC=d['utc'],匹配=rule,题名=d['title'],正文词元=tok(d['body']),当时已报的DECam名称=' '.join(sorted(objects.intersection(current))),原网址='https://gcn.nasa.gov/circulars/'+k))
    assert set(tables)==set('36245 36259 36273 36298 36317 36351 36421'.split()),tables
    assert len(objects)==19 and not set('36315 36322 36323 36330 36351'.split())-members.keys()
    return rows,scope,dict(counts),dict(ids),tables,members
def check_data(data,mem):
    def line(k,patt):
        return [[n,v] for n,v in enumerate(data[k]['body'].splitlines(),1) if re.search(patt,v,re.I)]
    checks={}
    for sid,pat in [('36273','cannot be excluded as a moving object'),('36285','AT2024hdl'),('36297','0.0416'),('36298',r'130\.266165'),('36319','9.4 arcsec'),('36328','AT2024hf[rs] '),('36351','AT 2024hi[uw]'),('36367','0.148'),('36402','artifact|AT2024hf[rs] '),('36421','0.2 mag per day')]:
        checks[sid]=[x[0] for x in line(sid,pat)];assert checks[sid],sid
    assert len(checks['36298'])==2
    phot=[]
    for sid in ['36328','36402']:
        for n,v in line(sid,r'^\|\s*AT2024h'):
            q=[s.strip() for s in v.split('|') if s.strip()]
            assert len(q)==4
            phot.append(dict(source=sid,stage=mem[sid],line=n,name=q[0],JD=q[1],band=q[2],mag=q[3]))
    assert len(phot)==10
    match=re.search(r'for (AT2024\w+) on ([0-9.]+) \(GCN (\d+)\) measured an artifact',data['36402']['body'])
    removed=[x for x in phot if (x['name'],x['JD'],x['source'])==match.groups()]
    assert len(removed)==1 and removed[0]['mag']=='19.69 +/- 0.19' and removed[0]['band']=='i'
    keep=[x for x in phot if x not in removed]
    assert [x['mag'] for x in keep if x['name']=='AT2024hfs' and x['band']=='i']==['20.53 +/- 0.25','20.71 +/- 0.29']
    return dict(anchors=checks,raw_swope=phot,invalid_from_T6=removed,current_T6=len(keep))
def run(create=False):
    pool,meta,late=originals()
    index,scope,reasons,ids,tables,mem=qualifying(pool)
    data={r['id']:r for r in scope}
    keys={r['原件']:r['正文词元'] for r in index}
    def total(ks):return sum(keys[k] for k in set(ks))
    measurements=check_data(data,mem)
    cost=[];known=[]
    for t,day in enumerate(DAYS,1):
        before=[k for k,n in mem.items() if n<t];new=[k for k,n in mem.items() if n==t]
        available=before+new
        assert len(available)>len(known) and known==before
        known=available
        assert set(available)=={k for k,x in data.items() if x['utc'][:10]<=day}
        footprint=[x['body'] for x in scope if x['id'] in available]
        paras=[s.strip() for b in footprint for s in re.split(r'\n\s*\n',b) if s.strip()]
        hitnames={a for k in new if k in tables for a in tables[k]}
        labels={a for k in available if k in tables for a in tables[k]}
        activated={name for name in labels if set(ids[name])&set(new)}
        reused=activated-hitnames
        prior={k for n in reused for k in ids[n] if k in before}
        refs={k for i in new for k in re.findall(r'(?<![\d.])(\d{5})(?![\d.])',data[i]['body']) if k in before}
        allow={k:meta[k]['sha256'] for k in available}
        keysraw=sum(tok(x['body']) for x in pool if x['utc'][:10]<=day)
        cost.append(dict(stage=t,endUTC=day,new=len(new),all=len(available),new_tokens=total(new),tokens=total(available),
            unique_document_tokens=sum(map(tok,set(footprint))),paragraph_tokens=sum(map(tok,paras)),dedup_paragraph_tokens=sum(map(tok,set(paras))),
            full_window_context_only=keysraw,issued=sorted(hitnames),updated_names=sorted(reused),carried_names=sorted(labels-activated),
            direct_number_hits=sorted(refs),number_tokens=total(refs),direct_name_hits=sorted(prior),name_tokens=total(prior),new_plus_union=total(set(prior)|refs|set(new)),allow=allow))
    # Exposures to then-current numeric facts only. Numbers alone are not retargeted observations.
    example={str(i):dict(ids=ks,body_tokens=total(ks)) for i,ks in enumerate([
       ['36273','36285','36297'],['36298','36328'],['36319','36367'],['36328','36402'],['36351','36421']],1)}
    save('原件清点.csv',csvtext(index),create)
    save('档案核对.json',dict(raw=len(pool),deferred=late,counts=reasons,matched=len(scope),source={k:meta[k] for k in mem},
           inventory=tables,name_hits=ids,examples=example,tests=measurements,windows=cost),create)
    print('A',len(pool),late,reasons,tables)
    for c in cost:print(c['stage'],c['new'],c['all'],c['tokens'],c['dedup_paragraph_tokens'],c['new_plus_union'],c['updated_names'])
if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable checks')
    run(sys.argv[1:]==['--record'])
