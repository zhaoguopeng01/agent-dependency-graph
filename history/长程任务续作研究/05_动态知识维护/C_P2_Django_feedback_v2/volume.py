"""Descriptive input composition only. No modified prompt is sent to a model."""
from feedback_run import *
def check(save):
    def last(a,part):
        msg=g.read(RUN/f'T2/{a}/{part}/request.json')['messages'][0]['content']
        pre,body=msg.rsplit('\n',1)
        data=json.loads(body)
        assert body==g.fmt(data)
        return pre,data
    out={}
    for a,part,key in [('G3','maintain','前期原件'),('B3','reread','返回原件')]:
        pre,data=last(a,part)
        ids=[x['id']for x in data[key]]
        if a=='B3':
            assert {k:v for k,v in data.items()if k!=key}==last('B3','maintain')[1]
        r=g.read(RUN/'T2'/a/'result.json')
        assert set(ids)==set(r['state']['prefetch'if a=='G3'else'reread'])
        full=count(pre+'\n'+g.fmt(data))
        data[key]=[]
        blank=count(pre+'\n'+g.fmt(data))
        out[a]=dict(step=part,ids=ids,text=full,other_text=blank,document_increment=full-blank)
    assert g.read(RUN/'T1/B3/result.json')['state']['packet']['docs']==g.read(RUN/'T1/G2/result.json')['state']['packet']['docs']
    for a in ARMS:
        r=g.read(RUN/f'T2/{a}/result.json')
        assert any({'2D05a','2D06a'}<=set(src['refs'])for src in r['answer']['sources'])
        assert all(k in r['answer']['body']for k in ['4.2.5','4.2.6','5.1','File.open'])
    stable(ROOT/'volume.json',out,save)
    print(out)
if __name__=='__main__':check('--build'in sys.argv)
