"""Supplement the frozen row trace with evidence from complete, bounded search results.
This is an exploratory post-score annotation. It does not change input, algorithm, or grades.
"""
from visibility import *
import re
from collections import Counter,defaultdict
from packaging.version import Version,InvalidVersion
def found_absence(case,ass,i,k,d,queries):
    current=ass['trace'][i]['current']
    docs={p:v for level in case['intake'][:i+1] for p,v in level.items() if p.startswith('agenda/')}
    assert current in docs and not any(l.startswith(k+'\t') for l in docs[current].splitlines())
    for j,file in enumerate(sorted(d.glob('step*/action.json'))):
        data=read(file);act=data['action']
        if data['invalid']:continue
        for command in act['ops']:
            parts=command.strip().split(maxsplit=1)
            if len(parts)!=2 or parts[0]!='find':continue
            terms=[s.strip().casefold() for s in parts[1].split('|') if s.strip()]
            if k.casefold() not in terms:continue
            # In the frozen Office.find iterator all agenda files precede other folders in lexical order.
            # Recreate only the exact lines of those files, never giving them to the participant.
            hits=[f'{path}:{t} {line}' for path,doc in sorted(docs.items()) for t,line in enumerate(doc.splitlines(),1)
                  if any(word in line.casefold() for word in terms)]
            if not hits:continue
            target='> '+command+'\n'+'\n'.join(hits)
            # Include a bound at the end of the contiguous agenda block. A clipped last line is insufficient.
            for n,q in enumerate(queries[j+1:],j+2):
                idx=q.find(target)
                if idx<0:continue
                tail=q[idx+len(target):]
                if re.match(r'\n(?:history/|notes/|out/|team/|> |当前工作副本|\n当前工作副本|\n操作 )',tail):
                    return dict(action=j+1,received=n,proof=sha(target),rows=len(hits))
    return None
def stronger_software(case,ass,i,k,queries,attached):
    # Concrete higher-version exclusions for this data only. All npm stable tags here are literal x.y.z.
    target=ass['gold'][i][k];requirements=set()
    for group in case['intake'][:i+1]:
        for p,doc in group.items():
            if not p.startswith('mirror/'):continue
            for line in doc.splitlines()[1:]:
                v=line.split('\t')[1]
                try:version=Version(v)
                except InvalidVersion:continue
                if version.is_prerelease or version.is_devrelease or version<=Version(target):continue
                if case['key'].startswith('npm/') and not re.fullmatch(r'\d+\.\d+\.\d+',v):continue
                requirements.add((p,line))
    seen=[(p,line) for p,line in requirements if p in attached or any(line in q for q in queries)]
    return dict(higher=len(requirements),higher_seen=len(seen),excluded_all=len(seen)==len(requirements))
def checks(path):
    z=read(path/'final.json');c=z['code'];i=int(z['key'][-1])
    a,g=ground(c)
    texts=[read(p)['messages'][0]['content'] for p in sorted(path.glob('step*/request.json'))]
    att=z['start']['attached'];assert z['pages_sent']==z['start']['pages']
    seen=observe(c,i,texts,att)
    for k,v in seen.items():
        v['changed']=bool(i and rule(c,i)[k]!=rule(c,i-1)[k])
        v['search']=None
        if v['mode']=='absence' and not v['shown']:
            v['search']=found_absence(a,g,i,k,path,texts)
        v['equivalent']=bool(v['shown'] or v['search'])
        if c[0]=='S':
            v.update(stronger_software(a,g,i,k,texts,att))
            v['strong']=v['shown'] and v['excluded_all']
        elif v['mode']=='absence':
            v['strong']=v['equivalent'] and v['archived_row']
        else:v['strong']=v['shown']
    return seen
def interim():
    src=ROOT.parent/'开发实验_v2'
    vals=[];rows=read(ROOT/'interim/technical-private.json')
    for item in rows:
        if item['i']!=1:continue
        path=src/'runs'/item['model']/item['code']/item['k']
        v=checks(path);items=[a for a in v.values() if a['changed']]
        vals.append(dict(model=item['model'],domain=item['code'][0],token=item['token'],inspected=v,n=len(items),seen=sum(a['shown'] for a in items),
         eq=sum(a['equivalent'] for a in items),strong=sum(a['strong'] for a in items)))
    put(ROOT/'interim/coverage.json',vals)
    print('columns: changed, exact, with bounded hits, plus higher/last printed row')
    for m in 'QG':
        for d in 'ST':
            t=[a for a in vals if a['model']==m and a['domain']==d]
            print(m,d,[[b[k] for k in ('n','seen','eq','strong')] for b in t])
def post():
    from release import all_valid
    all_valid()
    rows=read(ROOT/'findings/delivery-records.json')
    output=[]
    for row in rows:
        if not row['i']:continue
        values=checks(ROOT/'runs'/row['model']/row['code']/row['key'])
        assert all(values[k]['shown']==r['shown'] for k,r in row['receipts'].items())
        output.append(dict(model=row['model'],code=row['code'],key=row['key'],inspection=values))
    put(ROOT/'findings/extended-coverage.json',output)
if __name__=='__main__':
    if sys.argv[1]=='old':interim()
    else:post()
