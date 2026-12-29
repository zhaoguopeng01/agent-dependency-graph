from cw_scan import *
from difflib import SequenceMatcher
def all_docs():
 raw=collections.defaultdict(list)
 for u,d in tasks():
    for c in d['reference_document_changes']:
        raw[u].append((d['task']['block_index'],d['task']['time_start'],d['task']['time_end'],c['doc_id'],c.get('before_markdown') or '',c.get('after_markdown') or ''))
 out={}
 for i,u in enumerate(sorted(raw)):
    ids={};seq=[]
    for k,dt,fin,x,a,b in sorted(raw[u]):
        if x not in ids:ids[x]='doc%02d'%(len(ids)+1)
        seq.append((k,dt,fin,ids[x],a,b))
    out[i]=seq
 return out
def lines(s):return [l.strip() for l in s.splitlines() if l.strip()]
def num(s):return re.findall(r'[0-9]+(?:\.[0-9]+)?',s)
def form(s):return re.sub(r'\s+','',re.sub(r'[0-9]+(?:\.[0-9]+)?','@',s))
def interesting(s):return (len(s)>6 and len(s)<198 and len(form(s))>=6 and num(s) and not re.search(r'@|://|/home|/mnt|[a-z0-9]{14,}',s))
if __name__=='__main__':
 data=all_docs()
 for i,rec in data.items():
    print('user',i)
    T=collections.defaultdict(dict);N=0;E=0;P={}
    for k,dt,end,x,a,b in rec:
        if x in P and P[x]!=a:E+=1
        P[x]=b
        A={form(l):l for l in lines(a) if interesting(l)}
        B={form(l):l for l in lines(b) if interesting(l)}
        for j in A.keys()&B.keys():
            if num(A[j])!=num(B[j]):
                N+=1
                T[x,j][k]=(A[j],B[j])
    print('events',len(rec),'mismatch',E,'changes',N,'distinct',len(T))
    for (x,j),h in sorted(T.items(),key=lambda q:(-len(q[1]),q[0]))[:4]:
        print(x,len(h),str(list(h)[:8]),next(iter(h.values()))[0][:82],'->',list(h.values())[-1][1][:62])

