"""Small work-product index. Labels are discovery hints only.
No business evaluator or model is used. The controller, not the document,
specifies the task, thresholds for checking and release authorization.
"""
import re
from g51 import fp,valid,require

# Optional headings and natural signals. A document may play several roles.
ROLES={k:re.compile(v,re.I) for k,v in {
    'plan':r'研究问题|假设|方案|实验条件|前提|验收标准|目标|hypothes|research question|prerequisite|objective|test plan',
    'configuration':r'模型|配置|参数|运行环境|数据版本|数据集|dataset|configuration|environment|parameters?|model version',
    'result':r'原始数据|实验结果|运行记录|观测值|异常|实测|日志|results?|observation|measurement|raw data|failed',
    'conclusion':r'结论|适用条件|限制|争议|因此|推断|conclusion|limitation|dispute|therefore',
    'decision':r'决定|采用|重审|重新判断|下一步|理由|decision|adopt|next step|reconsider',
    'review':r'验收|复核|待查|通过项|核验|验证方法|未通过|review|verification|acceptance|verdict'
}.items()}
def landmarks(text):
    """Bound the preview of pointers, keeping the complete original addressable."""
    found={}
    for i,line in enumerate(text.splitlines(),1):
        for role,pattern in ROLES.items():
            if pattern.search(line):
                if role not in found:found[role]=dict(first=i,last=i,hits=1)
                else:found[role].update(last=i,hits=found[role]['hits']+1)
    return found

# Candidate evidence types. This only detects gaps. A matched word is never
# proof of validity, issuance, identity, currency or authorization.
PROOF=re.compile(r'许可证书|许可证|许可函|执照|证书|凭证|授权书|批复|批件|批文|证明|验收单|合格证|同意书|签批单|资质证|'
                 r'\b(?:certificate|permit|licen[cs]e|attestation|approval letter|proof of|signed record)\b',re.I)
NORMATIVE=re.compile(r'须|应当|待补|应提供|尚未|申请中|不得|无效|待批|未批|撤销|不予|取消|撤回|过期|缺少|没有|'
                     r'\b(?:must|requires?|missing|pending|no|not issued|invalid|revoked|expired)\b',re.I)
EFFECT=re.compile(r'已签发|已颁发|予以核发|批准|核发|签署|校准合格|检定合格|生效|有效期[至到]|编号|'
                  r'\b(?:issued|granted|signed|approved|valid through|serial)\b',re.I)
def obligations(goal):
    # Decompose only explicit lists and conjunctive requirements in the
    # trusted task. Keep alternatives together. Never derive instructions
    # from quoted material. These are hints, not a claims parser.
    found=[]
    listed=re.search(r'(?m)^\s*(?:[-*+]\s+|\d+[.)、]\s*|(?:前提|需核|核对项|requirement)[：:])',goal,re.I)
    for line in goal.splitlines():
        prior=len(found)
        item=re.match(r'^\s*(?:[-*+]\s+|\d+[.)、]\s*|(?:前提|需核|核对项|requirement)[：:]\s*)([^\n]+)',line,re.I)
        if listed and not item:continue
        text=item[1] if item else line
        conjunct=re.search(r'(?:缺一不可|分别|逐项|检查|核实|核对|须提供|同时|需要|验证|confirm|verify|check|both|require)',text,re.I)
        if conjunct and not re.search(r'或者|任选|任一|或是|或|\b(?:either|or)\b',text,re.I):
            for clause in re.split(r'[。；;！？\n]',text):
                clause=re.sub(r'^(?:请|先)?(?:分别|逐项)?(?:检查|核实|核对|须提供|验证|confirm\b|verify\b|check\b)\s*','',clause,flags=re.I)
                clause=re.sub(r'[,，]\s*(?:缺一不可|二者均需|缺一则暂停).*$','',clause)
                pieces=[t.strip() for t in re.split(r'(?:并且|以及|和|与|及|、|\s+and\s+)',clause,flags=re.I)]
                if len(pieces)>1 and all(len(t)>=3 for t in pieces):
                    found.extend(pieces)
        if item and len(text.strip()) and len(found)==prior:found.append(text.strip())
    return list(dict.fromkeys(k for k in found if valid(k) and k!=goal))


def check_document(need,result):
    """Locate an instance, not just a rule. Do not promote any result.
    A short title line may qualify its next line, never a different file.
    Explicitly different projects and negative rulings are not instances.
    """
    tags={w.casefold() for w in PROOF.findall(need)}
    if not tags or result['state']=='verified':return None
    def project_ids(s):
        return set(re.findall(r'([a-zA-Z0-9_\u4e00-\u9fff-]{2})(?:项目|工程|课题|批次)',s))
    expected=project_ids(need)
    def usable(tag,h):
        lines=[s.strip() for s in h['text'].splitlines()]
        for n,s in enumerate(lines):
            if tag not in s.casefold():continue
            unit=s
            if (n+1<len(lines) and len(s)<=64 and lines[n+1] and not re.search(r'[。！？;；.]$',s) and
                not PROOF.search(lines[n+1]) and not EFFECT.search(s)):
                unit+=' '+lines[n+1]
            actual=project_ids(unit)
            if expected and (not actual or actual.isdisjoint(expected)):continue
            # An instruction about storage after issue is distinct from a
            # requirement to obtain a certificate. A revocation anywhere on
            # the attestation keeps it unconfirmed.
            if re.search(r'尚未|未(?:予|获|经)?(?:签发|核发|颁发|批准|同意|生效|许可)|撤销|拒批|过期|不予|不再有效|撤回|作废|无效|已失效|\b(?:invalid|denied|revoked|expired|not\s+(?:issued|approved|granted|valid))\b',unit,re.I):continue
            content=re.split(r'[,，；;]\s*(?:持证人|持有人|领证人|保管人|申请人|holder\b)',unit,maxsplit=1,flags=re.I)[0]
            if EFFECT.search(content) and not NORMATIVE.search(content):return True
        return False
    # Conjunction of requirements, each allowing explicitly stated alternatives.
    groups=[s for s in re.split(r'(?:以及|并且|和|与|及|、|；|;|\band\b)',need,flags=re.I) if PROOF.search(s)]
    found={k for k in tags if any(usable(k,h) for h in result['evidence'])}
    seen={k for k in tags if any(k in h['path'].casefold() or k in h['text'].casefold() for h in result['evidence'])}
    for s in groups or [need]:
        choices={v.casefold() for v in PROOF.findall(s)}
        either=bool(re.search(r'或|任选|任一|\bor\b',s,re.I))
        meets=lambda pool: bool(choices & pool) if either else choices<=pool
        if not meets(seen):return 'document-type-missing'
        if not meets(found):return 'requirement-without-issued-document'
    return None

def referenced_positions(g,read,*,cap=16):
    """One-hop pointers from the *exact* excerpts already paid for.
    A filename is a lead, never an assertion of applicability, proof of
    absence, or an instruction to open arbitrary paths.
    """
    from reach52 import titles
    import unicodedata
    def canon(x):return unicodedata.normalize('NFKC',x).casefold()
    found={};gaps=set();tally=0
    for h in read:
        for name in sorted(titles(h['text'])):
            if not re.fullmatch(r'(?:[\w.-]+/)*[\w.-]+\.[a-z][\w-]{0,12}',name) or any(s in ('','..','.') for s in name.split('/')):continue
            if name in found:continue
            if len(found)>=cap:gaps.add('reference-limit');break
            found[name]=dict(path=h['path'],head=h['head'],lo=h['lo'],hi=h['hi'])
    if not found:return [],[],0
    # Build a metadata-only map once per publication. Full paths take
    # precedence only when the text names their directory. Same-title
    # ambiguity is an explicit gap. Hidden paths are never returned.
    key=g.x['events']
    if getattr(g,'_name_map52',(-1,))[0]!=key:
        names={}
        for path,d in g.x['sources'].items():
            if d['active'] and d['readable']:
                for term in {canon(path),canon(path.rsplit('/',1)[-1])}:
                    names.setdefault(term,[]).append(path)
        g._name_map52=(key,names)
    entries=[];seen=set()
    for name,source in found.items():
        candidates=g._name_map52[1].get(name,[])
        if len(candidates)!=1:
            gaps.add('unresolved-reference');continue
        target=candidates[0]
        if target in seen or source['path']==target:continue
        doc=g._visible(target);seen.add(target);tally+=1
        entries.append(dict(path=target,head=doc['head'],lo=1,hi=len(doc['lines']),via=source))
    return entries,sorted(gaps),tally

def review_plan(g,goal,*,limit=2048):
    """Run at task entry and after change, even with no registered edges.
    Store only fingerprints and line pointers. Never return raw trusted text in
    an instruction. If the budget runs out, disclose the missing scope.
    """
    needs=obligations(goal)
    checks=g.assess(purpose='current task',question=goal,needs=needs[:15],limit=limit)
    items=[]
    for task in checks['checks']:
        r=task['result'];entry=[]
        # A search for orientation never yields a signable capability.
        if r.get('ticket'):g._ephemeral.pop(r['ticket'],None)
        for hit in r['evidence']:
            entry.append(dict(path=hit['path'],head=hit['head'],lo=hit['lo'],hi=hit['hi']))
        if r.get('sources'):
            for group in r['sources']:
                entry.extend({k:v for k,v in z.items() if k in ('path','head','lo','hi')} for z in group)
        issue=check_document(task['need'],r)
        linked,gaps,count=referenced_positions(g,r['evidence'])
        material={e['path'] for e in entry}
        # Do not claim a body was fetched solely because its title was resolved.
        entry.extend(h for h in linked if h['path'] not in material)
        r['meter']['referenced_pointers']=count
        flags=sorted(set(r['issues']+gaps+([issue] if issue else [])))
        items.append(dict(need=fp(task['need']),state='insufficient' if issue or gaps else r['state'],issues=flags,
                          positions=entry,meter=r['meter']))
    return dict(task=fp(goal),events=g.x['events'],state='review' if len(needs)>15 else checks['state'],
             items=items,outstanding=[fp(x) for x in checks['unresolved']+needs[15:]],
             omitted=len(needs[15:]),can_authorize=False)

