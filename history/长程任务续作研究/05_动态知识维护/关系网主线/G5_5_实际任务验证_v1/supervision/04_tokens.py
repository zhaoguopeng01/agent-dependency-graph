"""Recompute disclosed task-data volumes from raw exchanges. Requires the local tokenizer cache."""
from pathlib import Path as P
import json,sys,hashlib,os,tiktoken
base=P(__file__).resolve().parents[1]
cache=base.parents[1]/'论文实验线/离线接入_v4/.local/cache/bpe'
assert (cache/'fb374d419588a4632f3f557e76b4b70aebbca790').stat().st_size==3613922
os.environ['TIKTOKEN_CACHE_DIR']=str(cache)
enc=tiktoken.get_encoding('o200k_base')
def tokens(s):return len(enc.encode(s,disallowed_special=()))
def read(p):return json.loads(p.read_bytes())
def main(limit):
    path=base/f'logs/cost-live-{limit}.json'
    logs=read(path)
    result=dict(cost_pin=hashlib.sha256(path.read_bytes()).hexdigest(),tiktoken=tiktoken.__version__)
    for group in ['G','R']:
        volume=0;queries=0;calls=0;wall=0;cpu=0;by_role={}
        for t in range(1,limit+1):
            d=base/'run/live'/group/str(t)
            src=logs[group][t-1]
            end=read(d/'end.json')
            begin=read(d/'scope.json')['start']
            assert src['wall']==round(end['time'][0]-begin[0],2)
            assert src['cpu']==round(end['time'][1]-begin[1],4)
            assert src['deliver_bytes']==sum((d.parent/str(j)/'record.md').stat().st_size for j in range(1,t+1))
            assert src['state_bytes']==end['state']
            roles={q.name for q in d.iterdir() if q.is_dir() and (q/'answer.tsv').exists()}
            assert roles==set(src['roles'])
            stage=0
            for name in sorted(roles):
                q=d/name; claim=src['roles'][name]
                rows=[json.loads(row) for row in (q/'reads.jsonl').read_text().splitlines()]
                r=sum(tokens(x['result']) for x in rows)
                c=sum(tokens(' '.join(x['cmd'])) for x in rows)
                a=tokens((q/'answer.tsv').read_text())
                assert (r,c,a)==(claim['read_tokens'],claim['query_tokens'],claim['answer_tokens'])
                assert claim['input_file_tokens']==tokens((q/'input.json').read_text())
                assert claim['read_bytes']==sum(len(x['result'].encode()) for x in rows)
                assert claim['answer_bytes']==(q/'answer.tsv').stat().st_size
                assert claim['requests']==len(rows) and claim['visible']==a+r+c
                stage+=a+r+c;calls+=1;queries+=len(rows);by_role[name]=by_role.get(name,0)+a+r+c
            assert stage==src['visible']
            volume+=stage;wall+=src['wall'];cpu+=src['cpu']
        result[group]=dict(requested_tokens=volume,roles=calls,queries=queries,seconds=round(wall,2),host_cpu=round(cpu,4),by_role=by_role)
    return result
if __name__=='__main__':print(json.dumps(main(int(sys.argv[1])),ensure_ascii=False,indent=1))
