"""Pre-run checks owned by the host. This module never reads arm results or scores."""
from pathlib import Path
from hashlib import sha256
import json
import re
import unicodedata as ud

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REGISTRY = HERE / 'cases.json'
REGISTER_PIN = 'd21cbfc20bbf7dc9599baff51c6aa497af5cddb463de9a970c98b3d9bc87e18b'
REGRESSION = 'S240422ed'
VETO = ('s240422ed', 'bloom')
EVIDENCE = ('timeline','reuse','impact','short_search','retained','duties','evaluation','review')

def need(cond, msg):
    if not cond:
        raise ValueError(msg)

def pin(v):
    return sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),
                             allow_nan=False).encode()).hexdigest()

def filepin(f):
    return sha256(f.read_bytes()).hexdigest()

def norm(s):
    return re.sub(r'[\W_]+','',ud.normalize('NFKC',s).casefold())

def snapshot(task,files):
    return pin([task,{k:sha256(v.encode()).hexdigest() for k,v in files.items()}])

def registry():
    need(filepin(REGISTRY)==REGISTER_PIN, 'review register changed')
    return json.loads(REGISTRY.read_bytes())

def text(x):
    return type(x) is str and bool(x.strip())

def fixed(loc):
    """Every locator binds the full source and its nonempty cited interval."""
    path=(ROOT.parent / loc['path']).resolve()
    need(path.is_relative_to(ROOT.parent) and path.is_file() and
         filepin(path)==loc['sha256'], 'missing or revised source')
    lines=path.read_text().splitlines()
    lo,hi=loc['lines']
    need(type(lo) is type(hi) is int and 1<=lo<=hi<=len(lines)
         and ''.join(lines[lo-1:hi]).strip(), 'unresolved locator')

def evaluate(c):
    """Strict extension of controls9.gate. Invalid/incomplete submissions fail closed.
    The host registers source judgments, never self-awarded flags from a test arm.
    """
    misses=[]
    def check(ok, key):
        if not ok: misses.append(key)
    need(type(c['snapshots']) is list and type(c['events']) is list, 'malformed timeline')
    n=len(c['snapshots'])
    check(n>=4 and len(set(c['snapshots']))==n and all(re.fullmatch('[a-f0-9]{64}',s)
          for s in c['snapshots']) and c['continuous'] is True, 'continuous_history')
    def stage(t): return type(t) is int and 1<=t<=n
    def size(k): return type(k) is int and k>0
    def name(s): return text(s) and bool(norm(s))
    def names(xs): return {norm(x) for x in xs if name(x)}
    evidence=c['evidence']
    for k in EVIDENCE: fixed(evidence[k])
    check(c['before_arm_outputs'] is True and name(c['reviewer']) and name(c['designer'])
          and norm(c['designer'])!=norm(c['reviewer']), 'independent_review')
    duties=c['events']
    for d in duties:
        need(stage(d['at']) and stage(d['from']) and d['from']<d['at'] and
             all(name(d[k]) for k in ('cause','artifact','downstream','test','error','task')),
             'invalid obligation')
        fixed(d['proof'])
    check(len({d['at'] for d in duties})>=2 and len(names(d['cause'] for d in duties))>=2,
          'distinct_obligations')
    check(any(a['artifact']==b['artifact'] and a['from']==b['from']
              and a['at']!=b['at'] and norm(a['task'])!=norm(b['task'])
              and norm(a['downstream'])!=norm(b['downstream'])
              for a in duties for b in duties),'same_result_different_tasks')
    check(any(d['at']-d['from']>=2 and norm(d['artifact'])!=norm(d['downstream'])
              and d['unlisted'] is True and d['latest_and_draft_inadequate'] is True
              and d['short_search_inadequate'] is True and text(d['missing_fact'])
              for d in duties),'silent_cross_file_dependency')
    s=c['short_search']
    check(s['equal_access'] is True and s['uncapped'] is True and s['actual_previous'] is True
          and s['current_authority'] is True and s['source_lookup'] is True and
          len(s['queries'])>0 and all(text(q) for q in s['queries']),'short_search')
    a,b=c['changed'],c['preserved']
    check(size(a) and size(b) and size(c['population']) and a+b<=c['population']
          and 2*b>c['population'] and c['protected_neighbor'] is True,'sparse_change')
    check(c['shared_obligations'] is True and c['same_access'] is True and
          c['action_vs_fact'] is True and c['cost_includes_upkeep'] is True,
          'common_evaluation')
    if c.get('window_claim') is not False:
        w=c['window_claim']
        fixed(w['proof'])
        check(size(w['window']) and size(w['archive']) and w['archive']>w['window']
              and w['physical'] is True and w['same_tokenizer'] is True,'natural_window')
    return misses

def admit(project, mode):
    """The release contains no registered positive comparative run.
    A local unit test cannot grant an experimental permit.
    """
    book=registry()
    if mode=='probe':
        need(project=='local-check','probe is for component tests only')
        return dict(mode=mode,project=project,profile='generic',snapshots=[],comparative=False)
    need(mode in ('regression','advantage'), 'unknown use')
    item=book.get(project)
    need(item is not None,'unregistered task')
    for ref in item['refs']: fixed(ref)
    if mode=='advantage':
        need(norm(project) not in VETO,'historical negative control')
        need(item['use']=='candidate' and 'application' in item,'no independent qualification')
        issues=evaluate(item['application'])
        need(not issues, 'rejected: '+','.join(issues))
        need(item['snapshots']==item['application']['snapshots'],'different timeline')
    else:
        need(item['use']=='regression' and item['snapshots'],'no regression timeline')
    return dict(project=project,mode=mode,profile=item['profile'],
                snapshots=item['snapshots'],comparative=mode=='advantage')

def bind(permit, t, task, files):
    actual=admit(permit['project'],permit['mode'])
    need(actual==permit, 'permit changed')
    if actual['mode']=='probe': return
    need(type(t) is int and 1<=t<=len(actual['snapshots']),'stage not approved')
    wanted=actual['snapshots'][t-1]
    need(snapshot(task,files)==wanted, 'unregistered version of task or archive')
    if actual['comparative']:
        old=registry()[REGRESSION]['snapshots']
        need(wanted not in old and not any(x==norm(permit['project']) for x in VETO),'renamed control')
