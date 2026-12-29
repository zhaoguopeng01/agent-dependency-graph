"""Preserve the two blind ratings and explicitly adjudicate every non-pass before the next period."""
from audit3 import *
PASS='ok/supported'
ROLES='FSLR'
def pathrel(p):return str(p.relative_to(HERE))
def judgment(tag,decisions):
    final={};todo={};agree=0;both=0
    for role in 'HW':
        for m in (ROLES if role=='H' else ROLES+'N'):
            k=role+m
            a,b=(raw_rating(tag,role,m,j)for j in 'ab')
            file=read(RUN/tag/role/m/'final.json')
            if a.get('empty') or b.get('empty'):
                need(a.get('empty') and b.get('empty') and file['status']!='done',k)
                final[k]=dict(pass_strict=False,content=False,items={},critical=[],status=file['status'])
                continue
            rec={}
            for key in list(keys(role))+['!']:
                if key=='!':x,y=a['critical'],b['critical'];expect=[]
                else:x,y=code(a,key),code(b,key);expect=PASS
                if key!='!':agree+=int(x==y);both+=1
                override=k+'.'+key
                if x!=expect or y!=expect or override in decisions:
                    if override not in decisions:
                        todo[override]=[x,y]
                        val=expect
                    else:
                        val,note=decisions[override]
                        need(len(note)>5,(k,note))
                else:val=expect
                if key=='!':
                    need(isinstance(val,list),k)
                    critical=val
                else:
                    sem,tr=val.split('/')
                    need(sem in ('ok','wrong','missing','unclear') and tr in ('supported','partial','missing','unsupported','unclear','na'),(k,val))
                    rec[key]=val
            so=all(i.startswith('ok/')for i in rec.values()) and not critical
            final[k]=dict(pass_strict=all(i==PASS for i in rec.values())and not critical,content=so,items=rec,critical=critical,status=file['status'])
    if todo:raise ValueError(('adjudicate',todo))
    need(all(k.split('.')[0]in final and k.split('.')[1]in keys(k[0])+'!' for k in decisions),decisions)
    return final,agree,both
def decide(tag,offline):
    confirm()
    prev=previous(tag)
    folder=REPORT/tag
    decisions=read(folder/'ruling.json')
    need(decisions['tag']==tag and len(decisions['finding'])>20 and set(decisions['route'])==set(ROLES+'N'),tag)
    need(all(len(text)>10 for text in decisions['route'].values()),tag)
    for role in 'HW':
        rating=read(QC/(tag+'.'+role+'.full.json'))
        need(digest(JLOCK)==rating['protocol'] and digest(QC/(tag+'.'+role+'.done.json'))==rating['raw'],tag)
        for name,h in rating['files'].items():
            need(digest(JUDGE/tag/role/name[:-1]/name[-1]/'rating.json')==h,name)
    cost=read(folder/'cost.json')
    ratings,agree,both=judgment(tag,decisions['items'])
    combined={m:ratings['H'+m]['pass_strict'] and ratings['W'+m]['pass_strict'] for m in ROLES}
    totals=dict(h=sum(ratings['H'+m]['pass_strict']for m in ROLES),w=sum(ratings['W'+m]['pass_strict']for m in ROLES),
                joint=sum(combined.values()),no_history=int(ratings['WN']['pass_strict']),agree=agree,pairs=both)
    result=dict(tag=tag,totals=totals,answers=ratings,cost=cost['totals'],judges=judge_cost(tag),claim=decisions)
    check_file(folder/'verdict.json',result,offline)
    rows={r['role']+r['method']:r for r in cost['rows']}
    stage=[f'# {tag}　{read(QC/(tag+".H.start.json"))["shelf"]["through"][:10]} 的交接和行动', '',
      decisions['finding'],'','每行是一次独立交接或一次独立工单。表中“未过”包括超预算、内容错误和原件不足，逐项见下方。折叠指发出请求时移出了至少一批查档文字。','',
      '|角色|匿名编号|内容|严格验收|原始词元|请求|折叠|答卷|评读与核查|','|---|---|---|---|---:|---:|---:|---|---|']
    for k,row in rows.items():
        r=ratings[k]
        code_id=row['anonymous']
        src='../../blind/'+tag+'/'+k[0]+'/'+code_id+'.json'
        rd='../../ratings_full/'+tag+'/'+k[0]+'/'+code_id
        marks=[i for i,x in r['items'].items() if x!=PASS]
        st='通过' if r['pass_strict'] else '未过 '+' '.join(marks)
        refs=('['+'原判一]('+rd+'/a/rating.json) · [原判二]('+rd+'/b/rating.json)')if r['status']=='done' else r['status']
        stage.append(f"|{k}|{code_id}|{'通过' if r['content'] else '未过'}|{st}|{row['total']:,}|{row['steps']}|{row['n_folded']}|[原文]({src})|{refs}|")
    stage+=['','H 为交接，W 为工单，F 为自由查档，S 为滚动摘要，L 为分事项记录，R 为原文重读，WN 为不收交接的工单。','',
            '## 旧知识是否影响下一步','']
    for m in ROLES+'N':
        stage.append('- **'+m+'**　'+decisions['route'][m])
    stage+=['','## 原判与裁定','',f'两次匿名评读按内容与出处联合标签完全一致 {agree}/{both} 项。分歧先复核原件，再作裁定。','']
    for k,(val,note) in decisions['items'].items():
        stage.append(f'- **{k}**　{note}　裁定 {val if isinstance(val,str) else ("有严重反证" if val else "无额外严重项")}。')
    if not decisions['items']:stage+=['两次评读均通过且未发现须另改判的项目。']
    stage+=['','[逐份成本](cost.json) · [查阅路径与折叠](exposures.json) · [判定明细](verdict.json) · [统一判据](../../../B_第三批_准备_v1/评审/逐期判据.md)']
    dump(folder/'核查.md','\n'.join(stage)+'\n',offline)
    fs=[QC/(tag+'.'+r+'.'+e+'.json') for r in 'HW' for e in ('start','done','full')]
    fs.extend([HERE/'examine3.py',folder/'locator.json',HERE/'panel3.py',HERE/'judge3.py'])
    if tag=='T1':
        fs.extend([QC/'judges.json',QC/'T1.H.ratings.json',QC/'T1.W.ratings.json'])
        fs.extend(sorted((HERE/'ratings'/tag).rglob('*.json')))
    fs.extend([folder/n for n in ('cost.json','exposures.json','ruling.json','verdict.json','核查.md','harness.json')])
    fs.extend([JLOCK,Path(__file__),HERE/'audit3.py',HERE/'harness_audit.py'])
    for path in [RUN/tag,BLIND/tag,JUDGE/tag]:
        fs.extend(sorted(path.rglob('*.json')))
    receipt=dict(tag=tag,protocol=digest(LOCK),files={pathrel(p):digest(p) for p in fs},previous=prev,qc='cleared')
    check_file(QC/(tag+'.accepted.json'),receipt,offline)
    print(tag,totals,'locked',len(receipt['files']))
if __name__=='__main__':decide(sys.argv[2],sys.argv[1]=='verify')
