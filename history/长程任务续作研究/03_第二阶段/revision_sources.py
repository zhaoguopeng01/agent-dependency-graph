"""Produce a limited, manually allowlisted line projection of self-contained work notes.
Only exact after-snapshot lines selected by document coordinates are allowed. Never read
or execute scripts, embedded files, task instructions or the evaluation answers as input.
Use the released ContextWeave data for non-commercial research only, credit in revision_protocol.md.
"""
import hashlib, json, re
from pathlib import Path
from cw_diffs import all_docs,lines
D=Path(__file__).resolve().parent
CW_SHA='272d0a13f547f07d6f930c7cb7af2942ebd1669ec3d2a2c15f99efe47f49ea58'
# Profile, local doc index, first and last block, {block: 1-based nonblank line numbers}.
# The projection retains every later or earlier occurrence in that document within scope.
# Includes old plans, superseded values, checks, unresolved questions and work on nearby topics.
SOURCE={
 'R1': (0,[(1,46,57,{46:'811-826',48:'813-816',49:'815',52:'818-819',53:'817-822',56:'831-839',57:'818'})]),
 'R2': (3,[(2,25,49,{25:'5-6',27:'2-4',31:'2-3',34:'4',36:'2-6',37:'2-3,5',40:'2-5',42:'2-3',45:'2-3',47:'2-3',49:'2-4,6-11'})]),
 'R3': (4,[(1,3,12,{3:'21-24,59,291-294',4:'302-305',5:'314-315',6:'320,340,343',8:'351',9:'351,354',10:'359',11:'347-354',12:'352-362'})]),
 'R4': (5,[(1,33,56,{33:'5',34:'5',37:'7,9,10',43:'5',53:'3-4',56:'4-27'}),
           (3,54,57,{54:'47',57:'52-54'}),(12,58,58,{58:'2-7,9'})]),
 'R5': (6,[(9,52,85,{52:'1-8',54:'2,4,6-8,10-11,29,44',85:'97'}),
           (15,84,94,{84:'1-4',92:'1-6',94:'13-14,16-18'}),(26,120,120,{120:'1-3'}),(27,121,121,{121:'1-3'})]),
 'R6': (7,[(1,67,77,{67:'3-6',74:'3-18',76:'4-18,21-22,24-25',77:'2,7,25'})]),
 'R7': (10,[(2,3,20,{3:'7-11',8:'4',12:'5-10',13:'3-7',16:'3-6',18:'5-8,10,30,32-33',20:'34-41'})]),
 'R8': (13,[(1,22,44,{22:'4-9',24:'4,7-13',26:'3-7',31:'4',38:'4,11,15,20-21',39:'4',44:'3-4,6-11'}),
           (4,40,40,{40:'3'}),(5,45,50,{45:'1,3-4',50:'17-35,38'}),(6,51,51,{51:'28,30,32,34,36,38'})])
}
# Renaming of benchmark run identifiers and the one opaque shorthand in a checklist.
# Preserve task quantities and all distinctions used in scoring.
REP={'qwen3-32b-agentic-1010-gaia2-e5':'实验乙','qwen3-32b-agentic-1018-gaia2-new-step2699':'实验丙',
     'qwen3-32b-agentic-1010-e5':'实验甲','0912-2111':'某轮模型','map repo 2 spec':'映射表'}
def adapt(s):
 for a,b in REP.items():s=s.replace(a,b)
 return s
def norm(spec):
 for piece in spec.split(','):
    ns=piece.split('-')
    yield from range(int(ns[0]),int(ns[-1])+1)
def allowed(x):
 return len(x)<320 and not re.search(r'@|://|/home|/mnt|账号|密钥|凭据|邮箱|密码|公网|访问码|端口|服务器|手机号|proxy|token|secret|password|auth|private|账户|内部|\.sh\b|\.py\b|[a-zA-Z0-9_]{26,}|\b\d{7,}\b|[0-9]+(?:\.[0-9]+){3}|文件路径|\.json|\.txt|地址|路径|ssh\b|sudo\b|^\s*(?:import |export |curl )',x,re.I)
def make():
 assert hashlib.sha256((D/'sources/cw.tar.zst').read_bytes()).hexdigest()==CW_SHA
 docs=all_docs();cases={}
 for rid,(u,plans) in SOURCE.items():
    snippets=[]
    for ix,(num,a,b,selection) in enumerate(plans):
        original='doc%02d'%num
        blocks={k:(ts,fin,lines(after))for k,ts,fin,n,before,after in docs[u]if n==original and a<=k<=b}
        whitelist=set()
        for k,spec in selection.items():
            for j in norm(spec):
                row=blocks[k][2][j-1]
                assert allowed(adapt(row)),(rid,k,j)
                whitelist.add(row)
        last=None
        for k,(ts,fin,ll) in sorted(blocks.items()):
            candidates=[(j,adapt(l))for j,l in enumerate(ll,1)if l in whitelist]
            txt='\n'.join(x for j,x in candidates)
            if not txt or last==txt:continue
            last=txt
            snippets.append(dict(doc=chr(65+ix),stamp=fin[:16],start=ts[:16],block=k,
               label=chr(65+ix)+'-'+str(k).zfill(3),text=txt,positions=[n for n,x in candidates]))
    snippets.sort(key=lambda r:(r['stamp'],r['block'],r['doc']))
    for s in {r['doc'] for r in snippets}:
        group=[r for r in snippets if r['doc']==s]
        assert sorted(r['block'] for r in group)==[r['block']for r in group]
    cases[rid]=snippets
 return cases
if __name__=='__main__':
 cases=make()
 dest=D/'cw_local'/'projections.json'
 output=json.dumps(cases,ensure_ascii=False,indent=1)+'\n'
 if dest.exists():assert output==dest.read_text()
 else:dest.parent.mkdir(exist_ok=True);dest.write_text(output)
 print('review hash',hashlib.sha256(output.encode()).hexdigest())
 for rid,items in cases.items():
    print(rid,' '.join(r['label']+'/'+str(len(r['text'])) for r in items))

