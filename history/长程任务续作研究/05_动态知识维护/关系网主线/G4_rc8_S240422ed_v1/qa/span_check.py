"""Read-only exception check. Never change archived labels or text. No non-blank mismatches allowed."""
from pathlib import Path
import sys
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
from shared_s import *
from state_s import Desk,anchors,parsed
from copy import deepcopy
def strict(t,m,key,row,z):
    pins,errors=anchors(row['evidence'],z)
    if not errors:
        assert pins==row['pins'];return pins,[]
    assert m in ('G','H') and row['state']=='pending'
    now=next(i for i in range(1,t+1) if read(P/'archive'/(tag(i)+'.json'))['through']==row['time'])
    at=Desk(now,*sources(now),history(now,m),z.words)
    original=read(stage(now)/m/'handoff.json')
    assert original['opening'] and original['desk']==at.visible
    supplied=original['extraction']['older']|original['extraction']['current']
    changes=[]
    for receipt in table(now,m)['model']:
        if receipt['role']=='write':break
        assert receipt['structured']<=ONE
        raw=read(next((stage(now)/'calls'/receipt['key']).glob('try*/answer.json')))['raw']['choices'][0]['message']['content']
        changes+=json.loads(raw)['changes']
    item,=[c for c in changes if c['key'].strip()==key]
    rows,_,blocked=parsed(at,dict(changes=changes),supplied)
    assert rows[key]==row and any(k==key for k,why in blocked)
    prior,problems=anchors(item['evidence'],at)
    allowed={k:v for k,v in prior.items() if k in supplied and (supplied[k] is None or set(v)<=set(supplied[k]))}
    assert problems or prior!=allowed
    assert allowed==row['pins']
    nonempty={};blanks=[]
    for k,seq in allowed.items():
        assert at.db[k]==z.db[k]
        lines=at.db[k]['body'].splitlines()
        keep=[]
        for n in seq:
            assert 1<=n<=len(lines)
            if lines[n-1].strip():keep.append(n)
            else:
                # Require a real nonempty span in the original received answer.
                assert any(n in anchors([link],at)[0].get(k,[]) and '-' in link for link in item['evidence'])
                blanks.append(f'{k}:{n}')
        assert keep
        nonempty[k]=keep
    assert nonempty==pins and sorted(errors)==sorted(blanks) and len(blanks)>0
    return allowed,blanks

def test():
    rejected=0;source=[]
    for m in ('H','G'):
        z=Desk(3,*sources(3),history(3,m),read(P/'archive/brief.json')['task'])
        for key,row in read(stage(3)/m/'state.json')['table'].items():
            pins,blanks=strict(3,m,key,row,z)
            if not blanks:continue
            source.append((m,key,blanks))
            for f in ['grant','unseen','extra','out','without_ref','false_pin']:
                r=deepcopy(row)
                if f=='grant':r['state']='valid'
                elif f=='extra':r['evidence'].append(blanks[0])
                elif f=='unseen':r['evidence'].append('99999:1')
                elif f=='out':r['evidence'].append('36273:900')
                elif f=='without_ref':r['evidence'].remove(blanks[0])
                else:r['pins'][next(iter(r['pins']))].append(9999)
                try:strict(3,m,key,r,z)
                except (AssertionError,ValueError,KeyError):rejected+=1
                else:raise ValueError((m,key,f))
    assert len(source)==6 and rejected==36
    print('pending-only original spans',len(source),'rejected',rejected,'blank occurrences',sum(len(v) for a,k,v in source))
if __name__=='__main__':test()
