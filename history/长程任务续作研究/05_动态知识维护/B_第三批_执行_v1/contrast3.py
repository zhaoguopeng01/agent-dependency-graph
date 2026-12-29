"""Supplemental cross-source check. Does not alter scores or execute outside source code."""
from impacts3 import *
from statistics import mean
def attribution():
    s=Shelf("T5")
    v='ca81d64'
    prefix='records/012625_MiscTweaks/old-train-seqlen--new-val-seqlen--'
    summary={}
    scripts=[]
    for group in ('old','new'):
        matched={}
        for path in sorted(s.files[s.rev(v)]):
            if path.startswith(prefix+group+'-fp8-scales/') and path.endswith('.txt'):
                rows=refs(s,v,path)
                m=re.search(r'^step:1393/1393 val_loss:([0-9.]+) train_time:(\d+)ms',rows[2091])
                need(m is not None and not rows[633] and rows[634].startswith('===='),path)
                matched[path]={'loss':float(m[1]),'time_ms':int(m[2]),'program':sha('\n'.join(rows[:633]))}
                if len(matched)==1:scripts.append(rows[:633])
        need(len(matched)==6 and len({x['program']for x in matched.values()})==1,group)
        losses=[x['loss']for x in matched.values()]
        summary[group]=dict(data=matched,stats=stats(losses),mean_ms=mean(x['time_ms']for x in matched.values()))
    diffs={str(i):[x,y]for i,(x,y)in enumerate(zip(*scripts),1)if x!=y}
    need(list(diffs)==['357'],diffs)
    early=read(RUN/'T4/H/F/final.json')['notes']
    visible={}
    for r in 'HW':
        search=[]
        for fn in sorted((RUN/'T5'/r/'F').glob('step*/observation.json')):
            hit=[i for k,i,*z in read(fn)['seen']if '74b65cbb' in k]
            if hit:search.append([fn.parent.name,hit])
        visible[r]=search
    msg=s.events[1335]['body'].splitlines()[35]
    need('64*1024' in msg and 'slightly' in msg,msg)
    rebuttal=dict(archive_header=v,event1336_line36=msg,code_delta=diffs,trial=summary,
        figure=s.files[s.current]['records/012625_BatchSize/ablations.png'],
        handoffs={m:snippets('T5','H',m,[i])for m,i in zip('FSLR',(18,18,18,25))},
        orders={m:snippets('T5','W',m,ix)for m,ix in zip('FSLR',([23,27],[32,37],[23],[20,26]))},
        note='Conditional comparison at fixed 64K train and 256K validation only. No assumption of paired seeds, identical hardware or statistical significance.')
    word='74b65cbb'
    i=early.index(word)
    extra=dict(T4_notes=early[max(0,i-32):i+70],T5_h=snippets('T5','H','F',[17]),T5_w=snippets('T5','W','F',[33]),
               T5_same_file_lines_retrieved=visible,
               T5_mean_qualifiers={r+m:snippets('T5',r,m,[i])for r,m,i in [('H','S',16),('W','S',36),('H','L',17),('W','L',37)]})
    s.close()
    return dict(contrast=rebuttal,following=extra)
if __name__=='__main__':
    v=attribution()
    if '--write' in sys.argv:put(REPORT/'T5-contrast.json',v)
    print({k:(t['mean_ms'],t['stats'])for k,t in v['contrast']['trial'].items()},v['following']['T5_same_file_lines_retrieved'])
