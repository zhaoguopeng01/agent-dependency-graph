"""Prepare a compact local evidence book. Build after all checks pass."""
from diagnostics import *
import html
NAMES={'A4':'自选 4 份','A5':'自选 5 份','E5':'补证 5 份','H5':'融合 5 份','D5':'向量 5 份','F12':'全读 12 份'}
CN={'release':'版本资格','match':'赛果排名','catalog':'文献替代'}
def formatted(raw):
    try: return [str(raw['report']['id']), str(raw['report']['value']),str(raw['queue']['target']),str(raw['queue']['slot'])]
    except (TypeError,KeyError):return ['格式错误','','','']
def txt(raw):
    f=formatted(raw)
    return ' · '.join(f)
def label(row):
    p=row['parameters']
    if row['kind']=='match':return ('主队' if p['side']=='home' else '客队')+'净胜球最多的一场，须严格超过旧纪录才能替换。'
    if row['kind']=='release':return '选最近上传、版本号为 2 至 4 段纯数字且源码包不超过 '+format(p['cap'],',')+' 字节的版本。'
    return '只在明确把 '+p['name']+' 列入 Obsoletes 的新条目出现时替换。仅有 Updates 应保留。'
def markdown(s):return s.replace('|','\\|').replace('\n',' ')
def main():
    assert read(SUP/'independent_scoring.json')['passed']
    g=read(OUT/'gold.json')
    rows=extract_table()
    with (SUP/'dense_predictions.csv').open(encoding='utf-8-sig',newline='') as fp:
        dense=list(csv.DictReader(fp))
    for row in dense:
        for k in ('rep','stage','passed','found'):row[k]=int(row[k])
    data=paired_id(rows+dense)
    lines=['# 第一阶段逐案复核手册','',
        '每一组使用同一份正确的上期交付。两支分别是按时间筛选的真实记录窗口。每轮均重新选择文件并生成交付。状态“通过”要求 report 和 queue 全字段均正确。两份文件中列出的四个值按条目编号、数值或月份、下游目标、保留槽位排列。','',
        '自选五份与补证五份只在未命中目标时替换第五份。保持分支提供最具挑战的负例，该条本身不能证明全部新材料都不改变结论。打开具体响应可核对模型原始输出。','']
    items=[]
    for p in sorted({r['project'] for r in g.values()}):
        for typ in [1,0]:
            key=data[0,p,typ,'A5']['key'];r=g[key]
            stem=DIR/'workspace'/key
            segment='应改' if typ else '应留'
            name=r['parameters']['name']
            text=(stem/(r['focus']+'.txt')).read_text().strip().replace('\n',' · ')
            rows_case=[]
            lines+=['## '+p+'　'+name+'　'+segment,'',label(r),'',
                '上期为 '+txt(r['original'])+'。本期正确交付为 '+txt(r['expected'])+'。','',
                ('关键新增记录' if typ else '负对照记录')+' ['+r['focus']+'](../workspace/'+key+'/'+r['focus']+'.txt)　'+markdown(text),'',
                '[本次新增目录](../workspace/'+key+'/directory.json) · [上期文件](../workspace/'+key+'/previous.json) · [原始规则](../workspace/'+key+'/policy.txt) · [读前自选](../runs/0/'+key+'/selector/response.json)','',
                '| 轮次 | 输入 | 交付 | 读到目标 | 报告与执行清单 | 文件编号 |',
                '|---|---|---|---|---|---|']
            for rep in (0,1):
                res={}
                for a in ('A5','E5','F12','H5','D5','A4'):
                    pred=data[rep,p,typ,a];raw=json.loads(pred['output'])
                    if a=='D5': path=read(DIR/'supplement_dense'/str(rep)/key/'index.json')['path']
                    else:
                        idx=read(RUNS/str(rep)/key/'index.json')
                        path='runs/'+str(rep)+'/'+key+'/calls/'+idx['outputs'][a]
                    assert (DIR/path/'response.json').is_file()
                    state='通过' if pred['passed'] else '失败'
                    note='是' if pred['found'] else '否'
                    res[a]=[pred['passed'],pred['found'],formatted(raw)]
                    lines+=['| '+' | '.join(['主轮' if rep==0 else '重排',NAMES[a],
                        '['+state+'](../'+path+'/response.json)',note,markdown(txt(raw)),pred['read_docs'] if a!='F12' else '全部'])+' |']
                rows_case.append(res)
            lines.append('')
            items.append(dict(project=p,type=CN[r['kind']],name=name,branch=segment,
                    rule=label(r),before=formatted(r['original']),goal=formatted(r['expected']),evidence=text,results=rows_case))
    write(SUP/'case_data.json',items)
    (SUP/'逐案复核.md').write_text('\n'.join(lines)+'\n')
    print(len(items),'checkpoints',len(lines),'lines.',(SUP/'case_data.json').stat().st_size,'bytes')
if __name__=='__main__':main()
