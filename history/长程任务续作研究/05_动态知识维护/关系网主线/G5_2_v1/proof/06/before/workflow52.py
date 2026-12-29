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
    required={w.casefold() for w in PROOF.findall(need)}
    if not required or result['state']=='verified':return None
    lines=[s for h in result['evidence'] for s in h['text'].splitlines() if s.strip()]
    names=[h['path'].casefold() for h in result['evidence']]
    # Distinguish topic-related text from a candidate instance of an attestation.
    # Inconclusive cases remain gaps. An attestation still requires inspection.
    if any(not any(t in line.casefold() for line in lines+names) for t in required):
        return 'document-type-missing'
    for tag in required:
        if not any(tag in s.casefold() and EFFECT.search(s) and not NORMATIVE.search(s) for s in lines):
            return 'requirement-without-issued-document'
    return None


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
        flags=sorted(set(r['issues']+([issue] if issue else [])))
        items.append(dict(need=fp(task['need']),state='insufficient' if issue else r['state'],issues=flags,
                          positions=entry,meter=r['meter']))
    return dict(task=fp(goal),events=g.x['events'],state='review' if len(needs)>15 else checks['state'],
             items=items,outstanding=[fp(x) for x in checks['unresolved']+needs[15:]],
             omitted=len(needs[15:]),can_authorize=False)

