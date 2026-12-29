"""Generate a stand-alone user snapshot without mapping any score to a method."""
from bridge import *
from collections import Counter
from html import escape
from zoneinfo import ZoneInfo
from datetime import datetime
TARGET={'I0','B1','M1','B2','M2','B3','M3'}
def cards():
    plans=read(ROOT/'selection.json');names={t['code']:t['name'] for t in plans}
    batches=[]
    for n in range(1,7):
        nstr=str(n);codes=[f'{k}{n:02d}' for k in 'ST']
        q=ROOT/'qc'/nstr;d=ROOT/'masked'/nstr
        r=read(q/'release.json') if (q/'release.json').exists() else {}
        pack=read(d/'pack.json') if (d/'pack.json').exists() else []
        seen=[]
        for m in 'QG':
            p=[ROOT/'runs'/m/c for c in codes]
            done=[read(v) for base in p for v in base.glob('*/final.json')]
            core=[v for v in done if v['key'] in TARGET]
            usage=[read(v) for base in p for v in base.glob('*/step*/usage.json')]
            v1=(q/'initial.json').exists() or (q/f'priority/{m}-initial.json').exists() or (q/f'lanes/{m}-2.json').exists()
            v2=(q/'first.json').exists() or (q/f'priority/{m}-first.json').exists() or (q/f'lanes/{m}-10.json').exists()
            v3=(q/'post.json').exists() or (q/f'priority/{m}-post.json').exists() or (q/f'lanes/{m}-36.json').exists()
            active=[q for base in p for q in base.glob('*/step*/try*/start.json') if not (q.parent/'answer.json').exists() and not (q.parent/'transport.json').exists()]
            openjobs=[q for base in p for q in base.glob('*/state.json') if not (q.parent/'final.json').exists()]
            readers=len(list((d/m).glob('*/reading.json')))
            if r:state='已联合核查'
            elif pack:state='已评读，等联合核查' if readers==len(pack) else '评读中'
            elif len(core)==14:state='主对照完成，等联合核查'
            elif active:
                step=active[-1].parents[1].name[-3:]
                domain='软件' if active[-1].parents[3].name.startswith('S') else '会议'
                state=f'{domain} · 第 {int(step)} 次调用中'
            elif openjobs:state='交接处理中'
            elif done:state='已封存，待核查或继续'
            else:state='尚未开始'
            solo=(ROOT/'sol-first'/str(n)/'checked.json').is_file()
            if m=='Q' and (ROOT/'paused-local/subjects-paused.json').exists():state='本地暂停'
            if m=='G' and solo and not r:state='Sol 关键字段已核对'
            if m=='G' and not solo and len(core)==14:state='本批完成，核对字段'
            seen.append(dict(solo=solo,state=state,model=m,submitted=sum(v['status']=='done' for v in core),closed=len(core),extra=len(done)-len(core),
                    calls=len(usage),units=sum(u['input']+u['output'] for u in usage),
                    seconds=sum(u['wall'] for u in usage),retry=sum(u['retries'] for u in usage),
                    aborted=sum(v['status']!='done' for v in core),
                    checkpoints=[v1,v2,v3],readers=len(list((d/m).glob('*/reading.json')))))
        batches.append(dict(n=n,codes=codes,names=[names[c] for c in codes],models=seen,checked=bool(r),pack=len(pack),
                decisions=(q/'decisions.json').is_file(),blind=(d/'report.json').is_file(),complete=all(x['closed']==14 for x in seen)))
    return batches
def page():
    batches=cards();rows=[s for b in batches for s in b['models']]
    n=sum(x['closed'] for x in rows);more=sum(x['extra'] for x in rows);sent=sum(x['submitted'] for x in rows)
    qc=sum(b['checked'] for b in batches)
    now=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M')
    q0,g0=[sum(x['closed'] for x in rows if x['model']==m) for m in 'QG']
    nsolo=sum(v['models'][1]['solo'] for v in batches)
    done_sol=nsolo==6 and g0==84
    frozen=(ROOT/'paused-local/subjects-paused.json').exists()
    highlight='<a href="关键实验.html">查看 Sol 关键实验与研究判断 ↗</a>' if done_sol and (ROOT/'关键实验.html').exists() else ''
    summary='Sol 已完成全部 12 个项目的关键交接与六批初核。' if done_sol else 'Sol 依次核查全部 12 个项目。'
    if frozen:summary+='Qwen 已按要求暂停，保留工作副本。'
    body=''
    for b in batches:
        p=b['n'];u,v=b['models'];names=' ＋ '.join(escape(t) for t in b['names'])
        detail='已联合复核' if b['checked'] else '匿名交付复查中' if b['blind'] else '匿名复原中' if b['pack'] else '执行中' if u['calls']+v['calls'] else '待开始'
        if v['solo'] and not b['checked']:detail='Sol 已初核'
        label=(f'<a href="qc/{p}/release.json">{detail} ↗</a>' if b['checked'] else detail)
        if v['solo'] and not b['checked']:label=f'<a href="sol-first/{p}/checked.json">Sol 已初核 ↗</a>'
        body+=f'<section><header><span><em>{p:02d}</em>{names}</span><small>{label}</small></header>'
        for x in b['models']:
            who='Qwen 27B' if x['model']=='Q' else 'GPT Sol'
            bar=''.join(f'<i class="{"on" if j<x["closed"] else ""}"></i>' for j in range(14))
            marks=''.join(f'<span class="{"yes" if y else "no"}">{"✓" if y else "·"} {z}</span>' for y,z in zip(x['checkpoints'],['建档','首轮','全程']))
            if b['pack']:marks+=f'<span>评读 {x["readers"]}/{b["pack"]}</span>'
            body+=f'<article class="{x["model"]}"><b>{who}</b><div class="bar" title="每格为一次交接">{bar}</div><strong>{x["closed"]} / 14</strong><div class="muted">{x["state"]}　·　{x["calls"]} 次请求　·　{x["aborted"]} 次未按时提交</div><div class="checks">{marks}</div></article>'
        body+='</section>'
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>第三阶段 · 执行与质控进度</title>
<style>
:root{{font:16px/1.6 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;color:#172f3b;background:#f5f5f0;font-variant-numeric:tabular-nums}}
*{{box-sizing:border-box}}main{{max-width:1050px;margin:42px auto 80px;padding:0 22px}}nav,header,.checks{{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}}nav,small,.muted,footer{{font-size:13px;color:#55676d}}
h1{{font-size:clamp(28px,5vw,44px);letter-spacing:-.03em;line-height:1.23;margin:26px 0 12px}}p{{margin:0 0 23px;max-width:850px;color:#475c64}}
.summary{{display:grid;grid-template-columns:repeat(4,1fr);background:#153842;color:white;border-radius:14px;margin:24px 0;padding:22px;gap:16px}}
.summary div{{font-size:14px;color:#c2d7de}}.summary b{{display:block;font-size:clamp(22px,3vw,33px);font-weight:600;color:white}}
section{{background:white;border:1px solid #dfe4df;border-radius:12px;margin:0 0 14px;overflow:hidden}}
header{{padding:15px 22px;border-bottom:1px solid #e6ebe8;font-weight:620}}
em{{display:inline-block;font-style:normal;font-size:13px;color:#648088;letter-spacing:.05em;margin-right:13px}}
article{{display:grid;grid-template-columns:100px 1fr 70px;align-items:center;gap:5px 20px;padding:13px 22px}}
article+article{{border-top:1px solid #eef1ef}}.bar{{display:grid;grid-template-columns:repeat(14,1fr);gap:3px}}
i{{display:block;height:15px;background:#e8edea;border-radius:2px}}.Q i.on{{background:#0c827a}}.G i.on{{background:#4669a3}}
strong{{text-align:right}}.muted{{grid-column:2/3}}.checks{{grid-column:3/4;grid-row:2;justify-content:flex-end;flex-wrap:nowrap;font-size:12px;white-space:nowrap}}
.no{{color:#829195}}.yes,a{{color:#006960}}a{{text-underline-offset:3px}}footer{{margin:28px auto}}footer a{{margin-right:22px}}@media(max-width:930px){{main{{margin:24px auto;padding:0 6px}}.summary{{grid-template-columns:repeat(2,1fr)}}.summary,header,article{{padding:13px}}.bar{{gap:1px}}i{{height:11px}}article{{grid-template-columns:82px 1fr 53px;gap:6px;font-size:13px}}.muted,.checks{{grid-column:1/-1;grid-row:auto;justify-content:flex-start;font-size:12px}}}}
</style></head><body><main>
<nav><span>长程任务续作研究　/　第三阶段 · 开发验证</span><time>快照更新于北京时间 {now}</time></nav>
<h1>Sol 先行核查进度</h1>
<p>{summary}每批一项软件维护和一项会议派单，每项一次建档和两种方法各三次续作。进度格只计主对照，另有 {more} 次附加交接。{highlight}</p>
<div class="summary"><div>Sol 主对照<b>{g0} / 84</b></div><div>Sol 初核<b>{nsolo} / 6 批</b></div><div>Qwen 主对照{' · 暂停' if frozen else ''}<b>{q0} / 84</b></div><div>联合核查<b>{qc} / 6 批</b></div></div>
{body}
<footer><p>本页记录统一工具界面的实际状态。按时提交只表示在预算内完成提交，整套文件能否使用还需核对原件和通知。前两版与资格检查独立列账。Sol 的先行核查与尚待完成的联合验收分开列示。请以页首快照时间为准。</p>
<a href="Sol先行核查.md">Sol 先行安排</a><a href="主对照优先约定.md">执行次序</a><a href="项目与交接清单.md">12 项任务与来源</a><a href="统计复核约定.md">评分口径</a><a href="并行运行说明.md">并行与隔离</a><a href="../开发实验_v1/首批技术中止.md">首次技术处置</a><a href="../开发实验_v2/首轮运行核查.md">第二次复核</a><a href="接口修订记录.md">统一收尾规则</a></footer>
</main></body></html>"""
if __name__=='__main__':
    doc=page()
    tmp=ROOT/'运行进度.tmp';tmp.write_text(doc);tmp.replace(ROOT/'运行进度.html')
    print('snapshot',len(doc))
