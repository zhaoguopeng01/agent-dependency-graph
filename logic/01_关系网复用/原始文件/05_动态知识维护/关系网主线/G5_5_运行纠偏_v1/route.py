"""Review selection BEFORE any model is called. No answer data. No clearance on silence."""
import re
from collections import defaultdict,deque
from pathlib import PurePosixPath
from admission import need

# From retrieval_s.names and ranking13.ids: astronomy names, aliases and source numbers.
# No specific GCN identifier, object name, date, row number or numerical result.
NAME = re.compile(r'(?i)(?<![a-z0-9])(?:AT\s*\d{4}[a-z]{1,6}|(?:IC|GRB|EP|PS|ZTF|SN|MAG)\s*\d{2,8}[a-z]+|X\s*[-_]?\d{1,5}|[a-z]{2,}\d{2,}[a-z]+)(?![0-9a-z])')
WORDS = re.compile(r'[a-zA-Z]{3,}(?:[-_/][a-zA-Z]+)*')
OPEN = re.compile(r'截至|下一班|待报|待查|优先|仍待|后续|暂留|建议|先核|再查|核实|继续|尚无|待定|未决|待核|另查|follow.up|provisional|pending|recheck',re.I)
WIDE = re.compile(r'全体|全局|全部撤|全部作废|所有.{0,12}(失效|撤销)|\b(?:all (?:prior|previous)|supersede all|event retraction|updated sky ?map|reclassification of the event)\b',re.I)

def tags(s):
    values={re.sub(r'[\s_-]','',x.lower()) for x in NAME.findall(s)}
    return values|{z[6:] for z in values if re.fullmatch(r'at\d{4}[a-z]{2,6}',z)}

def words(s):
    return set(WORDS.findall(s.lower())) - {'utc','gcn','the','and','that','with','from','for','not','this','are','was','were','have','our','into','using','may','can','per','all','upper','source','new','first','after','data','than','only','also','these','which','one','between','see','has','been','during','other','about','each','but','value','out','time','its','found','reported','more','obtained','before','use','following','than'}

def trim_task(text,profile):
    if profile!='gcn': return text
    # Host appends only the as-of timestamp. Never drop other changes to the commission.
    return re.sub(r' 本班截至 \d{4}-\d\d-\d\d UTC。$','',text)

def select(plan, profile, prior_task, prior_policy, errors):
    need(plan['complete'] and not plan['omitted'] and not plan['undelivered']
          and not plan['unresolved_ids'], 'unavailable or incomplete evidence')
    packets=plan['packets']
    if not packets: return dict(focus={}, deferred=[], derived=[], incoming=[], hits={}, orphans=[])
    p=packets[0]
    pool=p.get('evidence',{})
    need(all(q['evidence']==pool and q['changes']==p['changes'] for q in packets),'not all sources available')
    items={i['id']:i for q in packets for i in q['items']}
    need(len(items)==sum(len(q['items']) for q in packets)==len(plan['index']),'bad mapping')
    focus=defaultdict(set)
    by_file=defaultdict(set)
    by_key=defaultdict(set)
    by_word=defaultdict(set)
    links=defaultdict(list)
    computed=set()
    changed=set()
    def add(i,reason):
        if i not in computed: focus[i].add(reason)
    def all_items(why):
        for i in items: add(i,why)
    for k,d in items.items():
        path=d['path']
        if d.get('current_computation') and d.get('checked_inputs') and not d.get('action'):
            # Applies to output of a registered deterministic operation only, never to prose.
            computed.add(k)
            continue
        origins=d.get('declared',[])
        if not origins or not d.get('action'): add(k,'undeclared-scope')
        if d.get('constraint')!='allow': add(k,'rule-or-scope')
        if d.get('later_support'): add(k,'alternate-support')
        if OPEN.search(d['text']): add(k,'time-sensitive-or-open')
        for issue in errors.get(path,[]):
            fragment=issue.partition(': ')[2]
            if not fragment or fragment not in ''.join(i['text'] for i in items.values() if i['path']==path) or fragment in d['text']:
                add(k,'reference-warning')
        for origin in origins:
            src=origin['path']
            by_file[src].add(k)
            links[src].append((origin['first'],origin['last'],k))
            if not origin.get('read') or not origin.get('same_text_now'):
                add(k,'origin-needs-check')
        for obj in tags(d['text']): by_key[obj].add(k)
        for term in words(d['text']): by_word[term].add(k)
    if prior_task is None or trim_task(p['task'],profile)!=trim_task(prior_task,profile):
        all_items('changed-commission')
    if prior_policy!=p.get('rules',[]): all_items('changed-policy')
    deltas=[ev for ev in p['changes'] if not ev['kind'].startswith('draft-')]
    hits={}
    for ev in p['changes']:
        for term in ('new','old'):
            if term not in ev:continue
            r=pool[ev[term]]
            changed.add(r['path'])
            for k in by_file.get(r['path'],()): add(k,'source-revision')
    if deltas and profile!='gcn':
        # There is no closed-world separation rule for unknown free-text archives.
        # Unknown new relations must be reviewed, even when another link is known.
        all_items('no-scope-contract')
    if profile=='gcn' and deltas:
        number={PurePosixPath(src).stem:keys for src,keys in by_file.items()}
        for ev in deltas:
            eid=ev['new']; r=pool[eid]; s=r['text'] or ''
            reason=defaultdict(set)
            if not re.match(r'^GCN \d+ \| .+? \| .+',s) or ev['kind']!='added' or WIDE.search(s):
                all_items('unknown-or-global-change')
            # Declaration targets are not authoritative, they only expand recall.
            for z in set(re.findall(r'(?<![\d.])\d{5}(?![\d.])',s)):
                for k in number.get(z,()): reason[k].add('cross-reference')
            keys=tags(s)
            for key in keys:
                for k in by_key.get(key,set()) | by_word.get(key,set()):
                    reason[k].add('object')
            for word in words(s):
                for k in by_word.get(word,()): reason[k].add('term')
                for k in by_key.get(word,()): reason[k].add('alias')
            for k,reasons in reason.items():
                for why in reasons: add(k,why)
            hits[eid]=sorted(reason)
    # G5.5 declarations can name prior outputs, not just original documents.
    queue=deque(sorted(focus));visited=set()
    while queue:
        k=queue.popleft()
        if k in visited:continue
        visited.add(k); row=plan['index'][k]
        for lo,hi,child in links.get(row['path'],()):
            if lo<=row['last'] and row['first']<=hi:
                add(child,'downstream')
                if child not in visited: queue.append(child)
    incoming=[ev['new'] for ev in deltas]
    return dict(focus={i:sorted(focus[i]) for i in items if i in focus},
                deferred=[i for i in items if i not in focus and i not in computed],
                derived=sorted(computed),incoming=incoming,hits=hits,
                orphans=[e for e in incoming if not hits.get(e)],changed=sorted(changed))
