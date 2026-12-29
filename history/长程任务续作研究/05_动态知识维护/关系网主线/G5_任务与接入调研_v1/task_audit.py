"""Read only upstream public eligibility metadata. No tests, agent or workspace images.
Run python3 -B task_audit.py metadata|coverage. Writes aggregate, identifier-only records.
"""
import csv, hashlib, io, json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
REV='3500478e740d42583277c2658aa7729eb36e10f4'
DS='DeepCommit-ai/SWE-Milestone-data'
HF='https://huggingface.co/'
API=HF+'api/datasets/'+DS+'/revision/'+REV+'?blobs=true'
BASE=HF+'datasets/'+DS+'/resolve/'+REV+'/'
ROOT=Path(__file__).resolve().parent
def fetch(url):
    return subprocess.check_output(['curl','-fsSL','--retry','2','--max-time','45','--compressed',url])
def get(path):
    assert '..' not in path and re.fullmatch('[a-zA-Z0-9_.\\-/]+',path)
    for attempt in range(3):
        try:
            body=fetch(BASE+path)
            if path.endswith('.json'):
                json.loads(body)
            break
        except (ValueError,subprocess.CalledProcessError) as e:
            print(path,type(e).__name__,attempt,'retry',flush=True)
            if attempt==2:raise
    return path,body
def mapping(paths):
    with ThreadPoolExecutor(4) as pool:
        return dict(pool.map(get,sorted(paths)))
def write(f,result):
    path=ROOT/('task_'+f+'.json')
    if path.is_file():
        assert json.loads(path.read_bytes())==result,'frozen output mismatch'
    else:
        with path.open('x') as out:json.dump(result,out,ensure_ascii=False,indent=1,sort_keys=True)
def metadata():
    api=json.loads(fetch(API))
    assert api['sha']==REV
    all_files={v['rfilename']:v.get('size') for v in api['siblings']}
    projects=sorted(v.split('/')[0] for v in all_files if v.endswith('/dependencies.csv'))
    assert len(projects)==7
    meta=['dependencies.csv','additional_dependencies.csv','selected_milestone_ids.txt','non-graded_milestone_ids.txt','milestones.csv']
    files=mapping({p+'/'+f for p in projects for f in meta if p+'/'+f in all_files})
    out={'revision':REV,'dataset':DS,'sources':{p:hashlib.sha256(x).hexdigest() for p,x in files.items()},'repos':{}}
    for p in projects:
        def raw(key):
            return files.get(p+'/'+key,b'').decode('utf-8-sig')
        def rows(key):
            return list(csv.DictReader(io.StringIO(raw(key))))
        def nodes(key):
            return [i.strip() for i in raw(key).splitlines() if i.strip() and not i.startswith('#')]
        names={v['id']:v['title'] for v in rows('milestones.csv')}
        ids=nodes('selected_milestone_ids.txt') or list(names)
        skipped=set(nodes('non-graded_milestone_ids.txt'))
        rels=[]
        for kind in ['dependencies.csv','additional_dependencies.csv']:
            for v in rows(kind):
                a,b=v['source_id'],v['target_id']
                if a in ids and b in ids:rels.append([a,b,v['type'],v['strength'],kind.split('.')[0]])
        tests={}
        for key in ids:
            rel=p+'/test_results/'+key+'/'+key+'_'
            assert rel+'classification.json' in all_files
            tests[key]={'title':names[key],'graded':key not in skipped,'bytes':{k:all_files[rel+k+'.json'] for k in ('classification','filter_list') if rel+k+'.json' in all_files}}
        out['repos'][p]={'nodes':tests,'edges':rels}
        print(p,'graded',len(set(ids)-skipped),'edges',len(set((e[0],e[1]) for e in rels)), 'bytes',sum((n or 0) for v in tests.values() for n in v['bytes'].values()))
    write('metadata',out)
if __name__=='__main__' and sys.argv[1]=='metadata':metadata()
def topology(d):
    nodes={k for k,v in d['nodes'].items() if v['graded']}
    strong={(a,b) for a,b,kind,level,origin in d['edges'] if a in nodes and b in nodes and (kind,level,origin)==('FUNC','Strong','dependencies')}
    def walk(n):return 1+max([walk(a) for (a,b) in strong if b==n] or [0])
    return dict(N=len(nodes),all_edges=len({(a,b) for a,b,*_ in d['edges']}),strong_graded=len(strong),depth=max(map(walk,nodes)),
            joins=sum(sum(b==k for _,b in strong)>1 for k in nodes),
            splits=sum(sum(a==k for a,_ in strong)>1 for k in nodes))
def coverage():
    data=json.loads((ROOT/'task_metadata.json').read_bytes())
    out={'revision':REV,'repos':{}}
    for p,d in data['repos'].items():
        x=out['repos'][p]=topology(d)
        chosen=(x['joins'] and x['splits'] and x['depth']>=4)
        if not chosen and 'ripgrep' not in p:continue
        itempath=ROOT/('task_counts_'+p.split('_')[1]+'.json')
        if itempath.exists():
            saved=json.loads(itempath.read_bytes())
            assert saved['revision']==REV and saved['repo']==p
            x['public_test_counts']=saved['counts']
            continue
        paths={i:{k:f'{p}/test_results/{i}/{i}_{k}.json' for k in row['bytes']} for i,row in d['nodes'].items() if row['graded']}
        blobs=mapping({f for row in paths.values() for f in row.values()})
        results=x['public_test_counts']={}
        for i,src in paths.items():
            tests=json.loads(blobs[src['classification']])['stable_classification']
            invalid=json.loads(blobs[src['filter_list']]) if 'filter_list' in src else {}
            item={'sha256':{k:hashlib.sha256(blobs[f]).hexdigest() for k,f in src.items()}}
            for kind in ('fail_to_pass','none_to_pass','pass_to_pass'):
                def tags(rows):return {v['test_id'] if isinstance(v,dict) else v for v in rows}
                vals=tags(tests.get(kind,[]));skip=tags(invalid.get('invalid_'+kind,[]))
                item[kind]=[len(vals),len(vals-skip)]
            results[i]=item
        for key,src in paths.items():
            assert all(len(blobs[path])==d['nodes'][key]['bytes'][kind] for kind,path in src.items()), key
        write('counts_'+p.split('_')[1],dict(revision=REV,repo=p,counts=results))
        print(p,len(results),flush=True)
        for i,v in results.items():print(i,*(v[k][1] for k in ('fail_to_pass','none_to_pass','pass_to_pass')),flush=True)
    write('coverage',out)
if __name__=='__main__' and sys.argv[1]=='coverage':coverage()
def specifications():
    data=json.loads((ROOT/'task_metadata.json').read_bytes())
    repo=next(p for p in data['repos'] if p.startswith('navidrome_'))
    paths=[f'{repo}/srs/{k}/SRS.md' for k in data['repos'][repo]['nodes']]
    blobs=mapping(paths)
    out={}
    for path,body in blobs.items():
        text=body.decode()
        lines=text.splitlines()
        assert len(lines)>40 and 'FR1' in text
        out[path]={'sha256':hashlib.sha256(body).hexdigest(),'lines':len(lines)}
        print(path.split('/')[-2],len(lines))
        for i,line in enumerate(lines,1):
            if re.search('(?:default.*(?:new|user)|existing user|move.*album|(?:album|library).*move|scanner.*life|library.*association)',line,re.I) or (('milestone_004' in path or 'milestone_001' in path) and re.match('^#+.*FR[0-9]',line)):
                print(i,line[:132])
    write('spec_index',dict(revision=REV,sources=out))
if __name__=='__main__' and sys.argv[1]=='specifications':specifications()
