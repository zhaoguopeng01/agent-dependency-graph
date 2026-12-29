"""Local-only examination of anonymised changes in the public ContextWeave archive.
Do not execute resources, ingest any annotation or export underlying logs. The outbound set, if any,
is a separate allowlist of small statements after manual inspection."""
from cw_diffs import *
import re,json,hashlib
D=pathlib.Path(__file__).resolve().parent
def public_candidates():
 for profile,items in all_docs().items():
    for idx,ts,fin,doc,old,new in items:
        if old==new:continue
        A=lines(old);B=lines(new)
        before=set(A);after=set(B)
        added=[(i+1,l) for i,l in enumerate(B) if l not in before]
        removed=[(i+1,l) for i,l in enumerate(A) if l not in after]
        yield profile,dict(k=idx,doc=doc,ts=ts,end=fin,a=added,r=removed,old_len=len(old),new_len=len(new))
def choose(l):
 if len(l)>156 or len(l)<5 or re.search(r'https?:|[\\/]|\@|ssh|token|key\b|http|internal|auth|password|api|secret|passwd|credential|用户名|邮箱|密钥|账号|公网|内网|位址|密码|替换成|凭证|访问码|端口|地址|手机号|邮箱|port\b|grep|export|sudo|上传至|scp|ip\b|\.py|rm -|\\.sh|curl|bash|proxy|\b\d{7,}\b|[A-Za-z_0-9]{20,}|[0-9]+(?:\.[0-9]+){3}',l,re.I):return False
 return bool(re.search(r'[\u4e00-\u9fa5]{2}|%|accuracy|pass@|score|baseline|total\b',l,re.I)) and bool(re.search(r'[0-9]|完成|停止|放弃|搁置|改用|转向|决定|取消|延期|调整|失败|终止|通过|弃用|暂缓',l))
if __name__=='__main__':
 out=collections.defaultdict(list)
 for k,row in public_candidates():
    out[k].append(row)
 d=D/'cw_local';d.mkdir(exist_ok=True)
 count=0
 for k,v in out.items():
    lines_out=[]
    for e in v:
        text=' | '.join(str(n)+':'+l[:70] for n,l in e['a'] if choose(l))
        if text:
            count+=1
            lines_out.append('%03d %s %s '%(e['k'],e['doc'],e['ts'][:10])+text[:250])
    (d/f'{k:02d}.index').write_text('\n'.join(lines_out)+'\n')
 print('rows',count,'profiles',len(out))

