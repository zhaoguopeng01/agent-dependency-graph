from base6 import *
def cell(x):return str(x).replace('|','｜').replace('\n',' ').replace('`','')
def line(*xs):return '|'+'|'.join(cell(x) for x in xs)+'|'
def tables():
    s=read(ROOT/'scores.json');x=read(ROOT/'prediction.lock.json')
    data=['# 原始位置、选择及下游交付','','[原语义条件判据](../G4_rc4_v1/legacy/rubric.md) · [原稿位置判读](../G4_rc5_v1/positions/labels.json) · [另 80 个位置](hidden/labels.json) · [原始预测](prediction.lock.json) · [逐项得分](scores.json)','',
       '1 表示该位置被提示。r1 在本表前两部分均指上版 rc5.r1。字段列包含新版本的范围和未决项识别，尚未沿句段依赖扩展。判读逐条按当期任务进行，同一前稿在两个任务下的结论可以不同。','']
    for key,title in [('legacy','原语义条件 42 项'),('tail','末期语义条件 45 项'),('position','原实稿 54 个位置'),('hidden','补判 80 个位置')]:
        data+=['## '+title,'']
        for sk in s['periods'][key]:
            k=int(sk) if sk.isdigit() else sk
            head='### 时点 '+sk+'　'
            if key in ['legacy','tail']:
                source='../'+str((o.spot(k,'G')/'maintain/request.json').relative_to(ROOT.parent))
                data+=[head+'[历史原件及条件]('+source+')','','|旧条件|判读|rc5|rc6|依据|','|---|---|---:|---:|---|']
                for row in s['items'][key]:
                    if k==row['k']:data.append(line(row['key'],row['label'],int(row['G5']),int(row['G6']),row['why']))
            else:
                data+=[head+f'[原稿与原件](../G4_rc4_v1/runs/{sk}/G.json)','','|位置|判读|rc5|r1|字段|rc6|字段判定|原稿起首|','|---|---|---:|---:|---:|---:|---|---|']
                f={z['key']:z['span'][2] for z in x['positions'][sk]['analysis']['frames']}
                for row in s['items'][key]:
                    if row['k']==k:data.append(line(row['key'],row['label'],*(int(row[j]) for j in ['G5','r1','seed','G6']),row['decision'],f[row['key']][:48]))
            data+=['']
    data+=['## 局部交付与回执','','G5 为旧稿答卷，P 为共同任务说明加 rc5.r1，G 为同一说明加 rc6。相同请求在不同组分列等价费用，实际支出只计新请求。','']
    for j in range(1,4):
        folder=ROOT/f'live/b{j}';gate=read(folder/'gate.json');judge=read(folder/'judge.json')
        data+=[f'### 第 {j} 批　[盲卷](live/b{j}/blind.json) · [验收](live/b{j}/judge.json) · [放行记录](live/b{j}/gate.json)','',
               '|时点|组|答卷|来源|主尺度|严格尺度|输入|输出|','|---|---|---|---|---|---|---:|---:|']
        for y in gate['rows']:
            k=y['k']
            data.append(line(f'[{k}](live/{k}/results.json)',y['arm'],y['code'],y['origin'],'过' if y['passed'] else '未过','过' if y['strict'] else '未过',y['input'],y['output']))
        data+=['']+['- '+q+'　'+a['reason'] for q,a in judge.items()]+['']
    return '\n'.join(data)+'\n'
def pair_table():
    v=read(ROOT/'pair_check/result.json')
    data=['# 跨片段依赖判读','','[初次判据](edge_ref/rubric.md) · [全部参考关系](edge_ref/edges.json) · [候选盲卷](pair_check/blind.json) · [逐对复核](pair_check/result.json) · [复核名单影响](semantic/impact.json)','',
          '两个阶段的判读问题不同。初次从旧稿直接寻找有向依赖，复核者在看不到组别、理由或初次标签时判断给定的两个片段是否存在直接关系。候选表中未出现的参考关系见文末。','',
          '|旧稿|前提位置|使用位置|规则|语义|初判|复核|理由|','|---|---|---|---:|---:|---|---|---|']
    for r in v['pairs']:data.append(line(r['k'],r['src'],r['dst'],int(r['rule']),int(r['sol']),r['ref'],r['judged'],r['why']))
    data+=['','## 两种抽取器都未列出的参考关系','','|稿件|前提|使用位置|类别|初判|理由|','|---|---|---|---|---|---|']
    keys={(r['k'],r['src'],r['dst']) for r in v['pairs']}
    for r in read(ROOT/'edge_ref/edges.json'):
        if (str(r['k']),r['src'],r['dst']) not in keys:data.append(line(r['k'],r['src'],r['dst'],r['type'],'明确' if r['certain'] else '模糊',r['why']))
    data+=['','## 仅因沿语义候选扩展而多查的位置','','|时点|使用位置|必要性判读|初判和复核均有明确关系|候选编号|','|---|---|---|---|---|']
    for r in v['impact']:data.append(line(r['k'],r['key'],r['label'],'是' if r['both'] else '否','、'.join(r['links'])))
    return '\n'.join(data)+'\n'
if __name__=='__main__':
    for target,fn in [('02_逐项核查.md',tables),('03_关系判读.md',pair_table)]:
        f=ROOT/target
        if f.exists():assert f.read_text()==fn()
        else:
            text=fn()
            with f.open('x') as stream:stream.write(text)
