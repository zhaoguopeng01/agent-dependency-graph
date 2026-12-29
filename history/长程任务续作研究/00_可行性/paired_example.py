"""One controlled fixture, not a model evaluation. Rebuild offline from the locked data."""
import csv
import io
import json
import re
from collections import Counter
from audit import DATA, OUT, emit, sha, verify_inputs, duckdb

SOURCE = 't154__user_behavior_data_20250215.parquet'
BASE = OUT / 'example'
TASK = ('Update the cumulative traffic report using the entire original event file plus the new batch. '
        'Count only actions equal to view. Write report.json with page and views for the unique leader. '
        'Write next.json with audit_page equal to that leader and review_days kept at 7. '
        'Both batches contain distinct events. Do not change the old files.\n')

def to_csv(rows):
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator='\n').writerows([('page', 'action'), *rows])
    return buffer.getvalue()

def oracle(db, files):
    # Count from the on-disk CSVs using two implementations.
    views = Counter()
    for f in files:
        with f.open(newline='') as src:
            views.update(row['page'] for row in csv.DictReader(src) if row['action'] == 'view')
    assert len(views) > 1 and views.most_common(2)[0][1] > views.most_common(2)[1][1]
    leader, n = views.most_common(1)[0]
    sql_counts = dict(db.execute("SELECT page, count(*) FROM read_csv(?, header=true, all_varchar=true) WHERE action='view' GROUP BY page",
                                 [list(map(str, files))]).fetchall())
    assert sql_counts == dict(views)
    return {'report.json': {'page':leader,'views':n},'next.json': {'audit_page':leader,'review_days':7}}

def check(candidate, target):
    return all(candidate.get(k) == v for k,v in target.items())

def main():
    verify_inputs()
    db = duckdb.connect()
    events = db.execute('SELECT page, action FROM read_parquet(?) ORDER BY _source_row_id', [str(DATA / SOURCE)]).fetchall()
    raw = to_csv(events)
    # File name, number of events, token frequencies and total byte size match.
    # Only the page-action bindings differ. The added events are synthetic.
    variants = {
        'A': [('pricing','click'),('faq','view'),('news','view'),('pricing','click')],
        'B': [('pricing','view'),('faq','click'),('news','click'),('pricing','view')],
    }
    a,b = (to_csv(v) for v in variants.values())
    assert len(a.encode())==len(b.encode()) and Counter(re.findall(r'\w+',a))==Counter(re.findall(r'\w+',b))
    expected = {}
    original = {}
    for branch, events in variants.items():
        p = BASE / 'inputs' / branch
        p.mkdir(parents=True,exist_ok=True)
        (p/'old.csv').write_text(raw)
        (p/'batch.csv').write_text(to_csv(events))
        (p/'task.txt').write_text(TASK)
        prior = oracle(db,[p/'old.csv'])
        assert prior['report.json']=={'page':'home','views':2}
        for filename,content in prior.items():
            emit(p/('previous_'+filename),content)
        original[branch] = {f.name:sha(f) for f in p.iterdir() if f.name!='batch.csv'}
        expected[branch] = oracle(db,[p/'old.csv',p/'batch.csv'])
    assert original['A']==original['B']
    assert expected['A']==prior and expected['B']['report.json']=={'page':'pricing','views':3}
    assert not check({**expected['B'],'next.json':prior['next.json']},expected['B'])
    assert not check({**expected['B'],'next.json':{'audit_page':'pricing','review_days':8}},expected['B'])
    assert not check(prior,expected['B']) and check(prior,expected['A'])
    assert not check(expected['B'],expected['A'])
    emit(BASE/'expected_do_not_show_agent.json',{'seed':'ws_lite_154_aq003','synthetic_update':True,
          'independent_seeds':1, 'model_runs':0, 'baseline':prior, 'expected':expected,
          'input_sha_excluding_batch':original['A']})
    print('Independent seed: 1. Model calls: 0. Test fixtures passed.',expected)

if __name__ == '__main__':
    main()
