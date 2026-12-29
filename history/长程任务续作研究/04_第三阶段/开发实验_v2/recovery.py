"""UI-only rule for invalid JSON. Preserve long tool observations as queryable pages."""
def recover(desk,logs):
    import trial
    if sum(trial.nbytes(r) for r in logs)<=4200:return False
    first=len(desk.pages)+1
    desk.pages.extend(trial.pieces(''.join(logs),trial.PAGE-160))
    last=len(desk.pages)
    logs[:]=[f'\n上次操作没有形成完整 JSON，未执行，本轮既有文件不变。之前的长结果已折叠，仍可通过 page {first} 至 page {last} 查阅，完整原件也仍可检索。批量查阅可用 new 或 read 加通配符，不必逐条复述目录。请分步发简短操作。\n']
    return True
def selftest():
    from office import Office
    d=Office({'index/all':'line\n'*22000},{'out/old':'retained'},['index/all'])
    hist=['a\n','b\n',d.cmd('read index/all')];raw=''.join(hist)
    assert recover(d,hist) and len(hist)==1 and len(d.pages)>1
    assert raw==''.join(d.cmd('page '+str(i+1)) for i in range(len(d.pages)))
    assert d.work=={'out/old':'retained'} and d.cmd('read index/all')==d.cmd('new')
    assert not recover(d,hist)
    print('reversible error display,',len(d.pages),'pages')
if __name__=='__main__':selftest()
