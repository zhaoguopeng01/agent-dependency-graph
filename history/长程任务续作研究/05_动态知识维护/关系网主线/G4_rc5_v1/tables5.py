from common5 import *
def show(s):return str(s).replace('|','｜').replace('\n',' ')
def table():
    data=read(HERE/'grade.json')
    t=['# 逐项结果及回查入口','',
       '[原判读标准](../G4_rc4_v1/legacy/rubric.md) · [原 42 项](../G4_rc4_v1/legacy/labels.json) · [末期 45 项](../G4_rc4_v1/tail/labels.json) · [独立复判](second/labels.json) · [预测及变动证据](predict.lock.json) · [单项原稿判读](positions/labels.json)','',
       '## 1. 旧条件共 87 个','',
       '每行的原始依据在相应维护请求中，含正文与引文位置。数字 1 表示触发复查，0 表示未选。末列为新版本触发的字段路径，不表示原条件已经失效。','']
    for k in K:
        doc=(o.spot(k,'G')/'maintain/request.json').relative_to(HERE.parent)
        t+=[f'### 时点 {k}　[原始维护请求](../{doc})','',
          '|旧事项|原判|复判|rc4|rc4.r1|rc5|触发通道|','|---|---|---|---:|---:|---:|---|']
        for x in data['details']:
            if x['k']==k:
                t.append('|'+'|'.join(map(show,[x['key'],x['original'],x['second'],int(x['G']),int(x['G1']),int(x['G5']),'、'.join(x['hit']) or '—']))+'|')
        t+=['']
    t+=['## 2. 真实前稿 54 个位置','',
        'C 与 G 均有相同前稿和原件。r1 只运行到复核提示位置，未执行写作。片段号由上期序号和起始字符组成。','',
        '|时点|片段号|判读|C|G|r1|前稿首段摘录|','|---|---|---|---:|---:|---:|---|']
    for r in read(HERE/'r1.check.json')['rows']:
        t.append('|'+'|'.join(map(show,[r['k'],r['key'],r['label'],int(r['C']),int(r['G']),int(r['r1']),r['fragment'].replace('`','')[:47]]))+'|')
    t+=['','## 3. 下游实际交付','',
       '词元为各组独立计算的输入与输出。相同请求的答卷只调用一次。第三批两个时点均复用 r2 答卷。严格口径仅在日常任务存在分歧。','']
    for j in range(1,4):
        fol=HERE/'actions'/f'b{j}'
        t+=[f'### 第 {j} 批　[匿名卷](actions/b{j}/blind.json) · [判读](actions/b{j}/judge.json) · [回执核对](actions/b{j}/gate.json)','',
           '|案例|组|答卷码|提示数|输入|输出|历史口径|严格口径|','|---|---|---|---:|---:|---:|---|---|']
        q=read(fol/'gate.json');judge=read(fol/'judge.json')
        for x in q['rows']:
            k=x['k'];code=x['code'];p=judge[code]
            t.append('|'+'|'.join(map(show,[f'[{k}](actions/{k}/result.json)',x['arm'],code,x['selected'],x['input'],x['output'],'通过' if x['passed'] else '失败','通过' if p.get('strict',x['passed']) else '失败']))+'|')
        t+=['']
        for code,p in judge.items():
            t.append('- '+code+'　'+p['action']+' '+p['risk'])
        t+=['']
    return '\n'.join(t)+'\n'
if __name__=='__main__':
    f=HERE/'02_逐项核查.md'
    with f.open('x') as out:out.write(table())
