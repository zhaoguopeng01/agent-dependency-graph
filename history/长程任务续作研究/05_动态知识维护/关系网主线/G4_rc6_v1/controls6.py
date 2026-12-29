"""The handover has a common policy, two fragment selectors and unprivileged text pointers."""
from relations6 import *
MATERIAL=(4,5,6)
def fix(t):
    # The scope cue describes what has been asked. It never decides if the conditions hold.
    if t['internal_assessment']:
        return {'问题边界':'委托询问内部工作中的参数可用性。正文直接回答在所问条件下能否直接发出及理由。交接文件的流转范围与技术结论分开，不推测实际外发流程，不自行增设审批，也不执行发送。'}
    return {}
def packet(v,prev,t):
    pkt=deepcopy(prev['packet'])
    if pkt is None:raise ValueError('no room for common policy')
    pkt.pop('仅供反查，不代表结论改变或来源已证实',None)
    pkt['分开核对']=roles4.CHECK
    pos=roles4.excerpts(v)
    if pos:pkt['本期结果原文位置']=pos
    pkt.update(fix(t))
    return pkt
def condensed(r):
    # Untrusted prior context only. Short offsets point into the unchanged delivered input.
    ix={f['key']:f['span'][0] for f in r['frames']}
    hot=set(r['selected'])
    lines=[]
    for a in r['edges']:
        if a['dst'] not in hot and a['src'] not in hot:continue
        for kind,cue in a['reason']:
            # A non-propagating candidate may provide useful context, never an extra command.
            rank={'标题限制':0,'发送前提':0,'指代或归结':1,'结论指代':1,'适用界限':1,'动作取值':2,'条件或转折':3}.get(kind,4)
            if a['dst'] not in hot or a['src'] not in hot:continue
            lines.append((rank,ix[a['src']],ix[a['dst']],kind))
    return [[i,j,k] for _,i,j,k in sorted(set(lines))]
def request(prev,r,which,selectors):
    v=prev['input'];seg=prev['conditions']
    chosen=selectors if which=='P' else r['selected']
    pkt=packet(v,prev,r['task'])
    initial=act5.submit(v,pkt,seg,set(chosen))
    if initial['removed']:raise ValueError('required slots exceed budget')
    if which=='P' or not seg:return dict(initial,notes=[],skipped=[])
    notes=[]
    for k,s in r['task']['cues'].items():
        if s:notes.append(['当期委托',k,s[0][2]])
    notes.extend(condensed(r))
    used=[];skip=[]
    for h in notes:
        trial=deepcopy(pkt)
        trial['辅助定位，前两数为上期稿相关片段起点，关系待核，不证明事实或授权']=used+[h]
        if count(trial)>620:skip.append(h);continue
        try:temp=act5.submit(v,trial,seg,set(chosen))
        except AssertionError:skip.append(h);continue
        if temp['removed']:skip.append(h);continue
        pkt=trial;used.append(h)
    return dict(act5.submit(v,pkt,seg,set(chosen)),notes=used,skipped=skip)
def assembly(k,mode='G'):
    d,n=prior(k);r=infer(d,n if mode=='G' else None)
    # P implements rc5.r1 unchanged. No new root-specific or case-specific response instruction.
    base=context5.project(k)['r1'] if k in TRIALS else []
    pkg=request(d,r,mode,base)
    return pkg
