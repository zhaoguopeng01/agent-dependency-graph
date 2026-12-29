"""Check denominators, exposure, timestamps and downstream records before opening second-stage probes."""
from survey import *
import subprocess
def readcsv(p):return list(csv.DictReader(p.open(encoding='utf-8-sig')))
def sha(p):return h(p.read_bytes())
def evidence():
    X=db()
    pr=ROOT/'protocols/01_调查范围.md'
    seal=json.loads(pr.with_suffix('.lock.json').read_text())
    assert seal['program']==sha(ROOT/'acquire.py') and seal['protocol']==sha(pr)
    files=json.loads((SRC/'manifest.json').read_bytes())
    assert len(files)==20 and len({r['url'] for r in files})==20 and seal['time']<min(x['time']for x in files)
    for p in P:
        cert=json.loads((OUT/f'{p}.check.json').read_bytes())
        for d in MONTHS:
            fn=SRC/f'{p}_{d}.mbox'; fmd=json.loads(fn.with_suffix('.json').read_text())
            assert fmd in files and fmd['sha256']==sha(fn) and fmd['bytes']==fn.stat().st_size
            assert cert['monthly'][fn.name]==len(re.findall(rb'^From dev-return-[0-9]+-',fn.read_bytes(),re.M))
        assert not cert['cross_archive'] and not cert['missing_mid']
        for k in cert['duplicate_mid']:
            assert any(v['id']!=k and v['mid']==X[k]['mid']and v['body_sha']==X[k]['body_sha'] and v['subject']==X[k]['subject']for v in X.values())
        assert not any(VOTE.search(X[k]['subject']) for k in cert['missing_body'])
        for r in load(p):
            if r['parent']:assert X[r['parent']]['j']<r['j']
    peer=ROOT/'audit/independent'
    a=readcsv(peer/'主题候选归属.csv')
    b=readcsv(B1/'subjects.csv')
    assert len(a)==len({r['id']for r in a})==len(b)==809
    assert {r['id']for r in a}=={r['id']for r in b}
    assert {r['id']for r in a if r['role']=='开票'}=={r['start'] for r in input_rows()}
    a=readcsv(peer/'Airflow分包核对.csv');b=readcsv(B1/'components.csv')
    assert len(a)==len(b)==180
    assert {(r['start'],r['provider'],r['candidate'],dict(pass_='announced',excluded='excluded',cancel='canceled')[r['status']+'_'if r['status']=='pass'else r['status']],r['version_in_announcement'])for r in a}=={(r['start'],r['provider'],r['rc'],r['action'],r['announced'])for r in b}
    allhours=readcsv(B1/'gaps.csv')
    assert len(allhours)==9 and all(r['inside72']=='True' and r['within_decision_thread']=='False' for r in allhours)
    assert sum(r['inside24']=='True'for r in allhours)==8 and sum(r['global_distance']=='1'for r in allhours)==4
    assert all('4.0.x' not in X[k]['body']for k in 'S37925 S37926 S37938 S37941'.split())
    assert all(k in X['F22866']['subject']+X['F22866']['body']for k in ('February 21, 2025','January 26, 2025'))
    assert '1.16.0rc1' in X['F23229']['subject'] and '1.0.1rc1' in X['F23229']['body']
    assert X['F22971']['body'].count('�') and len(candset(X['F22971']['body']))==89
    assert 'correcting' in X['F22460']['top'] and X['F22460']['parent']=='F22456'
    assert 'awaiting a conclusion' in X['S37831']['body'] and 'mistakenly' in X['S37954']['body']
    assert 'final release' in X['M144089']['body'] and 'final release' in X['M144215']['body']
    assert 'final release' not in X['M144140']['body']
    later=json.loads((SRC/'later_commits.json').read_bytes())
    assert {r['pr']for r in later}=={'49984','50253','50197'}
    for y in later:
        assert any('Closes #'+y['pr'] in s for s in y['closed_by'])
        assert (X['S37954']['ts']<y['when']<X['S37958']['ts'] and y['branch']=='branch-4.0') if y['pr']=='49984'else (X['S38081']['ts']<y['when']<C2 if y['pr']=='50253' else X['S38117']['ts']<y['when']<X['S38180']['ts'])
    seen=readcsv(B1/'ballots.csv')
    assert [r['id']for r in seen if r['cue']=='True'and r['explicit']=='False']==['F22456','F22531']
    print('OK protocol / 20 months / references / 809 subject records / 71 starts / 180 provider decisions / 3 commits / exposure')
if __name__=='__main__':evidence()
