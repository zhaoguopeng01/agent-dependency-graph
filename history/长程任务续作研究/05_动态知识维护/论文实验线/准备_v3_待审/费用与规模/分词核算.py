"""Offline count of the public ASCII bodies only. Supply a checksum-verified o200k_base vocabulary to recount."""
import argparse,re,functools,base64,json,hashlib,runpy
from pathlib import Path
HERE=Path(__file__).resolve().parent
CASE=HERE.parent/'科研任务'
ISSUE=runpy.run_path(str(CASE/'生成与发放'/'issue.py'))
REPORT=HERE/'文件规模.json'
URL='https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken'
SHA='446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d'
# ASCII restriction of the o200k_base expression at tiktoken_ext/openai_public.py (0.12.0).
PAT=re.compile(r"[^\r\nA-Za-z0-9]?[A-Z]*[a-z]+(?i:'s|'t|'re|'ve|'m|'ll|'d)?|[^\r\nA-Za-z0-9]?[A-Z]+[a-z]*(?i:'s|'t|'re|'ve|'m|'ll|'d)?|[0-9]{1,3}| ?[^\sA-Za-z0-9]+[\r\n/]*|\s*[\r\n]+|\s+(?!\S)|\s+")
def sha(b):return hashlib.sha256(b).hexdigest()
def check(ok,msg):
    if not ok:raise ValueError(msg)
def encoder(path):
    vocab=path.read_bytes()
    check(sha(vocab)==SHA,'vocabulary fingerprint')
    ranks={base64.b64decode(b):int(i) for b,i in (row.split() for row in vocab.splitlines() if row)}
    check(len(ranks)==199998,'unexpected vocabulary size')
    @functools.lru_cache(maxsize=50000)
    def count(piece):
        word=piece.encode('ascii')
        if word in ranks:return 1
        parts=[bytes([b]) for b in word]
        while len(parts)>1:
            rank,i=min((ranks.get(parts[i]+parts[i+1],10**9),i) for i in range(len(parts)-1))
            if rank==10**9:break
            parts[i:i+2]=[parts[i]+parts[i+1]]
        return len(parts)
    def body(data):
        s=data.decode('ascii')
        pieces=PAT.findall(s)
        check(''.join(pieces)==s,'unmatched characters')
        return sum(map(count,pieces))
    check(body(b'hello world')==2 and body(b'2 + 2 = 4')==7 and body(b'antidisestablishmentarianism')==6,'known BPE checks')
    return body
def generate(fn,stored):
    docs={};totals=[]
    for path in list((CASE/'分期材料').rglob('*'))+list((CASE/'公共工具').glob('*.py')):
        if not path.is_file() or path.name=='.DS_Store':continue
        key=path.relative_to(CASE).as_posix()
        b=path.read_bytes();checksum=sha(b)
        check(b.isascii(),'non-ASCII public document')
        if checksum in docs:
            docs[checksum]['paths'].append(key)
            continue
        nt=fn(b) if fn else stored['blobs'][checksum]['tokens']
        docs[checksum]=dict(paths=[key],size=len(b),tokens=nt)
    for item in docs.values():item['paths'].sort()
    for mode,stages in [('takeover',[6]),('owned',range(3,9))]:
        for stage in stages:
            for route in (0,1):
                branches=[('Harbor',False),('Ridge',False)]
                if mode=='owned' and route==1 and stage>=7:branches.append(('Harbor',True))
                for fix,clear in branches:
                    files=ISSUE['view'](route,fix,stage,mode,clear)
                    if mode=='takeover':
                        files=ISSUE['material'](route,fix,stage,mode,clear=clear)
                    row={'mode':mode,'phase':stage,'route':route,'fix':fix,'clear':clear}
                    def n(path):return docs[sha(files[path])]['tokens']
                    def group(name):
                        if name=='CURRENT.md':return 'brief_copy'
                        if name.startswith('tools/'):return 'utilities'
                        if name.startswith('work/'):return 'supplied_draft'
                        if name.endswith('.scores.csv'):return 'panel_rows'
                        if name.endswith('labels.delta.csv'):return 'patch_rows'
                        return 'issued_notes_and_small_tables'
                    for label in ('issued_notes_and_small_tables','panel_rows','patch_rows','supplied_draft','utilities','brief_copy'):
                        row[label]=sum(n(k) for k in files if group(k)==label)
                    row['study_context']=row['issued_notes_and_small_tables']+row['supplied_draft']
                    row['all_study']=row['study_context']+row['panel_rows']+row['patch_rows']
                    row['all_files']=sum(n(k) for k in files)
                    row['file_count']=len(files)
                    totals.append(row)
    return dict(vocabulary=URL,vocabulary_sha256=SHA,rule='o200k_base, ASCII ordinary text per file. No hidden prompts, previous private work, tool wrapper or output.',blobs=docs,views=totals)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--vocab',type=Path)
    ap.add_argument('--write',action='store_true')
    args=ap.parse_args()
    old=json.loads(REPORT.read_text()) if REPORT.exists() else {}
    if args.write:check(args.vocab is not None,'full recount required')
    data=generate(encoder(args.vocab) if args.vocab else None,old)
    if args.write:REPORT.write_text(json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    else:check(old==data,'inconsistent report')
    print('BPE recounted' if args.vocab else 'verified files and recomputed totals from locked counts')
    for stage in range(3,10):
        rows=[r for r in data['views'] if (r['mode']=='takeover' and stage==9) or (r['mode']=='owned' and r['phase']==stage)]
        print(rows[0]['mode'],rows[0]['phase'],{k:(min(r[k] for r in rows),max(r[k] for r in rows)) for k in rows[0] if k not in ['route','fix','mode','phase']})
