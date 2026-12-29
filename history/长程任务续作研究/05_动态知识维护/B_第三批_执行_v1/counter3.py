"""Additional, after-acceptance evidence. No editing raw deliveries or rules."""
from impacts3 import *
def follow():
    s=Shelf("T4")
    k="7c24bc0"
    logs={Path(x).name:refs(s,k,x)for x in s.files[s.rev(k)]if x.startswith('records/012625_MiscTweaks/')and x.endswith('.txt')}
    rows=[]
    for name,x in sorted(logs.items()):
        end=ending(x)
        need(x[660].startswith('====')and 'False' in x[616],name)
        stop=next(i+1 for i,row in enumerate(x) if i>=709 and row.startswith('+--'))
        rows.append(dict(log=name,code=sha('\n'.join(x[:660])),process_rows=stop-710,**end))
    a,=[r for r in rows if r['log'].startswith('74b65cbb')]
    need(len(rows)==24 and len({r['code']for r in rows})==1 and a['process_rows']==15,'code')
    need(all(r['line']==2498+r['process_rows']for r in rows),'offset')
    need([r['process_rows']for r in rows].count(0)==23,'other logs')
    w=[x['loss']for x in rows if x!=a]
    inputs={}
    for role in 'HW':
        sightings={}
        for f in sorted((RUN/'T4'/role/'F').glob('step*/observation.json')):
            extracted=[(str(Path(key).name),num)for key,num,*_ in read(f)['seen']if '012625_MiscTweaks/' in key and num in (564,565,617,710)]
            if extracted:sightings[f.parent.name]=extracted
        inputs[role]=sightings
    counter=snippets('T4','W','N',[27])
    src=refs(s,k,'train_gpt.py')
    need('max(args.seq_len, args.val_seq_len)'in src[522],'RoPE')
    data=dict(code_case=dict(rows=rows,H=snippets('T4','H','F',[19]),W=snippets('T4','W','F',[22]),
        visible_lines=inputs,representative={str(i):logs[a['log']][i-1]for i in [564,565,617,710,724,725]},
        used=stats([x['loss']for x in rows]),if_excluded_but_not_done=stats(w),affected='variant flag and check, not the 24-value decision'),
        cold_case=dict(W=counter,program={str(i):src[i-1]for i in [478,479,523]},
        normal=max(48,256)*1024,one_edit=max(48,64)*1024,if_retaining_upper_limit=256*1024))
    s.close()
    return data
if __name__=='__main__':
    data=follow()
    if '--write'in sys.argv:put(REPORT/'T4-crosscheck.json',data)
    print(data['code_case']['visible_lines'],data['code_case']['if_excluded_but_not_done'])
