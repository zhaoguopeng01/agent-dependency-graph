"""Public topic view, shared raw index and stable source pointers. No label imports."""
from base import *
TOPIC=re.compile(r'storage|static[-_ ]?files?|collectstatic|manifest|files?\.open|file (?:storage|handling)|uploaded files?',re.I)
def excerpts(path,lines):
    def heads(pattern):
        inds=[i for i,x in enumerate(lines)if re.match(pattern,x)]
        return list(zip(inds,inds[1:]+[len(lines)]))
    def wrap(a,b):
        return f'L{a+1}-{b}\n'+''.join(lines[a:b])
    if path=='ref/settings':
        hits=[wrap(a,b)for a,b in heads(r'^\.\. setting:: ') if re.search('STORAGE|STATIC|MEDIA_',lines[a])]
        groups=[]
        for block in hits:
            if not groups or count(groups[-1]+block)>1400:groups.append(block)
            else:groups[-1]+='\n'+block
        return groups
    if path=='internals/deprecation':
        out=[]
        for a,b in heads(r'^\.\. _deprecation-removed-in-'):
            window=[]
            for i in range(a,b):
                if lines[i].startswith('* '):
                    j=i+1
                    while j<b and lines[j].strip():j+=1
                    if TOPIC.search(''.join(lines[i:j])):window.append(wrap(i,j))
            if window:out.append(wrap(a,min(a+5,b))+'\n'.join(window))
        return ['\n'.join(out)] if out else []
    if path.startswith('releases/')and path.count('.')==1:
        spans=[(0,6)]
        for hit,x in enumerate(lines):
            if not TOPIC.search(x):continue
            a=hit;b=a+1
            if b<len(lines) and re.match(r'^[=~-]{3}',lines[b]):
                b+=1
                while b<len(lines)and not re.match(r'^[=~-]{3}',lines[b]):b+=1
                if b<len(lines):b-=1
            else:
                while a and lines[a-1].strip():a-=1
                while b<len(lines) and lines[b].strip():b+=1
            if a<=spans[-1][1]:spans[-1]=(spans[-1][0],max(b,spans[-1][1]))
            else:spans.append((a,b))
        return ['\n'.join(wrap(a,b)for a,b in spans)]
    if path=='ref/contrib/staticfiles':
        headings=[i-1 for i,x in enumerate(lines)if i>2 and re.match('^={3}',x)]
        starts=[0]+headings
        return [wrap(a,b)for a,b in zip(starts,starts[1:]+[len(lines)]) if b-a>3]
    if path.startswith(('releases/','ref/files/')) or path in ('topics/files','howto/static-files/deployment','howto/custom-file-storage'):
        return [wrap(0,len(lines))]
    return []
def build(i):
    h=P/'sources'/f'T{i}'
    manifest=g.read(h/'manifest.json')
    assert manifest['tag']==['4.2','5.0'][i-1]
    date=manifest['cutoff']
    pages=[];raw=[];meta={}
    def key(d):return (d['release_date']if d.get('release_date') and d['path'].count('.')==3 else date,d['path'])
    for n,d in enumerate(sorted(manifest['files'],key=key),1):
        p=h/d['path']
        assert sha(p)==d['sha256']
        s=p.read_text()
        lines=s.splitlines(True)
        path=d['path'][5:-4]
        label=f"{manifest['tag']}/{d['path']}"
        ref=f'{i}F{n:02}'
        raw.append(dict(id=ref,file=label,role='一手材料',text=s))
        meta[ref]=dict(loc=d['path'],date=key(d)[0],src=ref,tag=manifest['tag'],words=count(s))
        for k,chunk in enumerate(excerpts(path,lines),1):
            eid=f'{i}D{n:02}'+chr(96+k)
            pages.append(dict(id=eid,file=label+'#'+str(k),role='一手材料',text=chunk))
            meta[eid]=dict(loc=d['path'],date=key(d)[0],src=ref,tag=manifest['tag'],words=count(chunk))
    return dict(date=date,goal=g.read(P/'assignment.json')[i-1],scope='内部',docs=pages,raw=raw,meta=meta)
def init(live):
    for i in (1,2):
        start=time.monotonic()
        box=build(i)
        stable(P/'inputs'/f'T{i}.json',box,live)
        st=dict(seconds=time.monotonic()-start,raw_files=len(box['raw']),view=len(box['docs']),raw_tokens=count(box['raw']),view_tokens=count(box['docs']))
        if live:g.put(P/'inputs'/f'meter{i}.json',st)
        print(i,st)
if __name__=='__main__':init(sys.argv[1]=='prepare')
