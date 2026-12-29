from score6 import mark
from base6 import *
def contrast():
    base=read(ROOT/'scores.json')
    p=read(ROOT/'prediction.lock.json')
    log=base['items']['position']+base['items']['hidden']
    sizes=mark(log,['G5','r1','seed','G6'])
    scopes={}
    for unit in ('position','hidden'):
        rows=base['items'][unit]
        x=Counter()
        for r in rows:
            if r['G6'] and not r['seed']:x['by_relation']+=1
            if r['decision']=='未识别':x['unparsed']+=1
            if r['label'] in ('应复查','不确定'):
                if not r['G5'] and r['G6']:x['recovered']+=1
                if not r['G6']:x['missing']+=1
        scopes[unit]=dict(x)
    match={'adjacent':Counter(),'separated':Counter(),'backward':Counter(),'across_block':Counter(),'in_block':Counter()}
    for x in base['relations']:
        if not x['certain']:continue
        f=p['positions'][str(x['k'])]['analysis']['frames']
        idx={d['key']:i for i,d in enumerate(f)};i=idx[x['src']];j=idx[x['dst']]
        for label in (['adjacent' if abs(i-j)==1 else 'separated','across_block' if f[i]['block']!=f[j]['block'] else 'in_block']+(['backward'] if i>j else [])):
            match[label]['n']+=1
            match[label]['hit']+=int(x['G6'])
    stats=Counter()
    for k in TRIALS:
        sample=p['positions'][str(k)];frames=sample['analysis']['frames']
        stats.update(sample['locators'])
        stats['slots']+=len(frames)
        stats['clauses']+=sum(len(f['atoms']) for f in frames)
        stats['hits']+=sum(bool(f['refs']['align'] or f['refs']['mentions']) for f in frames)
    return dict(aggregate=sizes,delta=scopes,distance=match,stats=stats)
if __name__=='__main__':
    r=contrast();put(ROOT/'contrast.json',r)
    print(r['aggregate'],r['distance'],r['stats'])
