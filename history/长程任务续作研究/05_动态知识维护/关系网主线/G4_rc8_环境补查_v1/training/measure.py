"""Offline check of six archived log prefixes and four-file issue-time snapshots."""
from source_log import P, signal, validate, file
from history import DATES
import sys, gzip, json, hashlib, os
def meter():
    sys.path.insert(0,'/private/tmp/p2_django_meter313_1219')
    os.environ['TIKTOKEN_CACHE_DIR']=str(P.parents[2]/'C_P2_Django_v1/meter_cache')
    import tiktoken
    assert tiktoken.__version__=='0.12.0'
    assert (PathCache:=P.parents[2]/'C_P2_Django_v1/meter_cache/fb374d419588a4632f3f557e76b4b70aebbca790').exists()
    assert hashlib.sha256(PathCache.read_bytes()).hexdigest()=='446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d'
    enc=tiktoken.get_encoding("o200k_base")
    def count(lines):
        return sum(len(enc.encode_ordinary(b''.join(lines[i:i+4096]).decode('utf8'))) for i in range(0,len(lines),4096))
    return count
def git_blob(b):
    return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def check():
    chron=json.loads((P/'pathlog.json').read_text())['commits']
    blobs=json.loads((P/'blobs.json').read_text())
    assert len({i['file'] for i in blobs})==27
    assert all(git_blob((P/i['file']).read_bytes())==i['sha'] for i in blobs)
    assert all(m['date']<n['date'] for m,n in zip(chron,chron[1:]))
    assert sorted(set(x['date'][:10] for x in chron if x['date'][:10]>=DATES[0]))==DATES
    assert {x['sha'][:10] for x in chron[-9:]}=={x['ref'] for x in blobs}
    ix=json.loads((P/'dayend/index.json').read_text())
    assert [z['day'] for z in ix['records']]==DATES
    assert all(git_blob((P/i['file']).read_bytes())==i['sha'] for i in ix['extras'])
    for z in ix['records']:
        assert all(c["date"][:10]==z['day'] for c in z['commits'])
        assert z['issue_sha']==z['commits'][0]['sha']==[c['sha'] for c in chron if c['date'][:10]==z['day']][-1]
        assert z['end_sha']==z['commits'][-1]['sha'] and z['following_utc'][:10]>z['day']
    assert [z['day'] for z in ix['records'] if z['issue_sha']!=z['end_sha']]==[DATES[1]]
    assert (P/'versions/ad189ab008_tr11-176B-ml.slurm.txt').read_bytes().replace(b'SAVE_INTERVAL=200',b'SAVE_INTERVAL=100')==(P/'dayend/1e8c57d430_tr11-176B-ml.slurm.txt').read_bytes()
    assert [s['through'] for s in signal]==DATES
    b=gzip.decompress(file.read_bytes())
    assert all(validate(b))
    unique=set()
    r=[]
    pos=0
    last={k:0 for k in ('lines','bytes','unique_lines','unique_bytes','tokens','unique_tokens')}
    for s in signal:
        day=s['through']
        assert s['visible']['utc'][:10]==day<s['next_item']['utc'][:10]
        cut=s['visible']['bytes']
        lines=b[pos:cut].splitlines(keepends=True)
        assert b[cut-1]==10
        new=[]
        for z in lines:
            if z not in unique:
                unique.add(z)
                new.append(z)
        cur=dict(lines=len(lines),bytes=cut-pos,unique_lines=len(new),unique_bytes=sum(map(len,new)))
        if not fast:
            cur.update(tokens=count(lines),unique_tokens=count(new))
        totals={k:v+last[k] for k,v in cur.items()}
        c=[x for x in chron if x['date'][:10]==day][-1]
        assert len([x for x in blobs if x['ref']==c['sha'][:10]])==4
        info=dict(day=day,chron=c['sha'],chron_utc=c['date'],main=s['visible']['hash'],main_utc=s['visible']['utc'],total=totals,delta=cur)
        print(day,totals,flush=True)
        r.append(info)
        last=totals
        pos=cut
    return r
if __name__=='__main__':
    fast='--fast' in sys.argv
    if not fast:count=meter()
    result=check()
    target=P/'measure.json'
    if '--build' in sys.argv:
        assert not fast
        with target.open('x') as f:f.write(json.dumps(result,indent=2)+'\n')
    else:
        rows=json.loads(target.read_text())
        assert len(rows)==len(result)
        for row in rows:
            if fast:
                for part in ('total','delta'):
                    for key in ('tokens','unique_tokens'):del row[part][key]
        assert rows==result
        print('PASS')

