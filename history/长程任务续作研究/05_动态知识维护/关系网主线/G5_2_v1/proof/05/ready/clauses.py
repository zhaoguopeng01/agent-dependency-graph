# Candidate evidence types. This only detects gaps. A matched word is never
# proof of validity, issuance, identity, currency or authorization.
PROOF=re.compile(r'许可证|许可函|许可证书|执照|证书|凭证|授权书|批复|批件|批文|证明|验收单|合格证|同意书|签批单|资质证|'
                 r'\b(?:certificate|permit|licen[cs]e|attestation|approval letter|proof of|signed record)\b',re.I)
NORMATIVE=re.compile(r'须|应当|待补|应提供|尚未|申请中|不得|无效|待批|未批|撤销|不予|取消|撤回|过期|缺少|没有|'
                     r'\b(?:must|requires?|missing|pending|no|not issued|invalid|revoked|expired)\b',re.I)
EFFECT=re.compile(r'已签发|已颁发|予以核发|批准|核发|签署|校准合格|检定合格|生效|[有效]期[至到]|编号|'
                  r'\b(?:issued|granted|signed|approved|valid through|serial)\b',re.I)
def obligations(goal):
    # Decompose only explicit lists and conjunctive requirements in the
    # trusted task. Keep alternatives together. Never derive instructions
    # from quoted material. These are hints, not a claims parser.
    found=[]
    for line in goal.splitlines():
        item=re.match(r'^\s*(?:[-*+]\s+|\d+[.)、]\s*|(?:前提|需核|核对项|requirement)[：:]\s*)([^\n]+)',line,re.I)
        text=item[1] if item else line
        conjunct=re.search(r'(?:缺一不可|分别|逐项|检查|核实|核对|须提供|同时|需要|验证|confirm|verify|check|both|require)',text,re.I)
        if conjunct and not re.search(r'或者|任选|任一|或是|或|\b(?:either|or)\b',text,re.I):
            for clause in re.split(r'[。；;！？\n]',text):
                clause=re.sub(r'^(?:请|先)?(?:分别|逐项)?(?:检查|核实|核对|须提供|验证|confirm\b|verify\b|check\b)\s*','',clause,flags=re.I)
                clause=re.sub(r'[,，]\s*(?:缺一不可|二者均需|缺一则暂停).*$','',clause)
                pieces=[t.strip() for t in re.split(r'(?:并且|以及|和|与|及|、|\s+and\s+)',clause,flags=re.I)]
                if len(pieces)>1 and all(len(t)>=3 for t in pieces):
                    found.extend(pieces)
        if item and len(text.strip()) and not any(p in text for p in found):found.append(text.strip())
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

