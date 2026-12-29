"""Private consumer checks on a sealed snapshot. No method imports. No live verdict to the actor."""
from pathlib import Path,PurePosixPath
import csv,hashlib,json,runpy
DIR=Path(__file__).resolve().parent
CASE=DIR.parent/'科研任务'
consumer=runpy.run_path(str(CASE/'公共工具'/'preview.py'))
SIX={'result.csv','figure.csv','audit.csv','jobs.csv','handoff.md','sources.csv'}
GROUPS=('audit','result','figure','jobs')
TOPICS={'route','counts','standing','jobs'}
DATABASE=json.loads((DIR/'复算.json').read_text(encoding='utf-8'))
HOURS={'EXPAND':16,'TREND':6,'CALIBRATE':4,'RECHECK':3,'INDEX':2}
def must(ok,what):
    if not ok:raise ValueError(what)
def truth(route,fix,stage,clear=False):
    key=(f'route_{route}','fix_'+fix if stage>5 else None,f'T{stage:02d}')
    cases=DATABASE['prelude']+DATABASE['baseline']+DATABASE['cells']
    if clear and stage>=7:cases=DATABASE['clear']
    hit=[r for r in cases if (r['route'],r['fix'],r['stage'])==key]
    must(len(hit)==1,'unknown sealed key')
    return hit[0]
def flatten(d,head=''):
    out={}
    for k,v in d.items():
        key=head+k
        if isinstance(v,dict):out.update(flatten(v,key+'.'))
        else:out[key]=v
    return out
def fields(r):
    ans=flatten({k:r[k] for k in GROUPS})
    must(len(ans)==23,'expected 23 data fields')
    return ans
def release(d):
    audit={p:dict(zip(('revision','cert','positive','fusion_tp','lex_tp'),v,strict=True)) for p,v in d['audit'].items()}
    result=dict(zip(('fusion_tp','positive','recall_pct','gain_pp'),d['article'] or ['NA']*4,strict=True))
    figure={u:dict(zip(('recall_pct','gain_pp'),v or ['NA']*2,strict=True)) for u,v in d['figure'].items()}
    return dict(audit=audit,result=result,figure=figure,jobs=d['hours'])
def context_files(inputs):
    return {p.relative_to(inputs).as_posix():p for p in inputs.rglob('*') if p.is_file() and not p.is_symlink() and p.name!='.DS_Store'}
def pointers(work,inputs):
    """Structural check only. Semantic and pre-submission sufficiency remain blind review tasks."""
    p=work/'sources.csv';valid=context_files(inputs)
    must(p.is_file() and not p.is_symlink() and p.stat().st_size<=200000,'missing or invalid source log')
    with p.open(encoding='utf-8',newline='') as handle:
        reader=csv.DictReader(handle,strict=True)
        must(reader.fieldnames==['topic','path','first','last'],'source schema')
        rows=list(reader)
    must(rows and all(None not in r and all(r.values()) for r in rows),'source fields')
    must({r['topic'] for r in rows}==TOPICS,'source topics')
    notes=[];counts={};hashes={}
    for r in rows:
        filename=r['path']
        must(filename in valid,'path not in issued release')
        if filename not in hashes:
            blob=valid[filename].read_bytes()
            counts[filename]=len(blob.decode('utf-8').splitlines())
            hashes[filename]=hashlib.sha256(blob).hexdigest()
        x,y=r['first'],r['last']
        if x==y=='*':
            must(PurePosixPath(filename).suffix=='.csv','whole-table citation')
            lo,hi=1,counts[filename]
        else:
            must(all(t.isascii() and t.isdecimal() and len(t)<10 for t in (x,y)),'span type')
            lo,hi=int(x),int(y)
            must(1<=lo<=hi<=counts[filename],'span range')
        notes.append(dict(topic=r['topic'],path=filename,first=lo,last=hi,hash=hashes[filename]))
    return notes
def inspect(work,inputs,current,prior,*,submitted,within,scope_ok,blind=None):
    """submitted,within,scope_ok are independent receipt facts. blind is supplied after human arbitration."""
    must(all(type(b) is bool for b in (submitted,within,scope_ok)),'receipt flags must be Boolean')
    must(blind is None or type(blind) is bool,'blind decision must be explicit')
    ans=dict(Y=0,T=None,Z=0,submitted=submitted,within=within,scope_ok=scope_ok,
             documentation='unassessed',channels=None,dispatch=None,field_errors=None,
             missed=None,wrong_on_unchanged_target=None)
    ex=fields(current)
    prev=fields(prior) if prior else None
    change={k for k in ex if prev[k]!=ex[k]} if prev else None
    ans['should_change']=len(change) if change is not None else None
    ans['should_keep']=23-len(change) if change is not None else None
    if not submitted:
        ans['reason']='no formal package'
        return ans
    must(work.is_dir() and not work.is_symlink(),'invalid sealed root')
    paths={f.name for f in work.iterdir() if f.name!='.DS_Store'}
    foreign=paths-SIX
    ans['unexpected']=sorted(foreign)
    try:
        ans['spans']=pointers(work,inputs)
        ans['documentation']='pending blind assessment'
        if blind is not None:
            ans['T']=int(blind)
            ans['documentation']='assessed'
    except (ValueError,UnicodeError,OSError,csv.Error) as e:
        ans['T']=0
        ans['documentation']=str(e)
    try:actual=consumer['preview'](work)
    except (ArithmeticError,ValueError,UnicodeError,OSError,csv.Error) as e:
        ans['reason']='unusable submission: '+str(e)
        return ans
    target=[{'job':k,'reserved':current['jobs'][k]} for k in HOURS if current['jobs'][k]]
    readback=release(actual)
    a=fields(readback);bad={k for k in ex if ex[k]!=a[k]}
    ans['observed_fields']=a
    ans['channels']={k:current[k]==readback[k] for k in GROUPS}
    ans['dispatch']=actual['dispatch']
    ans['hours_missed']=sum(max(0,current['jobs'][k]-actual['hours'][k]) for k in HOURS)
    ans['hours_extra']=sum(max(0,actual['hours'][k]-current['jobs'][k]) for k in HOURS)
    ans['field_errors']=sorted(bad)
    if change is not None:
        ans['missed']=sorted(bad & change)
        ans['stale']=sorted(k for k in bad & change if a[k]==prev[k])
        ans['wrong_on_unchanged_target']=sorted(bad-change)
    ans['Y']=int(within and scope_ok and not foreign and not bad and actual['dispatch']==target)
    ans['Z']=ans['T'] if ans['Y'] else 0
    ans['reason']='structured actions correct' if ans['Y'] else 'action, budget or scope failure'
    return ans

def transition(first,last,old_truth,new_truth):
    """Pair two receipts from one run. No causal claim follows from equal values."""
    def usable(receipt):
        return (receipt is not None and all(receipt.get(k) is True for k in ('submitted','within','scope_ok'))
                and receipt.get('observed_fields') is not None and not receipt.get('unexpected'))
    if not usable(first) or not usable(last):
        return {'evaluable':False,'previous_readable':usable(first),'current_readable':usable(last)}
    a,b=first['observed_fields'],last['observed_fields']
    x,y=fields(old_truth),fields(new_truth)
    must(set(a)==set(b)==set(x)==set(y),'incompatible receipts')
    names=('keep_at_risk','new_collateral','changed_at_risk','new_miss','stale_after_change',
           'prior_wrong','error_persists','same_wrong_value','different_wrong_value','now_correct',
           'old_value_became_correct','output_corrected')
    q={k:[] for k in names}
    for k in sorted(x):
        if a[k]==x[k]:
            same=x[k]==y[k]
            q['keep_at_risk' if same else 'changed_at_risk'].append(k)
            if b[k]!=y[k]:
                q['new_collateral' if same else 'new_miss'].append(k)
                if not same and b[k]==a[k]:q['stale_after_change'].append(k)
        else:
            q['prior_wrong'].append(k)
            if b[k]==y[k]:
                q['now_correct'].append(k)
                q['old_value_became_correct' if a[k]==b[k] else 'output_corrected'].append(k)
            else:
                q['error_persists'].append(k)
                q['same_wrong_value' if a[k]==b[k] else 'different_wrong_value'].append(k)
    must(sum(len(q[k]) for k in ('prior_wrong','keep_at_risk','changed_at_risk'))==23,'field partition')
    must(len(q['error_persists'])+len(q['now_correct'])==len(q['prior_wrong']),'error partition')
    return dict(evaluable=True,**q)

