"""Audit a frozen WorkSurface-Bench snapshot. Offline, no agent inference."""
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
REV = '3b3aef45f1e8f69416d6112c46e6e873cf522315'
REPO = 'lhpku20010120/WorkSurface-Bench'
OUT = ROOT / 'results'
OUT.mkdir(exist_ok=True)

def emit(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + '\n')

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def verify_inputs():
    meta = json.loads((DATA / 'repo.json').read_text())
    assert (meta['id'], meta['sha']) == (REPO, REV)
    paths = [item['rfilename'] for item in meta['siblings']]
    manifest = {}
    for file in sorted(DATA.iterdir()):
        if file.suffix != '.parquet' and file.name not in ('tasks.jsonl', 'LICENSE_DATA', 'release_manifest.json', 'human_audit_majority.csv'):
            continue
        matches = [f for f in paths if Path(f).name == file.name]
        assert len(matches) == 1, (file.name, matches)
        manifest[matches[0]] = sha(file)
    lock = ROOT / 'inputs.lock.json'
    content = dict(repo=REPO, revision=REV, sha256=manifest)
    if not lock.exists():
        emit(lock, content)
    assert json.loads(lock.read_text()) == content, 'Input hashes differ'
    dup = defaultdict(list)
    for name, key in manifest.items():
        if name.endswith('.parquet'):
            dup[key].append(Path(name).stem)
    return {k: v for k, v in dup.items() if len(v) > 1}

def counts(ts):
    return dict(items=len(ts), source_ids=len({t['source']['task_id'] for t in ts}),
                personas=len({t['source']['persona'] for t in ts}))

def matches(task, pattern):
    return [e for e in task['gold_evidence'] if e['surface'] == 'table' and re.search(pattern, e.get('query') or '', flags=re.I)]

def spot_check(db, task, name, value):
    # Only two explicitly inspected questions. Max over raw rows then collect all winners.
    table = matches(task, r'\border\s+by\b')[0]['table']
    assert re.fullmatch('[a-z0-9_]+', table)
    pairs = db.execute(f'SELECT {name}, {value} FROM {table}').fetchall()
    best = {}
    for label, s in pairs:
        if s is not None and s.strip():
            best[label] = max(Decimal(s), best.get(label, Decimal('-Inf')))
    winner = sorted(k for k in best if best[k] == max(best.values()))
    top = db.execute(f'''WITH a AS (SELECT {name} AS item, CAST({value} AS DECIMAL(22,6)) AS x FROM {table})
                         SELECT DISTINCT item FROM a WHERE x = (SELECT MAX(x) FROM a) ORDER BY item''').fetchall()
    assert [row[0] for row in top] == winner
    gold = task['gold_answer']
    if isinstance(gold, list):
        assert len(gold) == 1
        gold = gold[0]
    text_top = sorted({k for k, s in pairs if s == max(v for _, v in pairs if v is not None)})
    return dict(question=task['question'], field=value, published=gold, published_best_numeric=str(best[gold]),
                max_numeric=str(max(best.values())), numeric_winners=winner, published_in_numeric_winners=gold in winner,
                text_winners=text_top, published_in_text_winners=gold in text_top)

def main():
    duplicates = verify_inputs()
    tasks = [json.loads(line) for line in (DATA/'tasks.jsonl').read_text().splitlines()]
    by_id = {t['id']:t for t in tasks}
    assert len(by_id) == len(tasks)
    tab = [t for t in tasks if 'table' in t['required_surfaces']]
    both = [t for t in tab if 'rag' in t['required_surfaces']]
    pat = r'\border\s+by\b'
    ordered = [t for t in tab if matches(t, pat)]
    wider = [t for t in tab if matches(t, pat+r'|\b(?:min|max)\s*\(')]
    stats = {k:counts(ts) for k, ts in dict(all=tasks, table=tab, rag_with_table=both,
             order_by=ordered, order_by_or_extreme=wider).items()}
    manifests = []
    db = duckdb.connect(config={'threads':1})
    for path in sorted(DATA.glob('*.parquet')):
        assert re.fullmatch('[a-z0-9_]+', path.stem)
        db.execute(f'CREATE TABLE {path.stem} AS SELECT * FROM read_parquet(?)', [str(path)])
    db.execute('SET enable_external_access=false')
    # Only inventory the SQL strings from the dataset. Do not execute arbitrary dataset SQL.
    for t in wider:
        for e in matches(t, pat+r'|\b(?:min|max)\s*\('):
            f = DATA / (e['table']+'.parquet')
            manifests.append([t['id'],t['source']['task_id'],t['source']['persona'],int(bool(matches(t,pat))),
                              e['table'],sha(f) if f.exists() else '',e['query']])
    with (OUT/'candidates.csv').open('w', newline='',encoding='utf-8-sig') as out:
        w = csv.writer(out)
        w.writerow(['item','source','persona','order_by','table','local_sha256','reference_sql_do_not_show_agent'])
        w.writerows(manifests)
    checks = {tid:spot_check(db,by_id[tid],key,field) for tid,key,field in [
              ('ws_lite_288_aq001','product_name','average_order_value_cny'),
              ('ws_lite_44_aq003','feature','estimated_duration_days')]}
    assert all(not c['published_in_numeric_winners'] and c['published_in_text_winners'] for c in checks.values())
    summary = dict(revision=REV,duckdb=duckdb.__version__,counts=stats,duplicated_files_in_local_sample=duplicates,
                   parquet_files_checked=len(list(DATA.glob('*.parquet'))),targeted_spot_checks=checks)
    emit(OUT/'audit.json',summary)
    print(stats)
    print('Identical file groups',len(duplicates))
    print(checks)

if __name__ == '__main__':
    main()
