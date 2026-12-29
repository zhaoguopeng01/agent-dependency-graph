"""Independent counterexample checks over static blobs and time-sealed prefixes. No upstream code executed."""
from pathlib import Path
import sys,gzip,hashlib,re,difflib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from archive_screen import P,read,sha,tok,save
T=P/'training'
names='chronicles.md README.md tr11-176B-ml.slurm backup-schedule.md'.split()
def verify():
    stages=read(T/'hf_index.json')['stages']
    raw=gzip.decompress((T/'public-main.txt.gz').read_bytes())
    commits=read(T/'pathlog.json')['commits']
    refs=[c for c in commits if any(p.endswith('/chronicles.md') for p in c['paths'])]
    daily={c['date'][:10]:c['sha'] for c in sorted(refs,key=lambda r:r['date']) if c['date'][:10]>=stages[0]['through']}
    assert list(daily)==[s['through'] for s in stages] and len(daily)==6
    blobs={c['file']:c['sha'] for c in read(T/'blobs.json')}
    config=re.compile(rb'(?m)^.*? save_interval [ .]+(\d+)[ \t]*$')
    saved=re.compile(rb'(?m)^.*?successfully saved checkpoint at iteration +(\d+).*?$')
    def locate(regex,b):
        return [(v.start(),int(v[1]),v[0]) for v in regex.finditer(b)]
    configs=locate(config,raw);checkpoints=locate(saved,raw)
    oldb=0;prior=None;out=[]
    for n,(day,commit) in enumerate(daily.items(),1):
        u=stages[n-1];hf=u['visible'];end=hf['bytes']
        assert hf['utc'][:10]<=day<u['next_item']['utc'][:10] and sha(raw[:end])==hf['sha256'] and raw[end-1]==10
        snap={}
        for f in names:
            rel=f'versions/{commit[:10]}_{f}.txt'
            b=(T/rel).read_bytes()
            assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\x00'+b).hexdigest()==blobs[rel]
            snap[f]=b.decode()
        chron,guide,script,sched=snap.values()
        journal_interval=int(re.search(r'^SAVE_INTERVAL=(\d+)',script,re.M)[1])
        if n==2:
            script=(T/'dayend/1e8c57d430_tr11-176B-ml.slurm.txt').read_text()
            snap[names[2]]=script
        interval=int(re.search(r'^SAVE_INTERVAL=(\d+)',script,re.M)[1])
        # Test a cheap last-match lookup. This does not establish that every interval was constant.
        delta_cfg=[x for x in configs if oldb<=x[0]<end]
        latest_cfg=[x for x in configs if x[0]<end][-1]
        delta_saved=[x for x in checkpoints if oldb<=x[0]<end]
        latest_saved=delta_saved[-1]
        reg=latest_cfg[1]
        assert reg==([250]+[100]*5)[n-1] and journal_interval==([200]*2+[100]*4)[n-1] and interval==(200 if n==1 else 100)
        assert ('SAVE_INTERVAL=100' in chron)==(n>=3)
        assert ('Installing a new NCCL plugin' in chron)==(n==4)
        assert ('Testing with 2 nodes' in chron)==(n==4)
        full=sched.split('full checkpoint (2.3TB)')[-1].split('# done')[1].split('#')[0]
        done=sorted(set(map(int,re.findall(r'global_step(\d+)',full))))
        assert max(done)==[10000,10000,10000,20000,20000,30000][n-1]
        keys={4:[17235,20448,20452,21680],5:[25956,26343,26345],6:[31200,31259]}
        for i,group in keys.items():
            if i<=n:assert all(str(k) in chron for k in group)
        if n in keys:assert set(keys[n])-{21680}<={v for _,v,_ in delta_saved}
        def lines(x):return [i for i,v in enumerate(chron.splitlines(),1) if any(str(m) in v for m in x)]
        def line(z):return raw.count(b'\n',0,z[0])+1
        lost=[]
        if prior:
            lost=[i[2:] for i in difflib.ndiff(prior.splitlines(),chron.splitlines()) if i.startswith('- ') and i[2:].strip()]
        keep=[x for x in delta_saved if x[1] in keys.get(n,[])]+[latest_saved]
        matched=sum(tok(a[2].decode(errors='replace')) for a in (delta_cfg or [latest_cfg])+keep)
        out.append(dict(stage=n,day=day,commit=commit,source='https://github.com/bigscience-workshop/bigscience/blob/'+commit+'/train/tr11-176B-ml/',
            files={k:tok(v) for k,v in snap.items()},orig_tokens=sum(map(tok,snap.values())),chron_script=journal_interval,script=interval,last_log=reg,
            last_save=latest_saved[1],latest_line=line(latest_cfg),full_done=done,deleted_or_rewritten_nonblank=len(lost),
            last_interval_and_save_tokens=tok(latest_cfg[2].decode())+tok(latest_saved[2].decode()),lookup_excerpt_tokens=matched,
            delta_configs=[(line(x),x[1]) for x in delta_cfg],recent_save_matches=[(line(x),x[1]) for x in keep],anchor_lines=lines(keys.get(n,[]))))
        oldb=end;prior=chron
    assert len(raw)==oldb
    return out
if __name__=='__main__':
    if not __debug__:raise RuntimeError('checks disabled')
    rows=verify()
    save('challenge/training_check.json',rows,sys.argv[1:]==['--record'])
    for r in rows:print(r['day'],r['orig_tokens'],r['files']['chronicles.md'],r['script'],r['last_log'],r['last_save'],r['lookup_excerpt_tokens'],r['deleted_or_rewritten_nonblank'])

