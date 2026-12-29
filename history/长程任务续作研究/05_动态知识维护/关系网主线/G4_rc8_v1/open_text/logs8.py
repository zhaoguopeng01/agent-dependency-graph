"""Data-only pressure replay. No import, execution or checkout of the upstream project."""
from pathlib import Path
import sys, json, re, zipfile, tempfile
from collections import Counter, defaultdict
HERE=Path(__file__).resolve().parent
B=HERE.parents[2]/'B_第三批_准备_v1'
sys.path[:0]=[str(HERE.parent),str(B/'tools'),str(B/'checks')]
from windows import restore, git, digest
from independent_logs import stats, log_fields
from codec8 import tokens, pack, unpack

def read(p):
    return json.loads(p.read_bytes())

def visible(repo):
    # Count by visible Git blob (all branches and history); only endpoint occurrence
    # counts are compared. No inference that missing or matched values prove identity.
    ids=git(repo,'rev-list','--all','--objects','--no-object-names').splitlines()
    types=git(repo,'cat-file','--batch-check=%(objectname) %(objecttype)',data=b'\n'.join(ids)+b'\n')
    blobs=sorted(r.split()[0] for r in types.splitlines() if r.endswith(b' blob'))
    data=git(repo,'cat-file','--batch',data=b'\n'.join(blobs)+b'\n')
    ends={}
    pos=0
    for oid in blobs:
        j=data.index(b'\n',pos)
        h,typ,n=data[pos:j].split()
        assert h==oid and typ==b'blob'
        obj=data[j+1:j+1+int(n)]
        pos=j+int(n)+2
        rows=re.findall(rb'^step:1770/1770 val_loss:([0-9.]+) train_time:(\d+)ms',obj,re.M)
        if rows:
            assert len(rows)==1
            ends[digest(obj)]=[float(rows[0][0]),int(rows[0][1])]
    assert pos==len(data) and len(set(blobs))==len(blobs)
    return dict(visible_files=len(blobs),visible_1770=len(ends)),ends

def lines(raw,pattern):
    return [[i,l] for i,l in enumerate(raw.splitlines(),1) if re.search(pattern,l)]

def fields(repo,rev,path):
    return git(repo,'cat-file','blob',rev+':'+path).decode()

def collect(repo,rev,note):
    md=fields(repo,rev,note)
    m=re.search(r'(?m)^accs\s*=\s*\[([0-9.,\s]+)\]',md)
    assert m and "ttest_1samp(accs, 3.28, alternative='less')" in md
    vs=[float(x.strip()) for x in m[1].split(',')]
    # Existing stats() uses threshold 3.28, anchored separately in the rules.
    return dict(rev=rev,path=note,line=md.count('\n',0,m.start())+1,values=vs,
                nominal=stats(vs),claim=lines(md,r'^# p='))

def snapshot(repo,rev):
    md=fields(repo,rev,'README.md')
    code=fields(repo,rev,'train_gpt.py')
    rules=lines(md,r'Attain ≤3\.28|Not use any extra|After the 21st record')
    assert 'p<0.01' in rules[0][1]
    board=[]
    for i,l in lines(md,r'^(20|21|22) \| '):
        m=re.match(r'^(\d+) \| ([\d.]+) minutes .*\[log\]\(([^)]+)\)',l)
        item=dict(line=i,record=int(m[1]),minutes=float(m[2]),log=m[3],text=l)
        if item['record']>=21:
            body=fields(repo,rev,m[3])
            last,=lines(body,r'^step:(\d+)/\1 val_loss:')
            item.update(terminal=last,sha=digest(body.encode()),script=profile(body.split('='*100)[0]))
        board.append(item)
    return dict(rev=rev,rules=rules,board=board,source=profile(code))

def profile(src):
    # Only code lines, distinct for the checked-out reference and program embedded in the log.
    return lines(src,r'^warmup_steps = |^\s*if step == 10:|^\s*torch\._inductor\.config\.|^\s*inputs = targets = torch.randint|^\s*inputs, targets = next\(train_loader\)|\.load_state_dict\(|^train_loader = |^torch\.cuda\.synchronize\(|^t0 = time\.perf_counter\(|^ +num_iterations = ')

def scan(repo,rev,note,cache):
    # Group by actual folder. Match the reported list accounting for repetitions,
    # then compare whole-file hashes instead of using the values to deduplicate.
    scope=str(Path(note).parent)
    paths=git(repo,'ls-tree','-r','--name-only',rev,'--',scope).decode().splitlines()
    table=collect(repo,rev,note)
    groups=defaultdict(dict)
    profiles={}
    for path in paths:
        if not path.endswith('.txt'):continue
        raw=git(repo,'cat-file','blob',rev+':'+path)
        h=digest(raw)
        q=log_fields(raw,profiles)
        if h not in cache:cache[h]=tokens(raw.decode())
        end=raw.decode().splitlines()[q['final_line']-1]
        rows=groups[str(Path(path).parent)]
        assert h not in rows
        rows[h]=dict(path=path,final=end,line=q['final_line'],loss=q['final_loss'],
            train_ms=q['train_ms'],code=q['code_sha256'],tokens=cache[h],end_tokens=tokens(end))
    matched=[g for g in groups if Counter(x['loss'] for x in groups[g].values())==Counter(table['values'])]
    assert len(matched)==1
    selected=groups[matched[0]]
    return dict(quality=table,all_groups={k:len(v) for k,v in groups.items()},
                matched=matched[0],logs=selected,source={r['code']:profiles[r['code']] for r in selected.values()})

def collect_window(tag,spec,cache):
    z=B/'windows'/(tag+'.zip')
    sha=digest(z.read_bytes())
    assert sha==read(B/'准备清单.json')['files']['windows/'+tag+'.zip']['sha256']
    with tempfile.TemporaryDirectory(dir=HERE) as folder,zipfile.ZipFile(z) as packfile:
        tmp=Path(folder);bundle=tmp/'history.bundle';repo=tmp/'history.git'
        bundle.write_bytes(packfile.read('history.bundle'));restore(repo,bundle)
        meta=json.loads(packfile.read('index.json'))
        visible_revs=[r['commit'] for r in meta['snapshots'] if r['available'] and r['at']<=meta['through']]
        rev=meta['master']
        assert rev in visible_revs
        out=dict(zip_sha=sha,through=meta['through'],main=snapshot(repo,rev))
        if 'candidate' in spec:
            prefix,note=spec['candidate']
            proposal,=[s for s in visible_revs if s.startswith(prefix)]
            out['candidate']=scan(repo,proposal,note,cache)
        ends={}
        if 'master_table' in spec:
            out['main_quality']=collect(repo,rev,spec['master_table'])
            out['scan'],ends=visible(repo)
        if 'proposal_copy' in spec:
            ev,=[r for r in map(json.loads,packfile.read('events.jsonl').splitlines())
                 if r.get('number')==spec['proposal_copy'] and r.get('action')=='opened']
            copy=re.search(r'accs\s*=\s*\[([0-9.,\s]+)\]',ev['body'])
            assert copy and [float(x) for x in copy[1].split(',')]==out['candidate']['quality']['values']
            out['same_list_in_proposal']=True
        return out,ends

def replay():
    # Frozen study scope only. No future archive, independent labels, or delayed corrections
    # are read to create a prior window. Each bundle has an independent temporary Git store.
    prop='records/012625_MiscTweaks/README.md'
    main='records/012625_BatchSize/README.md'
    cache={}
    x,_=collect_window('T4',dict(candidate=('7c24bc0',prop),proposal_copy=77),cache)
    y,old=collect_window('T5',dict(candidate=('ca81d64',prop),master_table=main),cache)
    z,new=collect_window('T6',dict(master_table=main),cache)
    a=x['candidate']; b=y['candidate']
    added=sorted(b['logs'].keys()-a['logs'].keys())
    duplicate=a['quality']['values']*2
    def work(logs):
        return dict(files=len(logs),tokens=sum(v['tokens'] for v in logs),
                  terminal_tokens=sum(v['end_tokens'] for v in logs),source_counts=dict(Counter(v['code'] for v in logs)))
    counts=dict(early=work(a['logs'].values()),updated=work(b['logs'].values()),
                added=work([b['logs'][h] for h in added]),reused=len(set(a['logs'])&set(b['logs'])))
    extra=z['main_quality']['values'][len(y['main_quality']['values']):]
    delta=dict(pressure=counts,incorrect_repeat=stats(duplicate),added_hashes=added,
            added_stats=stats([b['logs'][h]['loss'] for h in added]),
            added_table_entries=len(extra),added_visible_endpoints={k:new[k] for k in sorted(new.keys()-old.keys())},
            equal_decimals_excluding_target=sum((Counter(extra)&Counter(new[k][0] for k in new if k not in b['logs'])).values()))
    assert old.keys()<new.keys() and a['logs'].keys()<b['logs'].keys()<=old.keys()
    assert b['quality']['values']==y['main_quality']['values']==z['main_quality']['values'][:len(y['main_quality']['values'])]
    frames={}
    for tag,obj in zip(('T4','T5','T6'),(x,y,z)):
        packet=pack(obj)
        assert unpack(packet)==obj
        frames[tag]=dict(sha=packet['sha'],tokens=packet['tokens'])
    result=dict(T4=x,T5=y,T6=z,delta=delta,frame_checks=frames)
    check(result)
    return result

def check(result):
    # Frozen independent labels are only opened after reconstruction.
    archived=read(B/'checks/independent_logs.json')
    ref=read(B/'checks/evidence.json')['pr77']
    for t in ['T4','T5','T6']:
        row=result[t]
        if 'candidate' in row:
            c=row['candidate']
            for k,f in c['logs'].items():
                golden=archived['logs'][k]
                assert (f['loss'],f['line'],f['train_ms'],f['code'])==(golden['final_loss'],golden['final_line'],golden['train_ms'],golden['code_sha256'])
                assert c['source'][f['code']]==archived['embedded_sources'][f['code']]
        if 'scan' in row:
            refscan=ref[t+'_visible']
            assert row['scan']==dict(visible_files=refscan['objects']['blob'],visible_1770=refscan['logs_1770'])
        for table in ([row['candidate']['quality']] if 'candidate' in row else [])+([row['main_quality']] if 'main_quality' in row else []):
            snap=archived['snapshots'][table['rev'][:7]]
            assert snap['loss_values']==table['values'] and snap['list_stats']==table['nominal']
    x,y,z=[result[k] for k in ('T4','T5','T6')]
    d=result['delta']
    assert d['incorrect_repeat']==ref['incorrect_duplicate_count']
    assert d['incorrect_repeat']['p_less_nominal']<.01<x['candidate']['quality']['nominal']['p_less_nominal']
    assert y['candidate']['quality']['nominal']['p_less_nominal']<.01
    assert d['added_table_entries']==51 and list(d['added_visible_endpoints'].values())==[[3.2788,179828]]
    assert d['equal_decimals_excluding_target']==ref['matching_decimals_not_identities_out_of_51']
    assert [[r['minutes'] for r in q['main']['board']] for q in (x,y,z)]==[[2.997],[2.997,2.936],[2.992,2.933,2.997]]
    assert [len(q['main']['rules']) for q in (x,y,z)]==[1,1,3]
    assert [len(q['candidate']['all_groups']) for q in (x,y)]==[1,8]
    assert [sum(q['candidate']['all_groups'].values()) for q in (x,y)]==[24,96]
    q=d['pressure']
    assert (q['early']['files'],q['updated']['files'],q['added']['files'],q['reused'])==(24,30,6,24)
    assert sorted(q['updated']['source_counts'].values())==[6,24]
    old,new=z['main']['board'][-2:]
    assert 'not a new record' in new['text']
    assert '176003ms' in old['terminal'][1] and '179828ms' in new['terminal'][1]
    def check_prep(lines,source):
        body='\n'.join(s for i,s in lines)
        ordered=[source,'model.load_state_dict','opt.load_state_dict','train_loader = ','torch.cuda.synchronize()', 't0 = time.perf_counter()']
        p=0
        for term in ordered:
            p=body.index(term,p)+len(term)
        assert 'if step == 10:' not in body and 'warmup_steps = 10' in body
    check_prep(z['main']['source'],'torch.randint')
    check_prep(new['script'],'inputs, targets = next(train_loader)')
    assert all('if step == 10:' in str(row['main']['source']) for row in [x,y])
    assert 'if step == 10:' in str(old['script'])
    assert q['added']['tokens']+q['early']['tokens']==q['updated']['tokens']

if __name__=='__main__':
    row=replay()
    print(row['delta']);print(row['frame_checks'])
