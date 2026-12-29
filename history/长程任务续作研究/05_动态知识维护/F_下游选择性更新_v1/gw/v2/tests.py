"""Local control checks. Artificial records never enter performance or accuracy."""
from mechanism import *

for arm in ('event','reverse'):
    q=Registry(arm)
    def row(event,k,kind,n,v):
        return dict(event=event,id=k,role=kind,map=n,version=v)
    q.update(row('S000101a','x','bat','m.fits','2'))
    assert not q.state['x'][0]
    q.update(row('S000101b','b','map','m.fits','2'))
    assert not q.state['x'][0]
    q.update(row('S000101a','a','map','M.fits','3'))
    assert q.state['x']==(True,True)
    q.update(row('S000101a','a1','map','M.fits','2'))
    assert q.state['x']==(True,False)
    q.update(row('S000101a','w','withdraw',None,None))
    assert q.state['x']==(False,False)
    assert q.hist['x']['version']=='2'
    q.update(row('S000101a','a2','map','M.fits',None))
    assert q.state['x']==(True,False)
for label,dest,version in [('foo.fits','foo.fits,1','1'),('Foo.fits,2','foo.fits','2'),
                           ('foo.fits','foo.fits',None),('foo.fits','foo.fits,0','0')]:
    line=f'[{label}](https://example.org/S000101a/files/{dest})'
    assert recover_version(line,FILE.search(line),'S000101a')['version']==version
for label,dest in [('foo.fits,1','foo.fits,2'),('foo.fits','bar.fits,2')]:
    line=f'[{label}](https://example.org/files/{dest})'
    try:recover_version(line,FILE.search(line),'S000101a')
    except ValueError:continue
    raise AssertionError(line)
print('synthetic controls OK')
