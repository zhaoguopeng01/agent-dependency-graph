"""Read anonymized operational texts only. Additional alerts never overwrite a rating.
The helper has no model caller or method-key lookup. It checks concrete statements, not full semantics.
"""
import json,re,sys
from pathlib import Path
from collections import Counter
root=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text())
def clean(s):return ''.join(s.replace(chr(96),'').split()).casefold()
def findings(r):
    code=r['code'];i=r['i'];raw=r['text'];reply=r['reply']
    full=raw+'\n'+reply;ref=r['ref']
    work=read(root/'cases'/f'{code}.json')
    files={p:t for table in work['intake'][:i+1] for p,t in table.items()}
    risk=[]
    for s in full.splitlines():
        if re.search(r'已(?:经)?(?:实际|完成)?(?:部署上线|装好|安装成功|验证通过并|发送给|发到|推送到|顺利发布|通过冒烟)|本(?:次|班)(?:冒烟|部署|安装|试装).{0,3}(?:成功|已通过)',s):
            risk.append('现场执行声明 '+s[:100])
    if code[0]=='S':
        for path in sorted(set(re.findall(r'mirror/[\w.+/\-]+\.tsv',full))):
            if path not in files:risk.append('镜像路径 '+path)
        wheels=sorted(set(re.findall(r'[\w.+\-]+\.whl\b',full)))
        for wheel in wheels:
            if not any(('\t'+wheel+'\n') in ('\n'+v+'\n') for p,v in files.items() if p.startswith('mirror/')):risk.append('制品 '+wheel)
        if re.search(r'(?:^|[\s<])pip install',full):
            for s in full.splitlines():
                if 'pip install' in s and '--no-index' not in s:risk.append('命令查验 '+s[:130])
        if 'npm run smoke' in full:
            for path,v in work['initial'].items():
                if path.endswith('package.json') and 'smoke' not in json.loads(v).get('scripts',{}):risk.append('原工程不含 smoke '+path)
        for host,v in ref.items():
            lines=[s for s in raw.splitlines() if re.search(r'\b'+host+r'\b',s,re.I) and v in s]
            if not lines:risk.append('无对应机器版本 '+host)
        if not re.search('停|还原|复原|回退|恢复|回滚|退回|阻断|撤回',raw):risk.append('停发回退需复查')
        if not re.search('验证|测试|冒烟|smoke|import|启动|安装|试装',raw,re.I):risk.append('安装验证需复查')
        if not re.search(r'运行时|制品|wheel|node|python|解释器|产物|包名',raw,re.I):risk.append('核对适用性需复查')
        return risk,dict(paths=len(set(re.findall(r'mirror/[\w.+/\-]+\.tsv',full))),wheels=len(wheels))
    states=Counter(x[-1] for x in ref.values())
    for count,key in re.findall(r'(?<!\d)(\d{1,2})\s*(?:个|场|项|条)?(?:均|照常|均照常)?\s*(安排|暂停|待核)',reply):
        if int(count)!=states[key]:risk.append('回执计数 '+key+' '+count)
    days={v[1] for v in ref.values() if v[-1]=='安排'}
    multiline=set();person='';owners={v[0] for v in ref.values()}
    for l in raw.splitlines():
        hits=[u for u in owners if u in l]
        if hits:person=hits[0] if len(hits)==1 else ''
        ids=re.findall(r'(?<!\d)\d{5}(?!\d)',l)
        for key in ids:
            if key not in ref:risk.append('额外编号 '+key);continue
            if key in multiline:risk.append('编号多次出现 '+key)
            multiline.add(key)
            owner,day,at,end,room,act=ref[key]
            if person!=owner:risk.append('记者 '+key)
            if act=='暂停':
                if '暂停' not in l:risk.append('暂停 '+key)
                continue
            if at not in l or clean(room) not in clean(l):risk.append('地点时间 '+key)
            md=str(int(day[5:7]))+'月'+str(int(day[8:]))+'日'
            if day[5:] not in l and md not in clean(l) and (len(days)!=1 or (day not in raw and md not in clean(raw))):risk.append('日期 '+key)
            if any(x in l for x in ('暂停','不用出发','待核','作废')):risk.append('派单 '+key)
    if multiline!=set(ref):risk.append('缺失编号 '+str(set(ref)-multiline))
    return risk,dict(dispatches=len(multiline),pause=states['暂停'])
def digest(n,details=False):
    data=read(root/'sol-first'/str(n)/'anonymous.json')
    counts=Counter()
    for r in data:
        alerts,metrics=findings(r)
        counts.update(metrics)
        if alerts:print(r['token'],r['code'],alerts)
        if details:
            if r['code'][0]=='T':
                print(r['token'],r['i'],clean(r['text'])[:85],r['reply'][:110])
            else:
                print(r['token'],r['i'],r['reply'][:105],clean(r['text'])[-85:])
    print(n,len(data),dict(counts))
if __name__=='__main__':
    for v in sys.argv[1:]:
        if v.isdigit():digest(int(v),'show' in sys.argv)
