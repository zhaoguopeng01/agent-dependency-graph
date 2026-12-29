"""Offline checks of the local review page. Chrome uses a disposable profile for the optional UI test."""
from pathlib import Path
import html, json, re, subprocess,sys,tempfile
from independent import D, A, read, h
source=A/'交接核查.html'
raw=source.read_text()
payload=raw.split('<script id="records" type="application/json">',1)[1].split('</script>',1)[0]
examples=json.loads(payload)
assert len(examples)==27 and sum(len(k['refs'])for k in examples.values())==86
assert raw.count('<script')==raw.count('</script>')==2
assert raw.count('@@DATA@@')==0
script=raw.split('<script>')[1].split('</script>')[0]
assert not re.search(r'(?:fetch\(|XMLHttpRequest|WebSocket|innerHTML|eval\(|document\.write|\bimport\b)',script)
assert not re.search(r'<(?:img|script|link)\b[^>]*\s(?:src|href)=',raw,re.I)
ids=re.findall(r'\bid="([\w-]+)"',raw)
assert len(ids)==len(set(ids)) and set(re.findall(r'\bel\("([^"]+)"\)',script))<=set(ids)
rows=read(A/'items.json')+read('reminder/items.json')
for row in rows:
    ex=examples[str(int(row['id'][-4:]))]['arms'][row['arm']]
    assert ex['ok']==row['ok'] and ex['loads']==row['turns']-1
    assert bool(ex['core'] and not ex['conflict'])==bool(row['correct'])
assert examples['417']['arms']['evidence']['ok']==1
assert '0.1%'in examples['411']['refs']['F093847']['lines'][94]
assert all(not x['arms']['reminder']['last'] or not(set(x['arms']['reminder']['last']) & {f for f,d in x['refs'].items() if not d['prior']}) for x in examples.values())
print('source checks complete',h(source),len(rows))
test=r"""
<script>
(() => {
 const $=id=>document.getElementById(id);
 const check=(ok,label)=>{if(!ok)throw Error(label);};
 try {
   const box=$('selectCase'),dic=JSON.parse($('records').textContent);
   check(box.value==='417','start');
   check($('leftStatus').textContent==='未通过' && $('rightStatus').textContent==='严格通过','scores');
   $('next').click();check(box.value==='418','next');$('prev').click();check(box.value==='417','prev');
   let count=0;
   for(const k of Object.keys(dic)){
     box.value=k;box.onchange();
     const c=dic[k];check($('question').textContent===c.question,'question');
     check($('rules').children.length===c.rubric.length,'rubric count');
     for(const [id,obj] of Object.entries(c.refs)){
        $('doc').value=id;$('doc').onchange();$('expand').click();
        check($('extract').children.length===obj.lines.length,'line count '+id);
        check($('extract').firstElementChild.lastElementChild.textContent===(obj.lines[0]||' '),'line 1');
        $('expand').click();count++;
     }
     for(const [arm,d] of Object.entries(c.arms)){
       $('right').value=arm;$('right').onchange();
       for(const b of document.querySelectorAll('[data-v]')){
        b.click();
        const msg=$('rightData').textContent;
        if(b.dataset.v==='memo')check(msg===d.memo,'memo '+k+arm);
        if(b.dataset.v==='review')check(d.votes.every(x=>msg.includes(x.reason)),'review');
        if(b.dataset.v==='action')check(msg.includes(d.action),'action');
        if(b.dataset.v==='ops')check(msg.includes('输入中未出现'),'ops');
       }
     }
   }
   box.value="411";box.onchange();$('right').value='evidence';$('right').onchange();
   document.querySelector('[data-v="review"]').click();
   check($('extract').textContent.includes('0.1%'),'highlight');
   check(document.documentElement.scrollWidth<=innerWidth+2,'viewport '+document.documentElement.scrollWidth);
   for(const node of document.querySelectorAll('main,header,section,article,select,button,p,.panel,.line')) {
     check(node.getBoundingClientRect().right<=window.auditWidth+1,'overflow '+node.id+node.className);
   }
   document.body.dataset.verification='PASS-'+count;
 }catch(err){document.body.dataset.verification='FAIL-'+String(err);}
})();
</script>
"""
def browser():
    chrome=Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    assert chrome.is_file()
    with tempfile.TemporaryDirectory(prefix='handoff-review-',dir='/private/tmp')as home:
        wd=Path(home)
        check=wd/'review-test.html'
        for w,height in ((1220,940),(390,844)):
            # Some desktop Chrome builds impose a minimum layout viewport even when a narrower screenshot is requested.
            constrained=raw.replace('<html lang="zh-CN">','<html lang="zh-CN" style="width:%dpx;max-width:100%%">'%w)
            checks=test.replace('window.auditWidth',str(w))
            check.write_text(constrained.replace('</body>',checks+'</body>'))
            img=A/('review-test-%d.png'%w)
            args=[str(chrome),'--headless=new','--disable-background-networking','--disable-sync','--no-default-browser-check','--no-first-run',
                 '--disable-component-update','--disable-default-apps','--disable-extensions','--disable-breakpad','--metrics-recording-only',
                 '--user-data-dir='+str(wd/('session-'+str(w))),'--disable-gpu','--hide-scrollbars',f'--window-size={w},{height}',
                 '--screenshot='+str(img),'--dump-dom',check.as_uri()]
            result=subprocess.run(args,capture_output=True,text=True,timeout=95)
            status=re.search(r'<body[^>]*data-verification="([^"]*)"',result.stdout)
            print('viewport',w,'exit',result.returncode,'test',status[1]if status else 'no signal','screenshot',img.exists())
            if not status:print(result.stderr[-500:])
            assert result.returncode==0 and status and status[1]=='PASS-86' and img.is_file()
if __name__=='__main__' and sys.argv[1:]==['--render']:browser()
