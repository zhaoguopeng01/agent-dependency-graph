"""Cross-check downstream evidence and allocate actual charges without double counting."""
from combine_e import *
def display(r):
 n,p,m=r['period'],r['project'],r['arm']
 z=folder(n,p,m)
 st=get(z/'start.json')
 return [*st['evidence'],*(doc for s in get(z/'steps.json')for doc in s['received'])]
def main():
 meta=[];issues=[];index=[]
 for n in range(1,7):
  for r in allrows(n):
   p,m=r['project'],r['arm'];st=get(folder(n,p,m)/'start.json')
   start=st['evidence'];all_docs=display(r)
   sol=r['answer'];rows={q['event']:q for q in sol['rows']}
   for k,gold in standards(p,n).items():
    def assess(ds):
     def supported(f,x):
      for y in ds:
       if y.get('id')!=x:continue
       if 'body'in y and not y.get('continued'):return True
       if 'lines'in y:return True
       if 'extract'in y:
        groups={'map':['map'],'kindref':['class'],'authority':['status','search'],'search':['extra'],'position':['pos']}[f]
        if any(a in y['extract'] for a in groups):return True
      return False
     return [f for f in refs[p]if f!='external'and gold[f]!='-'and not supported(f,gold[f])]
    before,after=assess(start),assess(all_docs)
    cand=rows.get(k,{})
    all_seen={q[0]for q in st['inbox'][k]}
    names=[v for v in re.findall(r'\d{5}',cand.get('external','-'))]
    outside=[i for i in names if i not in all_seen]
    c=code(r);meta.append(dict(n=n,p=p,arm=m,code=c,event=k,initial=int(not before),missing=' '.join(before),final=int(not after),after=' '.join(after),unseen_external=' '.join(outside),submitted_external=cand.get('external',''),target_external=gold['external']))
    if after or outside:issues.append((n,p,m,k,after,outside))
 csvsave('summary/support.csv',meta);print('evidence checks',issues)
 for m in M:
  z=[e for e in meta if e['arm']==m];print(m,len(z),sum(q['initial']for q in z),sum(q['final']for q in z))
 for n in range(1,7):
  for p in ('gw','ic'):
   cards=[]
   for m in M:
    f=folder(n,p,m);r=get(f/'result.json');rel=str(f.relative_to(P))
    cards.append(f"[{m} 交付]({rel}/result.json) · [资料]({rel}/start.json) · [回查]({rel}/steps.json)")
   index.append('| '+str(n)+' | '+p.upper()+' | '+str(len(standards(p,n)))+' | '+' | '.join(cards)+' |')
 text='# 交接索引\n\n[总报告](00_阶段把关.md) · [逐行答案与参考](summary/units.csv) · [证据可见性](summary/support.csv) · [评阅记录](summary/marks.csv) · [逐单用量](summary/bill.csv)\n\n每行对应同一班次及项目。交付包含当前表、实际建议及本组累积状态，资料含历史与开局材料，回查含其后主动读取的原文。S 自主，B 编号加权检索，L 首末件，F 分字段平铺，G 按字段维护。建议先打开第 5 期 GW 的 S 和 G，对照第 1 期 IC 的 B 和 G。\n\n| 期 | 项目 | 行 | S | B | L | F | G |\n|---:|---|---:|---|---|---|---|---|\n'+'\n'.join(index)+'\n'
 seal('03_逐单核查.md',text.encode())
if __name__=='__main__':main()
