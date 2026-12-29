"""Build a static, local Chinese approval page. All research text is taken from this package."""
from pathlib import Path
from html import escape as esc
from urllib.parse import unquote
from markdown_it import MarkdownIt
from bs4 import BeautifulSoup
import json
D=Path(__file__).resolve().parent
R=D.parent
md=MarkdownIt('commonmark',{'html':False}).enable('table')
records=json.loads((D/'packet_checks.json').read_text())
sources=json.loads((D/'sources.json').read_text())
keys=['start','soft','desk','design','grade','record']
pages={next(R.glob(f'{n:02d}_*.md')).name:key for n,key in enumerate(keys)}
def page(name):
    p=next(R.glob(name+'*.md'))
    s=BeautifulSoup(md.render(p.read_text()),'html.parser')
    for a in s.select('a[href]'):
        href=unquote(a['href'])
        if href in pages:a['href']='#'+pages[href]
        if href=='把关.html':a['href']='#start'
        if not a['href'].startswith('#'):a['target']='_blank';a['rel']='noopener noreferrer'
    for table in s.select('table'):
        table.wrap(s.new_tag('div',attrs={'class':'wrap','tabindex':'0'}))
    return s
def link(path,name):return f'<a href="{esc(path)}" target="_blank" rel="noopener noreferrer">{esc(name)}</a>'
def example(key,desc,head,blurb,notes,selected):
    short=key[:1].lower()
    anchor='soft' if short=='a' else 'desk'
    result=[f'<div class="case {short}"><div class="cap"><span>{esc(desc)}</span><h2>{esc(head)}</h2><p>{esc(blurb)}</p></div>']
    buttons,panels=[],[]
    for r in records:
        if r['case']!=key: continue
        i=r['slot']
        name=short+str(i)
        dt=r['local'][5:10].replace('-','/')
        label=('<span class="first">建档 · </span>' if i==0 else '')+dt
        buttons.append(f'<button type="button" aria-controls="{name}" aria-pressed="{str(i==selected).lower()}">{label}</button>')
        prompt=f'{key}/{i}/委托.md'
        req=(R/prompt).read_text().split('\n\n')[0].strip()
        title=f"{r['local'][:10]} {r['local'][11:16]} {'UTC' if short=='a' else '温哥华'}"
        row=f"建档 {r['total']:,} 份" if i==0 else f"新增 {r['incoming']} 份 · 可查 {r['total']:,} 份"
        items=[]
        for x in sources:
            if x['case']!=key or x['slot']!=i:continue
            f=x['path']
            if f.endswith('.txt') and ('/news/' in f or '/120all/' in f or '/coin/' in f):
                title2=(R/f).read_text().splitlines()[0]
            else:title2=f.split('/',2)[-1]
            items.append('<li>'+link(f,title2)+'</li>')
        if i==0:
            if short=='a':items.insert(0,'<li>'+link('review/sources/snapshot/fastapi-0.110.1.tar.gz','完整源码归档，包含下列八份仓库摘件')+'</li>')
            for folder in ('archive','desk','ops'):
                for p in sorted((R/key/'0'/folder).glob('*')):
                    if p.is_file():items.insert(0,'<li>'+link(str(p.relative_to(R)),p.name)+'</li>')
        hidden='' if i==selected else ' hidden'
        panels.append(f'<div class="panel" id="{name}"{hidden}><div class="meta">{title} ｜ {row}</div><div class="prompt">{esc(req)}</div>'
              +f'<div class="side"><b>评审看什么　</b>{esc(notes[i])}</div>'
              +f'<details><summary>查看本次收到的材料</summary><ul>{"".join(items)}</ul></details>'
              +f'<div class="fold">{link(prompt,"完整委托原话")}<a href="#{anchor}">全部交接与验收依据 ↓</a></div></div>')
    return ''.join(result)+f'<div class="tabs" role="group" aria-label="{desc}交接日期">{"".join(buttons)}</div>'+''.join(panels)+'</div>'
soft=example('A_软件','A　软件维护','把十组测试合成一份报告','测试工作流　/　切换单　/　放行检查',[
  '此时的共享上传方式还可用。保留或采用当时可行的兼容方案，都能通过。',
  '维护期将越过旧工具停用日。只改版本号会造成多个组合写入同名制品，测试数据会不完整。',
  '发布了界面和大型运行器通知。原方案若可用，没有必要重写。',
  '平台调整上传默认值。十组数据仍须到达汇总步骤，值班员还得能按文件取到报告。'],3)
desk=example('B_排程','B　现场排程','三名记者，九场采访','后台派单表　/　可直接转发的群置顶',[
  '按会前资料保留九个选题。未来通知还没收到，不能提前撤单。',
  '两场活动的地点已经变化。记者今晚应到 Plaza B，周四演讲则在 Georgia B。',
  '两场采访取消。同一时段新增的办公答疑没有获编辑台派单，不能自行把记者改派过去。',
  '演讲提醒没有产生新任务。旧排班可直接保留，置顶仍要让记者知道明天哪场不用去。'],2)
top=page('00_')
cards=''.join(f'<article id="{key}"><a class="back" href="#start">回到概览 ↑</a>{page(name[:3])}</article>' for name,key in pages.items() if key!='start')
html=f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><title>第三阶段 · 长程任务交接审阅</title><style>{(D/'style.css').read_text()}</style></head>
<body><header><nav class="rail"><a href="#start"><span class="wide">长程任务续作研究</span><span class="narrow">概览</span></a><a href="#soft"><span class="wide">软件样例</span><span class="narrow">软件</span></a><a href="#desk"><span class="wide">排程样例</span><span class="narrow">排程</span></a><a href="#design"><span class="wide">对照设计</span><span class="narrow">设计</span></a><a href="#grade"><span class="wide">验收规则</span><span class="narrow">验收</span></a><a href="#record"><span class="wide">材料核对</span><span class="narrow">材料</span></a></nav></header>
<main><section id="start"><div class="kicker"><b>待确认 · 未运行模型</b><span>第三阶段　/　2026.12.18</span></div>
<h1>新情况出现后，智能体能否把整套交付改对？</h1>
<p class="intro">同样的资料和复核机会下，按旧交付逐项检查，能否让下一班更经常拿到可直接执行的成果？选择日期可查看当时的委托与收件，评审提示不会发给模型。</p>
<div class="grid">{soft}{desk}</div>
<p class="note">两例均为公开历史回放，团队岗位与交接要求为模拟。每个项目建档后继续交接三次，文件可自由查阅。示例只用于把关，不计入研究样本。</p>
<div class="review"><h2>本次请把关三项决定</h2>{top.find('ol')}<div class="band">{top.find_all('p')[-1]}</div></div></section>
{cards}<footer>{link("00_把关摘要.md","可编辑的审阅摘要")}　·　{link("03_实验方案.md","可编辑的实验方案")}　·　<a href="#start">回到概览</a></footer></main>
<script>for(const box of document.querySelectorAll('.case'))for(const b of box.querySelectorAll('button'))b.addEventListener('click',()=>{{
 for(const u of box.querySelectorAll('button')){{u.setAttribute('aria-pressed',String(u===b));document.getElementById(u.getAttribute('aria-controls')).hidden=u!==b;}}
}})</script></body></html>"""
(R/'把关.html').write_text(html)
print('review page',len(html.encode()),'bytes')
