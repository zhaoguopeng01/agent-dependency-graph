"""Post hoc diagnosis of the fixed evaluation reference lists. No model or answers."""
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from collect import need,save
from cite import rubric,parse
from shelf import ReleaseShelf,byline

def position(s,part):
    # Require whole lines with exact spacing, in order, including empty lines.
    i=('\n'+s+'\n').find('\n'+'\n'.join(part)+'\n')
    if i<0:return None
    start=s[:i].count('\n')+1
    need(byline(s)[start-1:start-1+len(part)]==part,'alignment')
    return start

def details(p):
    shelf=ReleaseShelf(p,2)
    old=[v for v in shelf.versions if v not in shelf.new]
    a,b=rubric(p,1),rubric(p,2)
    need(set(a)==set(b),p)
    for k,val in b.items():
        refs=[]
        for loc in val['refs']:
            v,f,lo,hi=parse(loc)
            lines=byline(shelf.files[v+'/'+f])
            need(1<=lo<=hi<=len(lines),(p,loc))
            target=lines[lo-1:hi]
            need(any(s.strip() for s in target),(p,loc))
            matches={}
            for v0 in old:
                key=v0+'/'+f
                s=shelf.files.get(key)
                if not isinstance(s,str):continue
                n=position(s,target)
                if n is not None:matches[v0]=dict(first_line=n,whole_file=shelf.hashes[key]==shelf.hashes[v+'/'+f])
            refs.append(dict(ref=loc,stage=2 if v in shelf.new else 1,at_target=v==shelf.current,exact_prior=matches))
        yield dict(project=p,key=k,name=val['name'],role=val['change'],all_target=all(r['at_target'] for r in refs),
                   all_since=all(r['stage']==2 for r in refs),paths=len(set(parse(r['ref'])[1] for r in refs)),references=refs)

def main():
    rows=[x for p in ['P1','P2','P3'] for x in details(p)]
    def stats(xs):
        refs=[r for x in xs for r in x['references']]
        return dict(tasks=len(xs),all_target=sum(x['all_target'] for x in xs),all_since=sum(x['all_since'] for x in xs),
                    multi_path=sum(x['paths']>1 for x in xs),n_ranges=len(refs),n_unique=len(set(r['ref'] for r in refs)),
                    n_same_span=sum(bool(r['exact_prior']) for r in refs),
                    n_same_file=sum(any(t['whole_file'] for t in r['exact_prior'].values()) for r in refs))
    table={p:stats([x for x in rows if p in ('all',x['project'],x['role'])]) for p in ('P1','P2','P3','keep','update','all')}
    save(root/'checks/reference_age.json',dict(
        scope='只查次期事先列举的参考行段，按事项内的引用出现计，未跨事项去重。比较同相对路径、逐行逐字连续匹配，含空行，允许行号移动。每个首期版本列出最早匹配行。日期按版本入库，不按知识生效。多处参考可互为替代，不等于必须同读。重复片段不等于结论有效，差异不等于改变判断。',summary=table,items=rows))
    for k,v in table.items():print(k,v)
if __name__=='__main__':main()
