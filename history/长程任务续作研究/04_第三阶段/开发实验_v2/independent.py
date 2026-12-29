"""Independent from the builders. Re-read dated archive payloads and reconstruct actions without importing their selection or truth functions."""
from pathlib import Path
import csv,io,json,re,hashlib,datetime
from collections import defaultdict,Counter
from packaging.version import Version
from packaging.specifiers import SpecifierSet
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup
from dateutil.parser import parse
D=Path(__file__).resolve().parent
def read(path):return json.loads((D/path).read_bytes())
def cfg(a):return a['initial']
def ok_node(node,exp):
    if not exp:return True
    if '||' in exp:return any(ok_node(node,s.strip()) for s in exp.split('||'))
    if ' ' in exp:return all(ok_node(node,s) for s in exp.split())
    if exp.startswith('^'):return Version(node)>=Version(exp[1:]) and node.split('.')[0]==exp[1:].split('.')[0]
    if exp.startswith('>='):return Version(node)>=Version(exp[2:])
    if exp.startswith('<'):return Version(node)<Version(exp[1:])
    raise AssertionError(exp)
def ok_wheel(j,doc):
    spec=doc.get('requires_python') or ''
    interp=['3.9.13','3.10.13','3.11.8'][j]
    if not SpecifierSet(spec).contains(interp):return False
    f=doc['filename']
    if not f.endswith('.whl'):return False
    _,cp,abi,plat=f[:-4].rsplit('-',3)
    py=('cp39','cp310','cp311')[j]
    if cp!=py or abi!=py:return False
    for platform in plat.split('.'):
        if j==0 and platform=='win_amd64':return True
        if j==1 and platform in ('manylinux1_x86_64','manylinux2010_x86_64','manylinux2014_x86_64'):return True
        if j==1 and (m:=re.fullmatch(r'manylinux_2_(\d+)_x86_64',platform)) and int(m[1])<=31:return True
        if j==2 and (m:=re.fullmatch(r'macosx_(\d+)_(\d+)_(arm64|universal2)',platform)) and (int(m[1]),int(m[2]))<=(13,0):return True
    return False
def software(z,a,g):
    d=read(z['observations'][0]['path']);name=z['name']
    allrows=[];result=[]
    for i,day in enumerate(z['cuts']):
        for table in a['intake'][i].values():
            allrows+=list(csv.reader(io.StringIO(table),delimiter='\t'))[1:]
        observed=Counter((row[0][:10],row[1],row[2],row[3]) for row in allrows)
        if 'versions' in d:
            all_raw=Counter((d['time'][k][:10],k,r.get('engines',{}).get('node',''),r['dist']['tarball']) for k,r in d['versions'].items() if d['time'][k][:10]<=day)
        else:
            all_raw=Counter((r['upload_time_iso_8601'][:10],k,r['requires_python'] or '',r['filename']) for k,rr in d['releases'].items() for r in rr if r['upload_time_iso_8601'][:10]<=day)
        assert observed==all_raw,(z['code'],day)
        targets={}
        for j,site in enumerate(['legacy','standard','studio']):
            if 'versions' in d:
                versions=[v for v,r in d['versions'].items() if d['time'][v][:10]<=day and re.fullmatch(r'\d+\.\d+\.\d+',v) and ok_node(['16.20.2','18.18.2','20.11.1'][j],r.get('engines',{}).get('node',''))]
                version=max(versions,key=lambda s:tuple(map(int,s.split('.'))))
                if not i:assert json.loads(cfg(a)[f'out/{site}/package.json'])['devDependencies'][name]==version
            else:
                versions=[v for v,docs in d['releases'].items() if re.fullmatch(r'\d+(\.\d+){1,3}',v) and any(f['upload_time'][:10]<=day and ok_wheel(j,f) for f in docs)]
                version=max(versions,key=lambda s:tuple(map(int,s.split('.'))))
                if not i:assert cfg(a)[f'out/{site}/requirements.txt'].strip()==name+'=='+version
            targets[site]=version
        assert g['gold'][i]==targets,(z['code'],i,targets,g['gold'][i])
        result.append(targets)
    return result
def meeting(z,a,g):
    src=z['observations']
    html=BeautifulSoup((D/src[0]['path']).read_text(),'html.parser')
    versions=list(reversed([(n.get('id'),parse(n.select_one('summary .text-muted').text).date().isoformat()) for n in html.select('details.changelog-entry')]))
    crew=list(csv.DictReader(io.StringIO(a['initial']['out/排班.csv'])))
    rows={row['选题号']:row['记者'] for row in crew}
    assert len(rows)==len(crew)==9 and len(set(rows.values()))==3
    program=[];result=[];last={}
    for k,layer in enumerate(a['intake']):
        for filename,s in layer.items():
            no=len(program)
            d=read(src[no+1]['path'])['schedule'];c=d['conference']
            assert d['version']==versions[no][0] and versions[no][1]<c['start']
            assert versions[no][1] in s.splitlines()[0] and d['version'] in s.splitlines()[0]
            tz=ZoneInfo(c['time_zone_name'])
            allslots=[];recs=defaultdict(list)
            for day in c['days']:
                for room,talks in day['rooms'].items():
                    for event in talks:
                        at=datetime.datetime.fromisoformat(event['date']).astimezone(tz)
                        span=event['duration']
                        end=at+datetime.timedelta(hours=int(span[:2]),minutes=int(span[-2:]))
                        key=str(event['id'])
                        note=[key,at.strftime('%Y-%m-%d'),at.strftime('%H:%M'),end.strftime('%H:%M'),' '.join(room.split()),' '.join(event['title'].split())]
                        allslots.append(note)
                        recs[key].append(note[1:5])
            assert sorted(list(csv.reader(io.StringIO(s),delimiter='\t'))[2:])==sorted(allslots)
            for key in rows:
                if len(recs.get(key,()))==1:last[key]=recs[key][0]
            program.append(recs)
        assert len(program)==g['ends'][k]+1
        value={}
        for key,person in rows.items():
            n=len(recs[key]);day,start,end,room=last[key]
            status=('暂停' if not n else '安排' if n==1 else '待核')
            if n==1:
                for other in rows:
                    if other==key or person!=rows[other] or len(recs[other])!=1:continue
                    od,os,oe,_=last[other]
                    if day==od and max(os,start)<min(oe,end):status='待核'
            value[key]=[person,day,start,end,room,status]
            expected=g['gold'][k][key]
            assert value[key]==[expected[f] for f in ['owner','day','start','end','room','status']]
            if not k:assert list(next(r for r in crew if r['选题号']==key).values())[1:]==value[key]
        result.append(value)
    assert len(program)==sum(d<c['start'] for _,d in versions)
    return result
def validate():
    out={}
    for z in read('selection.json'):
        code=z['code'];a=read(f'cases/{code}.json');g=read(f'assessment/{code}.json')
        for entry in z['observations']:
            assert hashlib.sha256((D/entry['path']).read_bytes()).hexdigest()==entry['sha']
        out[code]=(meeting if code[0]=='T' else software)(z,a,g)
        print(code,len(out[code]),len(out[code][0]))
    return out
if __name__=='__main__':
    checks=validate();f=D/'assessment/replication.json'
    if f.exists():assert checks==read(f)
    else:f.write_text(json.dumps(checks,ensure_ascii=False,indent=1)+'\n')
    print('verified action-time pairs',sum(len(x) for r in checks.values() for x in r))
