from budget7 import *
NAMES={'9':'科研末期','13':'发布末期','wrong2':'错误上稿转日常','wrong3':'错误上稿再预演','2':'正确上稿转日常','3':'正确上稿再预演','8':'科研中期','11':'发布取消','12':'发布重开','14':'授权回归一','15':'授权回归二'}
def table(header,rows):
    def cell(x):return str(x).replace('|','｜').replace('\n','<br>')
    return '\n'.join('|'+'|'.join(map(cell,r))+'|' for r in [header,['---']*len(header)]+rows)+'\n'
def yn(x):return '是' if x else '—'
def build_tables():
    r=read(H/'r1.scores.json');q=read(PIN);a=read(H/'audit.json')['r1']
    m={(str(x['k']),x['key']):x for x in r['details']['second']}
    p='# 上期稿位置复核\n\n[阶段结论](00_阶段把关.md) · [原判及独立复核](r1.scores.json) · [修订前](scores.json)\n\n共 134 个时点位置。原判与复判保留各自粒度。S 为仅按字段与范围，F 为去除未变化的适用边界，G 为修订后增加用途复查。未列入重点复查不代表旧信息有效。\n'
    y='# 当期影响判读与交付提示\n\n[方向判据](edge_review/rubric.md) · [原始定位及候选](r1.lock.json) · [消融及送达检查](audit.json)\n\n原稿字符起点按零起算。M 是独立 Sol 判断，Y、N、X、U 依次为有影响、无影响、关系不成立、无法确定。纯规则先删除全部语义候选与其提示再重算。送达仅指显式关系，原件、前稿全文与全部选中位置仍在。\n'
    for k in map(str,TRIALS):
        z=q['positions'][k]['plan'];nodes=z['nodes']
        rows=[]
        for x in r['details']['primary']:
            if str(x['k'])!=k:continue
            i=x['key'];b=m[k,i];n=nodes[i]
            rationale=n['stop'] or (' / '.join(sorted({e['purpose'] for e in z['arcs'] if e['dst']==i and e['state']=='复核'})) if x['G'] and not x['F'] else n['why'])
            rows.append([i,n['text'],x['label'],b['label'],yn(x['S']),yn(x['F']),yn(x['G']),rationale,x['why'],b['why']])
        p+='\n## '+NAMES[k]+'\n\n'+table(['位置','旧稿原文','原判','复判','S','F','G','本轮依据','原判理由','复判理由'],rows)
        if k not in map(str,REAL):continue
        rows=[]
        for x in a['rows']:
            if str(x['k'])!=k:continue
            i,j=x['src'],x['dst'];u=next(e for e in z['arcs'] if e['src']==i and e['dst']==j)
            rows.append([i+' → '+j,nodes[i]['text'][:23],nodes[j]['text'][:23],x['label'],yn(x['source']),yn(x['pure']),x['semantic'],yn(x['G']),yn(x['sent']),'/'.join(x['read']) or u['state'],x['why']])
        y+='\n## '+NAMES[k]+'\n\n'+table(['方向','出发句开头','使用句开头','影响判读','起点','纯规则','M','G','送达','推定用途','判读理由'],rows)
    u='# 接手验收逐件记录\n\n[费用账](budget.json) · [逐字检查](evidence.json) · [提交锁](r1.lock.json)\n\n各批按匿名交付统计。同一行多个方法共用同一份答卷，不能相加作为独立样本。第三批只复用已验收回执。\n'
    for j in (1,2,3):
        b=F/f'b{j}'
        rows=[];judges=read(b/'judge.json')
        for code,(k,arms) in read(b/'arm.json').items():
            v=judges[code];g=next(x for x in read(b/'gate.json')['rows'] if x['code']==code)
            rows.append([NAMES[str(k)],code,'/'.join(arms),yn(v['pass']),yn(v['strict']),g['count'],v['reason']])
        u+=f'\n## 第 {j} 批\n\n[完整答卷及当期所见](live/b{j}/blind.json) · [判读](live/b{j}/judge.json) · [分批验收](live/b{j}/gate.json)\n\n'+table(['任务','匿名标识','方法','主判','严格','词元','依据及边界'],rows)
    return {'02_逐项复查.md':p,'03_方向与送达.md':y,'04_接手与核查.md':u}
if __name__=='__main__':
    for f,s in build_tables().items():
        p=H/f
        if not p.exists():p.write_text(s)
        assert p.read_text()==s
        print(f,len(s))
