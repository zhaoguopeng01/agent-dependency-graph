"""Offline human inspection index. No inference. Generate internal Markdown ready for local use."""
from prepare import D,read,write
from urllib.parse import quote
import csv,statistics as st
from grade import ARMS
def csvrows(path):
 with path.open(encoding='utf-8-sig')as f:return list(csv.DictReader(f))
def md(text):
 return str(text).replace('|',r'\|').replace('\n',' ')
def link(label,path):return '['+md(label)+']('+str(path)+')'
def tc():
 data=D/'analysis'
 scores=read(data/'tc_items.json');res=read(data/'tc_summary.json')
 trig=read(D/'judge/tc.json');tasks=read(D/'meta/tasks.json');cat=read(D/'meta/catalog.json')
 pin=read(D/'sources.json')['tc39']['notes']
 def source(ref):
    path=cat[ref['doc']]['path'].removeprefix('notes/')
    return f"https://github.com/tc39/notes/blob/{pin}/{quote(path)}#L{ref['opening']}-L{ref['closing']}"
 byid={(x['id'],x['arm']):x for x in scores}
 ds={(x['id'],x['arm']):x for x in csvrows(data/'exposure.csv')}
 rep={(x['id'],x['arm']):x for x in csvrows(data/'replay.csv')}
 ids=list(dict.fromkeys(x['id']for x in scores))
 lines=['# 逐项回看 · 会议跟进',
 '','每个提案只计一次。下表按锁定顺序展示。✓ 表示结构化交付验收通过，× 表示未通过。点击符号可看实际简报。阶段号为当届新增阶段，H 表示当届未晋级，问号表示条件尚未解除。点击各阶段号可看官方原件。来源档案数不含模型自己的简报和处置队列。','',
 '| 提案 | 三次决定 | 短档案→长档案 | 首次 | 续报 | 短 | 长 | 重排 | 补证 | 长档案实际取回文件数 |',
 '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|']
 for k in ids:
    title=md(k+' '+tasks[k]['title'])
    seq=' → '.join(link(g['outcome'],source(g))for g in trig[k])
    branches=' | '.join(link('✓' if byid[k,a]['ok'] else '×',f'../out/{k}/{a}/brief.md')for a in ARMS)
    lines.append(f"| {title} | {seq} | {byid[k,'short']['files']} → {byid[k,'full']['files']} | {branches} | {byid[k,'full']['touched']} |")
 lines+=['','## 曝光、执行和复核位置','',
 '原文曝光只记录已经送入请求的行。仅列出文件名不计，检索命中一行也会计入文件覆盖。正文数排除以 Markdown 标题符开头的行。基准行指锁定的关键依据之一，某些议题还存在同义原话。补证组的附件单独计为曝光，不累计到自主取回的文件数。输入词元包含多轮重复的既有上下文。用时为实验接口各调用累计秒数，未计调度、人工复核和工具执行。']
 labels=['建档','续报','短档案','长档案','反向枚举','附关键原文']
 for k in ids:
    refs=trig[k];task=tasks[k]
    lines+=['',f"### {k}　{md(task['title'])}",'',
       '截至 '+task['checkpoints'][-1]+' 届。'+link('补充原件片段',f'../supplement/{k}.txt')+'。']
    for i,g in enumerate(refs):
        lines.append('- '+chr(65+i)+'　'+g['month']+'　'+link(g['doc']+' 第 '+str(g['anchor'])+' 行',source(g))+'　'+g['outcome']+' → '+g['action'])
    lines+=['','| 分支 | 结果 | 队列 | 实际决定 | 最新基准行送达 | 取回文件 / 含正文 / 建档前 | 模型调用 | 输入 / 输出词元 | 秒 |',
              '|---|---|---|---|---|---:|---:|---:|---:|']
    for a,name in zip(ARMS,labels):
        z=byid[k,a];w=ds[k,a];r=rep[k,a];path=f'../out/{k}/{a}/'
        label=link(name,path+'final.json')
        status=link('通过'if z['ok']else r['errors']or'未通过',path+'brief.md')
        act=link('队列',path+'queue.json')
        raw=read(D/'out'/k/a/'final.json');actual=' → '.join(x['value']for x in raw['answer']['brief'])
        end='随附'if a=='evidence'else('未见'if z['no_anchor']else'是')
        lines.append(f"| {label} | {status} | {act} | {md(actual)} | {end} | {z['touched']} / {w['body_docs']} / {w['pre_A']} | {z['turns']} | {z['inp']:,} / {z['out']:,} | {z['seconds']:.1f} |")
        assert int(w['ok'])==z['ok']==int(r['ok'])
 (data/'会议逐项核查.md').write_text('\n'.join(lines)+'\n')
 print('TC projects',len(ids))
def rev():
 data=D/'analysis'
 if not (data/'revision_summary.json').exists():return
 from revision_tasks import SPECS
 from revision_run import ARMS as REV
 rr=read(data/'revision_summary.json');rows=read(data/'revision_items.json')
 index={(x['id'],x['arm']):x for x in rows}
 lines=['# 逐项回看 · 版本修订','',
    '仅用于本地非商业研究。[数据来源和处理说明](../revision_protocol.md)。数值是对工作记录的读取结果，未验证其在外部世界是否成立。✓ 和 × 仅代表结构化验收。详见简报、交接表和 [复算明细](revision_items.csv)。','',
    '| 项目 | 当前 / 近两版 / 全部版本数 | 当前 | 近两版 | 全部 | 重排 | 重复关键行 | 等长对照 |',
    '|---|---:|---:|---:|---:|---:|---:|---:|']
 names=['当前','近两版','全部','重排','关键行','等长对照']
 for k in rr['included']:
    counts=' / '.join(str(index[k,a]['versions'])for a in REV[:3])
    flags=' | '.join(link('✓'if index[k,a]['ok']else'×',f'../revision_out/{k}/{a}/brief.md')for a in REV)
    lines.append(f"| {k} {SPECS[k][0]} | {counts} | {flags} |")
 for k in rr['included']:
    topic,task,intent,fields,vals,code,focus=SPECS[k]
    lines+=['',f'### {k}　{topic}','','工作要求为'+task,intent,'','依次核对'+fields+'。','',
      '标注为 '+'、'.join(map(str,vals))+'，处置码 '+code+'。','',
      '| 分支 | 产物 | 实际值 | 处置 | 最新版本引证 | 验收 | 输入 / 输出词元 |',
      '|---|---|---|---|---|---|---:|']
    for a,label in zip(REV,names):
        r=index[k,a];rel=f'../revision_out/{k}/{a}/'
        desc=link(label,rel+'brief.md');file=link('表',rel+'handover.json')
        lines.append(f"| {desc} | {file} | {md(r['predicted'])} | {md(r['observed_route'])} | {md(', '.join(r['sources']))} | {'✓' if r['ok'] else '×'} | {r['inputs']} / {r['outputs']} |")
 (data/'修订逐项核查.md').write_text('\n'.join(lines)+'\n')
 print('Revision profiles',len(rr['included']))
if __name__=='__main__':tc();rev()
