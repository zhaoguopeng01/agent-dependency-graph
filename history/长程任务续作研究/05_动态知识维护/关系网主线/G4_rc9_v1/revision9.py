"""Post-diagnostic rc9.r1 only. Preserve every delivered line. An incomplete
table, unresolved evidence and a speculative interpretation never confer authority.
"""
from review9 import *
from query9 import Delivery9
from retrieval_s import Desk

def blocks(lines):
    def kind(line):
        l=line.strip()
        if l.startswith('|') and l.count('|')>=3:return '|'
        if l.startswith('+') and re.fullmatch('[+ =:-]+',l):return '|'
        if l.count('\t')>=2:return 'tab'
        return ''
    pos=0
    while pos<len(lines):
        k=kind(lines[pos]);start=pos;pos+=1
        if not k:continue
        while pos<len(lines) and kind(lines[pos])==k:pos+=1
        cells=[n for n in range(start+1,pos+1) if re.search(r'[^\W_]',lines[n-1])]
        if len(cells)>=2:yield cells

def whole_tables(z,x,limit=OPEN):
    """Protect contiguous tables in an excerpt. Add all gaps together, or expose
    the missing locations on a separate queue. Never evict unrelated evidence."""
    y=deepcopy(x);before=x['packet']
    require(tokens(before)<=limit,'original over budget')
    offers=[]
    for i,ns in x['shown'].items():
        if ns is None:continue
        d=z.db[i];require(d['utc']<=z.epoch,'future archive')
        version=sha(fmt([d['title'],d['body']]))
        require(x.get('versions',{}).get(i,version)==version,'version mismatch')
        for seq in blocks(d['body'].splitlines()):
            missing=sorted(set(seq)-set(ns))
            if missing and set(seq)&set(ns):
                extra='\n同表补行 · 版本 '+version[:12]+'\n'+z.render({i:missing})
                offers.append((i not in z.now,tokens(extra),i,missing,extra))
    accepted=[];pending=[]
    for _,_,i,missing,extra in sorted(offers):
        if tokens(y['packet']+extra)>limit:
            pending.append([i,missing]);continue
        y['packet']+=extra
        y['shown'][i]=sorted(set(y['shown'][i])|set(missing))
        accepted.append([i,missing])
    if pending:
        notice='\n另有未附全表，查 READ '+' '.join(sorted({i for i,_ in pending}))
        if tokens(y['packet']+notice)<=limit:y['packet']+=notice
    y.update(tokens=tokens(y['packet']),added=accepted,partial_tables=pending)
    # Pre-extension coverage metadata remains a conservative lower bound.
    require(y['packet'].startswith(before) and y['tokens']<=limit,'changed earlier evidence')
    return y

def intake(z,g,raw,view,decisions=()):
    """Supplement missing signals but do not convert them into approved evidence.
    Candidate fragments are a queue for review, not new facts or confirmed edges."""
    job=queue(z,g,raw,view)
    rows,edges,checks=hydrate(z,g,raw,view)
    # A retrieval receipt is NEVER a semantic approval. Recompute tickets using
    # current proposals and prior state, and only then consume a trusted ruling.
    audit=adjudicate(z,job,decisions)
    hold=set(audit['pending'])
    for k in hold&rows.keys():rows[k]['state']='pending'
    for k,v in audit['reviews'].items():
        if v['decision']!='supported':continue
        require(k in rows,'missing proposal')
        proposal=next(c for c in raw['changes'] if c['key'].strip()==k)
        pins,errors=anchors(proposal['evidence'],z)
        require(not errors and pins and proposal['state']=='valid' and k in g.table
            and all(i in g.table[k]['pins'] and set(ns)<=set(g.table[k]['pins'][i])
                    for u in job['units'] if u['key']==k for i,ns in u['missing'].items()),
            'cannot authorize different or unverified source')
        rows[k].update(pins=pins,evidence=proposal['evidence'],state='valid',review_ticket=v['ticket'])
        # Even a supported claim cannot silently change its old dependency groups.
        if v.get('rule_review') and v.get('prior_requires')==g.rules.get(k):
            rows[k].update(rule_review=v['rule_review'],prior_requires=v['prior_requires'])
    signals=[s for r in rows.values() if (s:=separate(r))]
    update=g.advance(z.epoch,[z.db[i] for i in z.new],rows,edges)
    return dict(change=update,checks=checks,queue=job,audit=audit,unverified=sorted(hold),fragments=signals)

def screened_plan(z,g):
    """New projects may supply explicit machine-verified events via Graph9.advance.
    Here only exact reprints or identical source+body from the same origin can skip semantic review."""
    changed=[]
    for i in z.new:
        r=z.db[i]
        require(r['utc']<=z.epoch,'future item')
        sig=sha(fmt([r['title'],r['body']]))
        if i in g.bank.docs and g.bank.docs[i]['version']!=sig:raise ValueError('changed source id')
        if (r.get('origin') or i,sig) not in g.bank.origin:changed.append(i)
    if not changed:
        return dict(tasks=[],keys=[],hits=[],sources={},partial=[],omitted=[],frontier=[],skip='no new content')
    return plan(z,g)

def candidates(t):
    z,a,_=desk(t);g,d=historical(t)
    p=screened_plan(a,g)
    raw,view=accepted(t)
    x=intake(z,g,raw,p['sources'])
    job=x['queue']
    return dict(t=t,gaps=len(job['units']),lines=job['proof'],tokens=job['tokens'],read=sum(u['read'] for u in job['units']),
                unverified=x['unverified'],fragments=[f['original'] for f in x['fragments']])
def improve(t):
    root=HERE/'sol'/tag(t)
    z,a,_=desk(t)
    before=read(root/'opening.json')['materials']
    y=whole_tables(a,before)
    return dict(t=t,before=tokens(before['packet']),after=y['tokens'],added=y['added'],pending=y['partial_tables'],sha=sha(y['packet']))

class GuardedGraph9(Graph9):
    """A normal model proposal cannot revoke inherited authority constraints.
    A separately authorized redefinition must use a new ID and retain lineage."""
    def advance(self,epoch,docs,rows,rules):
        secure=deepcopy(rows)
        for k,row in secure.items():
            require(row.get('time','')<=epoch,'future claim')
            prior=self.table.get(k,{})
            for field in ('from','until','purposes','authority','reads'):
                if field in prior:
                    require(row.get(field,prior[field])==prior[field],'replace restriction with a separate version')
                    row[field]=deepcopy(prior[field])
            if 'purposes' in row:
                require(isinstance(row['purposes'],list) and all(isinstance(x,str) and x.strip() for x in row['purposes']),'purpose list')
        return super().advance(epoch,docs,secure,rules)

def old_use_conflicts(z,g):
    """Separate a still reportable observation from an unverified old action.
    Only explicit citation and an adverse change are grounds for a review flag."""
    adverse=re.compile(r'\b(?:ruled out|unrelated|withdrawn|retracted|erroneous|invalidate[ds]?)\b|撤回|废止|已排除',re.I)
    todo={}
    for i,doc in z.db.items():
        if doc['utc']>z.epoch:raise ValueError('future item')
        for para in re.split(r'\n\s*\n',doc['body']):
            if not adverse.search(para):continue
            refs=set(re.findall(r'(?<!\d)\d{5}(?!\d)',para))&set(z.db)
            # A background reference in a paragraph denying association does not
            # rescind the event it cites. Require an explicit target in the title.
            if not adverse.search(doc['title']):continue
            refs&=set(re.findall(r'(?<!\d)\d{5}(?!\d)',doc['title']))
            for k in sorted(g.affected(refs,())):
                r=g.table[k]
                if r['state']=='valid' and doc['utc'][:10]>r['time'][:10] and r['use']:
                    todo.setdefault(k,[]).append(i)
    return todo

def purpose_guard(z,g):
    flags=old_use_conflicts(z,g)
    def check(k,purpose):
        answer=g.resolve(k,purpose)
        if k in flags and answer['state']=='valid':
            answer.update(use='此条原始记录仅供追溯。旧行动建议暂停自动沿用，核对 '+','.join(flags[k])+' 后决定。')
        return answer
    return flags,check

def guarded_read(d,z,g,changed,task,limit=OPEN):
    flags,check=purpose_guard(z,g)
    v=d.query(z,g.table,g.rules,changed,task,limit=limit,resolve=check)
    packet=whole_tables(z,v,limit)
    packet['old_use_review']=flags
    return packet

class Pipeline:
    """rc9.r1 application entry point. Accept either actual metered model outputs
    or explicitly logged offline proposals. Never reuse a development score."""
    def __init__(self,g=None,d=None):
        self.g=g if g is not None else GuardedGraph9()
        require(isinstance(self.g,GuardedGraph9),'use guarded checkpoint')
        self.d=d if d is not None else Delivery9()
    def prepare(self,z):
        require(z.epoch>self.g.epoch,'stale or duplicate task')
        return screened_plan(z,self.g)
    def apply(self,z,raw,p,partial,decisions=()):
        require(z.epoch>self.g.epoch,'stale or duplicate task')
        require(fp(p)==fp(self.prepare(z)),'source routing drift')
        result=intake(z,self.g,raw,p['sources'],decisions)
        changed=result['change']['changed']
        warning='自动维护有未完成项，请核对本期原件。\n' if partial else ''
        gaps=[*p['omitted'],*p['partial']]
        if gaps:warning+='维护未读全的材料编号 '+fmt(gaps)+'。查档不受此限制。\n'
        if result['unverified']:warning+='补查后仍待核的事项 '+str(len(result['unverified']))+' 项。\n'
        if tokens(warning)>OPEN//4:warning='自动资料不齐，查目录和原件。\n'
        pack0=guarded_read(self.d,z,self.g,changed,z.words,OPEN-tokens(warning)-3)
        pack0['packet']=warning+pack0['packet'];pack0['tokens']=tokens(pack0['packet'])
        require(pack0['tokens']<=OPEN,'packet')
        return result,pack0
    def run(self,z,bill,folder):
        p=self.prepare(z)
        raw,issue,partial=maintenance(p,bill)
        if issue:return dict(status=issue,delivered=False)
        info,pack0=self.apply(z,raw,p,partial)
        flags,resolver=purpose_guard(z,self.g)
        note=self.d.enable(z,self.g.table,self.g.rules,set(info['change']['changed']),resolver)
        session=Session(z,pack0['packet'],{'notes':WRITE_NOTE+'\n'+note})
        status,files=session.run(bill)
        result=dict(status=status,files=files,log=session.log)
        receipt=register(self.d,z,self.g,pack0,result,folder,True)
        return dict(result=result,receipt=receipt,delivered=receipt[0]['accepted'],
                    intake=info,materials=pack0,usage=bill.logs,partial=partial)
