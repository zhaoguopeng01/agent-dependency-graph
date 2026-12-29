"""Independent archive-only replay. No imports from the experimental code, no network."""
import csv
import datetime as dt
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile
from collections import Counter, defaultdict

DEST = Path(__file__).resolve().parent
BASE = DEST.parents[1]
ARCHIVE = BASE / 'raw/gcn.tar.gz'
PROVENANCE = 'https://gcn.nasa.gov/circulars/archive.json.tar.gz'
PIN = '6f10390b50e36b2e5eb43fdb5ce11d8e9cb13dd1a2fcc24316e23129b2d02fad'
UTC = dt.timezone.utc
ORIGIN = dt.datetime(1970, 1, 1, tzinfo=UTC)
START = 1704067200000
STOP = 1722470400000
CUTOFFS = ['2024-01-01', '2024-05-01', '2024-05-16', '2024-06-01', '2024-06-16', '2024-07-01', '2024-07-16', '2024-08-01']
EMAIL = re.compile(r'[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}')
LVK = re.compile(r'(?<![a-z0-9])S(\d{6})([a-z]+)(?![a-z0-9])', re.ASCII | re.I)
IC = re.compile(r'(?<![a-z0-9])(?:IceCube|IC)[ _-]*(?:cascade[ _-]*)?(\d{6})([a-z])(?![a-z0-9])', re.ASCII | re.I)
PROJ = ('lvk','ic')


def utc(t):
    assert type(t) == int
    return (ORIGIN + dt.timedelta(milliseconds=t)).isoformat(timespec='milliseconds').replace('+00:00','Z')


def digest(b):
    return hashlib.sha256(b).hexdigest()


def persist(name,b):
    f = DEST / name
    if f.exists():
        assert f.read_bytes()==b, f'Offline replay changed {name}'
    else:
        f.write_bytes(b)


def csvfile(name,rows):
    fields = list(rows[0])
    s = io.StringIO()
    w = csv.DictWriter(s,fieldnames=fields,lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    persist(name,s.getvalue().encode('utf-8-sig'))


def series(s):
    return dict(lvk=sorted({'S'+d+letter.lower()for d,letter in LVK.findall(s)}),
                ic=sorted({d+letter.upper()for d,letter in IC.findall(s)}))


def load(n):
    return json.loads((BASE/'data'/(n+'.json')).read_bytes())


def period(iso):
    if iso<CUTOFFS[0]:return 'old'
    return next((s for s,e in zip(CUTOFFS,CUTOFFS[1:]) if s<=iso<e),'late')


def replay():
    assert utc(START)==CUTOFFS[0]+'T00:00:00.000Z' and utc(STOP)==CUTOFFS[-1]+'T00:00:00.000Z'
    # All archive members inspected. Do not trust file order or advance labels from the archive.
    assert digest(ARCHIVE.read_bytes())==PIN
    first={};prov={};edited={};older={};seen=set();names=set();hits=0
    with tarfile.open(ARCHIVE,'r|gz') as z:
        for m in z:
            if not m.isfile():
                assert m.isdir();continue
            raw=z.extractfile(m).read()
            row=json.loads(raw)
            key=str(row['circularId'])
            assert key not in seen and m.name not in names
            seen.add(key);names.add(m.name)
            t=row['createdOn']
            e=row.get('editedOn',t)
            assert type(t)==int and type(e)==int
            if not START<=max(t,e)<STOP and not START<=t<STOP:continue
            assert m.name=='archive.json/'+key+'.json'
            meta=dict(file=m.name,sha256=digest(raw),fields=sorted(row))
            doc=dict(id=key,title=row['subject'],body=EMAIL.sub('[email]',row['body']),utc=utc(t))
            if t<START:
                assert START<=e<STOP
                ids=series(doc['title'])
                older[key]=dict(id=key,created=utc(t),edited=utc(e),window=period(utc(e)),title=doc['title'],
                                lvk=' '.join(ids['lvk']),ic=' '.join(ids['ic']),sha256=meta['sha256'])
                if key=='33848':
                    assert 'ZTF and GROWTH' in row['body'] and '1238.8' in row['body'] and '3810' in row['body']
                continue
            if 'editedOn' in row:
                assert e>=t
                edited[key]=utc(e)
            prov[key]=meta
            first[key]=doc
            hits+=len(EMAIL.findall(row['body']))
    assert len(first)==1547
    assert sorted(map(int,first))==list(range(35447,36994))
    assert load('origins')==dict(archive=PIN,url=PROVENANCE,sources=prov)
    assert load('edits')==edited
    bytime=lambda r:r['utc']
    stream=sorted(first.values(),key=bytime)
    live=sorted((dict(q,utc=max(q['utc'],edited.get(q['id'],q['utc'])))for q in stream),key=bytime)
    live=[q for q in live if q['utc']<utc(STOP)]
    for tag,data in [('stream',stream),('asof',live)]:
        assert len({v['utc'] for v in data})==len(data)
        assert all(utc(START)<=v['utc']<utc(STOP) for v in data)
        assert load(tag)==data,tag
        assert all('\ufffd'not in (x['title']+x['body'])for x in data)
    assert len(live)==1545
    assert sum(first[k]['body'].count('[email]') for k in first)==hits
    assert set(w for row in live for w in re.findall(r'\b\S+@\S+\b',row['body']))=={'MISTRAL@T193','DIRAC@UW'}
    assert {x['id']for x in stream}-{x['id']for x in live}=={'36027','36813'}
    assert len(older)==40 and [k for k,v in older.items()if v['lvk']or v['ic']]==['33848']
    assert older['33848']['lvk']=='S230521k'
    assert not any('s230521k'in (q['title']+' '+q['body']).lower()for q in live)
    csvfile('pre2024_edits.csv',sorted(older.values(),key=lambda x:x['edited']))
    edits=[dict(id=k,created=first[k]['utc'],visible=t,created_period=period(first[k]['utc']),
                visible_period=period(t),title=first[k]['title'])for k,t in sorted(edited.items())]
    csvfile('edits.csv',edits)

    # Distinguish report creation, latest visibility, and repeated work for the same ID.
    def title_groups(rows):
        out=defaultdict(list)
        for r in rows:
            for proj,objs in series(r['title']).items():
                for obj in objs:
                    out[(proj,obj,period(r['utc']))].append(r['id'])
        return out
    as_created=title_groups(stream)
    as_visible=title_groups(live)
    assert as_created.keys()<=as_visible.keys()
    assert as_visible.keys()-as_created.keys()=={('lvk','S240422ed','2024-06-01')}
    assert [key for key in as_created if as_created[key][-1]!=as_visible[key][-1]]==[('ic','240714A','2024-07-16')]
    checks=[]
    for key in sorted(as_visible):
        pr,obj,win=key
        if win<CUTOFFS[1]:continue
        earlier=sorted({x[2]for x in as_visible if x[:2]==key[:2] and x[2]<win})
        checks.append(dict(window=win,project=pr,object=obj,
                           previously_seen=int(bool(earlier)),
                           earlier_periods=' '.join(earlier),
                           creation_sequence=' '.join(as_created.get(key,[])),
                           visibility_sequence=' '.join(as_visible[key])))
    assert len(checks)==57
    assert Counter(c['project'] for c in checks if c['previously_seen'])=={'lvk':17,'ic':1}
    csvfile('periods.csv',checks)

    # Match identifiers without eventId, registration metadata or model annotations.
    alerts=[];bykey={pr:defaultdict(list)for pr in PROJ}
    joint=[];byname=[];all_ids={pr:set()for pr in PROJ}
    for q in live:
        key=q['id']
        ids=series(q['title']);text=q['title']+'\n'+q['body']
        full=series(text)
        if full['ic'] and full['lvk']:joint.append(key)
        if ids['lvk'] and re.search('icecube',text,re.I) or ids['ic'] and re.search('LIGO|Virgo|KAGRA|\\bLVK\\b',text,re.I):
            byname.append(key)
        for pr,keys in ids.items():
            assert len(keys)<=1
            if not keys:continue
            obj=keys[0]
            bykey[pr][obj].append(key)
            warm=period(q['utc'])==CUTOFFS[0]
            if not warm:all_ids[pr].add(obj)
            alerts.append(dict(id=key,visible=q['utc'],window=period(q['utc']),project=pr,object=obj,
                               prior=' '.join(bykey[pr][obj][:-1]),title=q['title']))
    assert not joint and byname==['36410']
    assert bykey['ic']['240714A']==['36892','36902','36894']
    core=lambda pr,obj:obj[1:].lower() if pr=='lvk'else obj.lower()
    daysets={pr:{core(pr,x)[:6] for x in all_ids[pr]}for pr in PROJ}
    suffixes={pr:{core(pr,x) for x in all_ids[pr]}for pr in PROJ}
    assert not (suffixes['lvk']&suffixes['ic']) and not (daysets['lvk']&daysets['ic'])
    csvfile('subjects.csv',alerts)
    # Distinguish initial creation frame from the all-visible-time frame.
    windows=[]
    for start,end in zip(CUTOFFS,CUTOFFS[1:]):
        rows=[q for q in alerts if q['window']==start]
        old=[q for q in older.values()if q['window']==start]
        qty=sum(start<=q['utc']<end for q in live)
        win=dict(start=start,end_exclusive=end,created=sum(start<=q['utc']<end for q in stream),
                 visible=qty,extra_old_edits=len(old),all_visible=qty+len(old))
        for pr in PROJ:
            words={q['object']for q in rows if q['project']==pr}
            extra={q[pr]for q in old if q[pr]}-words
            win[pr+'_messages']=sum(q['project']==pr for q in rows)
            win[pr+'_objects']=len(words)
            win[pr+'_extra']=' '.join(sorted(extra))
        windows.append(win)
    assert [r['lvk_objects']for r in windows[1:]]==[12,11,7,12,6,3]
    assert [r['ic_objects']for r in windows[1:]]==[1,1,0,1,0,3]
    csvfile('windows.csv',windows)
    email_counts=sum(v['body'].count('[email]')>0 for v in stream)
    report=dict(pin=PIN,url=PROVENANCE,archive_rows=len(seen),original=len(first),edits=len(edited),
                body_email_docs=email_counts,emails_substituted=hits,visible=len(live),
                touched_period=[q['id']for q in edits if q['created_period']!=q['visible_period']],
                pre2024_edited=len(older),all_visible=len(older)+len(live),
                distinct_objects_may_to_july={pr:len(all_ids[pr])for pr in PROJ},
                objects_in_multiple_windows={pr:sorted(obj for obj in all_ids[pr]if len({r['window']for r in alerts if r['object']==obj and r['project']==pr and r['window']>=CUTOFFS[1]})>1)for pr in PROJ},
                canonical_joint_abstract_and_body=joint,opposite_collaboration_mentioned=byname,
                same_event_day_may_jul=sorted(daysets['lvk']&daysets['ic']))
    persist('report.json',(json.dumps(report,indent=2,ensure_ascii=False)+'\n').encode('utf-8'))
    print('PASS',report)


if __name__=='__main__':
    replay()
