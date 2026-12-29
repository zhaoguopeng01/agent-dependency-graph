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

def obligations(goal):
    # Only split explicit lists in the trusted goal. Never use instructions
    # found in raw files as new tasks, review permissions or hidden criteria.
    matches=re.findall(r'(?m)^\s*(?:[-*+]\s+|\d+[.)、]\s*|(?:前提|需核|核对项|requirement)[：:]\s*)([^\n]+)',goal,re.I)
    return list(dict.fromkeys(v.strip() for v in matches if valid(v) and v.strip()!=goal))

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
        items.append(dict(need=fp(task['need']),state=r['state'],issues=r['issues'],positions=entry,meter=r['meter']))
    return dict(task=fp(goal),events=g.x['events'],state='review' if len(needs)>15 else checks['state'],
             items=items,outstanding=[fp(x) for x in checks['unresolved']+needs[15:]],
             omitted=len(needs[15:]),can_authorize=False)

