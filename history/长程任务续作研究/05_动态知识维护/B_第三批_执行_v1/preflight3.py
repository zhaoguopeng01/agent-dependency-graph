"""Check user-only transmission, two unrelated fresh turns, anonymous input and output, history and replay."""
from trial3 import *
def synthetic(offline):
    class Demo:
        through="2001-02-03T23:59:59Z"
        def listing(self):return 'Example only.'
        def operation(self,q):
            for i in range(450):yield "sample",i+1,str(i)*230
    d=Desk(Demo(),'W','N',{},'示例')
    logs=[]
    for _ in range(5):
        obs=d.fetch(['read @/sample'])
        need(obs['queued'] and obs['shown'],'pagination')
        logs.append(obs)
    txt,fold=d.prompt(logs,34000,170)
    need(0<fold<5 and len(txt)<=LIMIT and d.fetch(['more 1'])['shown']==[1],'re-read')
    need(calc('2**3 + sqrt(16)')==12 and json.loads(stats('2; 1 2 3'))['p_less']==0.5,'calc')
    try:calc("open('sample')")
    except ValueError:pass
    else:raise ValueError('code execution')
    if not offline: install()
    used=[]
    for r in 'HW':
        field='handoff' if r=='H' else 'order'
        prompt='本轮仅为传输测试，请用'+field+' 字段填写 39 乘 4 的纯数字结果。其余数组和字符串请留空。'
        answer,bill=isolated(prompt,SCHEMA[r],QC/'fixture'/r,offline)
        resp=json.loads(answer)
        need(resp[field]=='156' and resp['ops']==[],'arithmetic')
        used.append(bill)
    need(used[0]['thread']!=used[1]['thread'],'shared thread')
    for r in 'HW':
        check_file(QC/'fixture'/r/'mask.json',dict(id=sha(r)[:8],date=Demo.through,delivery='156'),offline)
    shapes={}
    for tag in ORDER:
        shelf=Shelf(tag)
        try:
            h=Desk(shelf,'H','R',{},'示例')
            t=h.fetch(['topic'])
            need(not t['queued'] and len(t['text'])>1000,'input')
            shapes[tag]=dict(archive=shelf.snapshot(),topic=sha(t['text']),chars=len(t['text']),opening=sha(h.start))
        finally:shelf.close()
    obj=dict(folded=fold,request_chars=len(txt),usage=used,windows=shapes)
    check_file(QC/'synthetic.json',obj,offline)
    print("Synthetic checks OK",fold,[r['total'] if 'total' in r else r['input']+r['output'] for r in used])
if __name__=="__main__":
    if sys.argv[1:]==['live']:synthetic(False)
    else:synthetic(True)
