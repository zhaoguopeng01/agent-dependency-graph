"""Review-only. Not imported by either model path."""
from live9 import case
from lifecycle9 import *
from shared_s import pin,put

def examine(t):
    p=HERE/'sol'/tag(t)
    case(t,'write')
    answer=read(p/'result.json')
    mat=read(p/'opening.json')['materials']
    ledger=read(p/'extract.json')
    log=answer['usage']
    require(answer['status']=='submitted' and 0<answer['spent']<=TOTAL,'not delivered')
    require(all(0<c['structured']<=ONE and c['window']==475000 for c in log),'limits')
    require(len(log)==len(list((p/'calls').glob('*/usage.json'))),'calls')
    require(len(set(c['thread'] for c in log))==len(log),'not separate')
    first=next(c for c in sorted((p/'calls').iterdir()) if c.name.endswith('write'))
    require(mat['packet'] in read(first/'request.json')['messages'][0]['content'],'not actually sent')
    require(0<tokens(mat['packet'])==mat['tokens']<=OPEN,'budget')
    raw=desk(t)[0]
    for sid,seq in mat['shown'].items():
        lines=raw.db[sid]['body'].splitlines()
        for n in (seq if seq is not None else range(1,len(lines)+1)):
            require(f'{n}|'+lines[n-1] in mat['packet'],'line mismatch')
    return dict(t=t,pack=mat['tokens'],calls=len(log),partial=ledger['partial'],
                extract=sum(c['input']+c['output'] for c in log if c['role']=='extract'),
                write=sum(c['input']+c['output'] for c in log if c['role']=='write'),
                cost=answer['spent'],remaining=TOTAL-answer['spent'],max_output=max(c['structured'] for c in log),
                original=pin(p/'result.json'),start=pin(p/'opening.json'),model=tr.identity())
if __name__=='__main__':
    t=int(sys.argv[1])
    s=examine(t)
    print(s)
