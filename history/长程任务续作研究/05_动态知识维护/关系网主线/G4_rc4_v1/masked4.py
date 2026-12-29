from run4 import *
import secrets
REV=P/'review'
def export(batch):
    mapping=REV/(batch+'.key.json');masked=REV/(batch+'.json')
    groups=defaultdict(list)
    work={}
    for k in BATCH[batch]:
        data=run_step(k,False)
        for a,row in data.items():
            key=row['request']
            groups[key].append([k,a])
            s=dict(任务=row['case'],期次=row['t'],原件委托及旧稿=row['input'],实际交付=row['work'])
            if key in work:assert s==work[key]
            work[key]=s
    if not mapping.exists():
        salt=secrets.token_hex(32)
        put(mapping,{sha(salt+x)[:10]:v for x,v in groups.items()})
    keys=read(mapping)
    assert sorted(keys.values())==sorted(groups.values())
    data={}
    for code,y in sorted(keys.items()):
        key=next(z for z,v in groups.items() if y==v)
        data[code]=work[key]
    if not masked.exists():put(masked,data)
    assert data==read(masked)
    return keys
if __name__=='__main__':
    for batch in sys.argv[1:]:print(batch,len(export(batch)))
