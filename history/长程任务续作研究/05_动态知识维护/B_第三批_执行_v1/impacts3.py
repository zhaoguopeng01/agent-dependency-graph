"""Recalculate archive observables, never launch training. No automatic attribution to orders."""
from cases3 import *
import re, sys
from collections import Counter
from pathlib import Path
p='checks/independent_logs.py'
need(digest(PREP/p)==read(PREP/'准备清单.json')['files'][p]['sha256'],'stats function origin')
sys.path.insert(0,str(PREP/'checks'))
from independent_logs import stats, TARGET
sys.path.pop(0)

def numbers(body):
    f=re.search(r'accs\s*=\s*\[([0-9.,\s]+)\]',body)
    return [float(x)for x in f[1].split(',')if x.strip()]
def ending(lines):
    (e,x),=[(i+1,x) for i,x in enumerate(lines) if x.startswith('step:1770/1770 val_loss:')]
    loss,ms=re.search(r'val_loss:([0-9.]+) train_time:(\d+)ms',x).groups()
    return dict(line=e,loss=float(loss),ms=int(ms))
def one(s,prefix):
    k,=[k for k in s.files[s.current] if Path(k).name.startswith(prefix)]
    return refs(s,'@',k)

def reproduce():
    s=Shelf('T3')
    stable='records/011625_Sub3Min/README.md'
    a,b=refs(s,'ffe3fb6',stable),refs(s,'@',stable)
    need(a[:15]==b[:15] and a!=b and refs(s,'ffe3fb6','train_gpt.py')==refs(s,'@','train_gpt.py'),'T3')
    s.close()
    s=Shelf('T4')
    src='records/012625_MiscTweaks/'
    pre=numbers('\n'.join(refs(s,'7c24bc0',src+'README.md')))
    need(len(pre)==24 and pre==numbers(s.events[1309]['body'])==numbers(s.events[1317]['proposal_text_at_review']),'T4')
    need('p<0.01'in refs(s,'@','README.md')[97],'threshold')
    s.close()
    s=Shelf('T5')
    old={Path(k).name:v for k,v in s.files[s.rev('7c24bc0')].items() if k.startswith(src) and k.endswith('.txt')}
    def arm(target):
        return {Path(k).name:v for k,v in s.files[s.rev('ca81d64')].items() if k.startswith(src+target+'/') and k.endswith('.txt')}
    wide=arm(TARGET)
    narrow=arm(TARGET.replace('new-val','old-val'))
    novel={k:v for k,v in wide.items()if k not in old}
    need(old.items()<=wide.items() and [len(v)for v in [old,wide,novel,narrow]]==[24,30,6,18],'T5 target')
    def lines(g):return [s.text[v].splitlines()for v in g.values()]
    def values(g):return [ending(x)['loss']for x in lines(g)]
    def unique_code(g):
        v,={tuple(x[:633]) for x in lines(g)}
        need(all(ending(x)['line']==2472 for x in lines(g)),'log line')
        return v
    w,n=unique_code(novel),unique_code(narrow)
    changes={str(j+1):[a,b] for j,(a,b) in enumerate(zip(w,n))if a!=b}
    need(list(changes)==['478'],'config')
    need(all('torch.autocast' in x[240] for x in lines(old)) and 'F.linear' in w[239],'implementation')
    summary='records/012625_BatchSize/README.md'
    thirty=numbers('\n'.join(refs(s,'@',summary)))
    need(Counter(pre)==Counter(values(old))and Counter(thirty)==Counter(values(wide)),'reports')
    t5=dict(retained_blobs=len(old),six=stats(values(novel)),six_names=sorted(novel),
        thirty=stats(thirty),double_count_invalid=stats(thirty+pre),alternative_validation_group=stats(values(narrow)),
        validation_config_diff=changes,main_sample=ending(one(s,'0bdd5ee9')),omitted_tokens_if_using_1393=(1770-1393)*8*48*1024)
    s.close()
    s=Shelf('T6')
    expanded=numbers('\n'.join(refs(s,'@',summary)))
    x,y=one(s,'c44090cc'),one(s,'eff63a8c')
    need(x[:633]==refs(s,'d220ebe50e','train_gpt.py') and y[:627]==refs(s,'be98359978','train_gpt.py'),'archive linkage')
    need(len(expanded)==81 and expanded[:30]==thirty and ending(x)['loss'] not in expanded,'expanded')
    need(any('step == 10:' in l for l in x[:633]) and any('warmup_steps = 10' in l for l in y[:627]),'clock')
    t6=dict(printed=stats(expanded),prefix_matches=30,old=ending(x),new=ending(y),old_stack=x[18],new_stack=y[19],
            old_after_10=x[696:698],new_after_10=y[690:692],progress_time=y[2464],synchronized=y[2465],
            observed_ms_gap=ending(y)['ms']-ending(x)['ms'],early_read_understates_ms=ending(y)['ms']-int(re.search(r'train_time:(\d+)ms',y[2464])[1]),
            updates_excluded_using_old_rule=10,excluded_tokens=10*8*48*1024,original_sample_21_loss_among_81=ending(x)['loss'] in expanded)
    s.close()
    return dict(basis="Conditional checks only. Not a list of errors made by participants. One sided nominal t-test against 3.28; arithmetic does not establish independence or causality.",
                T3=dict(stable_code=True,unchanged_first_15_lines=True),
                T4=dict(events=[1310,1318],distinct=stats(pre),repeated_invalid=stats(pre+pre)),T5=t5,T6=t6)
if __name__=='__main__':
    data=reproduce()
    if '--write'in sys.argv:put(REPORT/'archive_checks.json',data)
    print(data['T4'],data['T5']['thirty'],data['T6']['observed_ms_gap'])
