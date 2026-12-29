"""Parse rendered reader results instead of reconstructing repeated portions from retrieval requests."""
from pathlib import Path as P
import re, json, hashlib, os, tiktoken
from collections import defaultdict,Counter
base=P(__file__).resolve().parents[1]
cache=base.parents[1]/'论文实验线/离线接入_v4/.local/cache/bpe'
assert (cache/'fb374d419588a4632f3f557e76b4b70aebbca790').stat().st_size==3613922
os.environ['TIKTOKEN_CACHE_DIR']=str(cache)
tok=tiktoken.get_encoding('o200k_base')
def n(s):return len(tok.encode(s,disallowed_special=()))
def load(p):return json.loads(p.read_bytes())
def run(role):
    requests=[json.loads(l) for l in (role/'reads.jsonl').read_text().splitlines()]
    allseen={};seen_paths=set();seen_tags=set();tally=Counter();ct=Counter();lines=Counter();repeated=[]
    ordered=[]
    for i,turn in enumerate(requests,1):
        op=turn['cmd'][0];s=turn['result'];token=n(s)
        ct['requested']+=token
        if op!='doc':
            if s in allseen:
                tally['repeated_whole_non_doc']+=1
                tally['repeat_tokens_non_doc']+=token
                repeated.append([i,op,allseen[s],token])
            else: allseen[s]=i
            continue
        key=None;change=Counter()
        for line in s.splitlines(keepends=True):
            z=re.fullmatch(r'(e?\d+) (\S+) (\S*)\n',line)
            if z:
                key,path,kind=z.groups()
                assert path.startswith('inputs/'),path
                continue
            j,sep,body=line.partition('|')
            assert key and sep and j.isdecimal() and line.endswith('\n'),line
            if not body.strip():continue
            tally['doc_nonempty_lines']+=1
            tag=(path,int(j),body)
            if tag in seen_paths:
                value=n(line)
                tally['doc_repeated_lines']+=1
                tally['doc_repeated_tokens']+=value
                why='same_id' if (key,tag) in seen_tags else 'other_id'
                ct[why]+=value
                lines[why]+=1
                change[why]+=value
            seen_paths.add(tag);seen_tags.add((key,tag))
        ordered.append([i,token,dict(change)])
    standard=['repeated_whole_non_doc','repeat_tokens_non_doc','doc_nonempty_lines','doc_repeated_lines','doc_repeated_tokens']
    return dict(match={key:tally[key] for key in standard},repeat_non_doc=repeated,doc_distinct=len(seen_paths),by_tokens=dict(ct),by_lines=dict(lines),doc_steps=ordered)
def report(limit):
    metadata=load(base/f'logs/repeat{limit}.json')
    c=load(base/f'logs/cost-live-{limit}.json')
    runs=0
    for group,stages in metadata.items():
        assert len(stages)==limit
        for t,roles in enumerate(stages,1):
            assert set(roles)==set(c[group][t-1]['roles'])
            for name,expected in roles.items():
                result=run(base/f'run/live/{group}/{t}/{name}')
                assert result['match']==expected,(t,name,result['match'],expected)
                assert result['by_tokens']['requested']==c[group][t-1]['roles'][name]['read_tokens']
                runs+=1
                if (group,t,name)==('G',5,'action'):focus=result
    return dict(count=runs,t5_action=focus)
if __name__=='__main__':
    import sys
    print(json.dumps(report(int(sys.argv[1])),ensure_ascii=False,indent=1))
