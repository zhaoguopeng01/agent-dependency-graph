"""Two cheap alternatives. The only extra decisions depend on the actual previous email headers and pack lengths."""
from mailrank import *
EXTRA=('Pair','Sparse')
def add_routes(d,index,base):
    pair=base['Thread']['sent'][:2]
    def extra(r):
        total=packsize(d,[index[k]for k in r])
        assert total<=PACK
        return dict(sent=r,tokens=total)
    return dict(Pair=extra(pair),Sparse=extra([] if base['Header']['order'] else pair))
def standard(d,idx,ranking):
    methods={}
    for m,order in ranking.items():
        z,n,w=pack(d,[idx.hist[k]for k in order])
        assert all(x['ts']<d['ts']for x in z)
        methods[m]=dict(order=order,sent=[x['id']for x in z],tokens=n,skipped=w)
    return {**methods,**add_routes(d,idx.hist,methods)}
