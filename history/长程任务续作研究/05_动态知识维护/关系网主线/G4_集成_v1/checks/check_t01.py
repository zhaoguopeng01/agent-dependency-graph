"""T01-only opportunity inventory. Offline, no model, no writes in old archives.
Run with python3 -B checks/check_t01.py, add --save to save output/t01_*.
"""
import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT.parents[2] / '04_第三阶段/开发实验_v3'
SRC = OLD / 'source/pretalx/alsa2025'
CASE = OLD / 'cases/T01.json'
PLAN = ROOT / 'reports/T01_预先约定.md'
RULE = OLD / 'task_rules.md'
LOCK = {PLAN: '2499c84993902a708bbc4a7af8267b42ba3fd6dc3eb79872c35e2f447df7bc04',
        CASE: 'faeb044772835a47e5b5a91b02a6e62e4c0fb808d2d187d96ec4ab1bd89d4866',
        SRC / 'v000.json': '0fb17a0750796ce6b499e3279553b187b73f484d7035f4bba8e400d6077f5c8f',
        RULE: '0cb03661348f6295fe01dc31bc144fb05c9893f1c2ed3e387fc226eb3767199c'}


def ensure(flag, *why):
    if not flag:
        raise ValueError(why)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def original(fn):
    p = SRC / fn
    info = read(p.with_suffix(p.suffix+'.meta'))
    ensure(digest(p) == info['sha256'] and p.stat().st_size == info['size'], fn)
    return p, info


def clean(s):
    return ' '.join(s.split())


class Changelog(HTMLParser):
    """Changes are posted by date only. Respect original same-day order."""
    def __init__(self):
        super().__init__()
        self.versions = []
        self.label = None
        self.muted = False

    def handle_starttag(self, tag, attrs):
        meta = dict(attrs)
        if tag == 'details' and 'changelog-entry' in meta.get('class', '').split():
            self.label = meta['id']
        if self.label and tag == 'span' and 'text-muted' in meta.get('class', '').split():
            self.muted = True

    def handle_endtag(self, tag):
        if tag == 'details':
            self.label = None
        if tag == 'span':
            self.muted = False

    def handle_data(self, s):
        if self.label and self.muted and s.strip():
            mon, day, year = s.strip().replace(',', '').split()
            month = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split().index(mon[:3])+1
            self.versions.append((self.label, datetime(int(year), month, int(day)).date().isoformat()))


def schedule(i, version, released, filename, material):
    p, info = original(f'v{i-1:03}.json')
    schedule = read(p)['schedule']
    conf = schedule['conference']
    ensure(version == schedule['version'] and '/v/'+version+'/export/' in unquote(info['url']), i, version)
    ensure(conf['start'] > released and conf['time_zone_name'] == 'Asia/Jakarta', i, conf['start'])
    tz = ZoneInfo(conf['time_zone_name'])
    ensure(filename == f'agenda/{i:03}_{released}.tsv', filename)
    first, columns, *body = csv.reader(io.StringIO(material), delimiter='\t')
    ensure(first == [f'第{i}次收件　{released}　大会版本 {version}　当地时间'], i)
    ensure(columns == ['会务编号','日期','开始','结束','场地','标题'], columns)
    raw, roster, labels, guids = [], defaultdict(list), defaultdict(set), defaultdict(set)
    for day in conf['days']:
        for room, items in day['rooms'].items():
            for item in items:
                code = str(item['id'])
                at = datetime.fromisoformat(item['date']).astimezone(tz)
                hh, mm = map(int, item['duration'].split(':'))
                end = at + timedelta(hours=hh, minutes=mm)
                ensure(at.date().isoformat() == day['date'] and at.date() == end.date() and at < end, i, code)
                ensure(at.strftime('%H:%M') == item['start'] and item['room'] == room != '', i, code)
                if item.get('end'):
                    ensure(datetime.fromisoformat(item['end']).astimezone(tz) == end, i, code)
                slot = (day['date'], item['start'], end.strftime('%H:%M'), clean(room))
                roster[code].append(slot)
                title = clean(item['title'])
                raw.append([code, *slot, title])
                if title:
                    labels[title.casefold()].add(code)
                if item.get('guid'):
                    guids[code].add(item['guid'])
    ensure(sorted(raw) == sorted(body), i, '原始日程和旧收件不一致')
    return dict(seq=i, version=version, day=released, source=p.name, sha256=info['sha256'], url=info['url'],
                rows=len(raw), ids=len(roster)), {k: sorted(v) for k,v in roster.items()}, labels, guids


def group(roster):
    result = defaultdict(list)
    for code, slots in roster.items():
        for day, start, end, room in slots:
            result[day, room, code].append((start, end))
    return {k:sorted(v) for k,v in result.items()}


def direct(old, new, code, disputed):
    x, y = old.get(code, []), new.get(code, [])
    if len(x) > 1 or len(y) > 1 or code in disputed:
        return '待核'
    if not x:
        return '本版新列'
    if not y:
        return '本版未见'
    if x == y:
        return '应留'
    return '时地变化'


def tally(records, field='label'):
    return dict(sorted(Counter(r[field] for r in records).items()))


def delta(i, old, new, disputed, before_names, names):
    """Effective positions in full editions, never infer real cancellation."""
    union = old.keys() | new.keys()
    by_id, locations, halls = [], [], []
    dirty = set()
    alert = set()
    for code in sorted(union):
        a, b = old.get(code, []), new.get(code, [])
        label = direct(old, new, code, disputed)
        if label == '待核':
            alert.add(code)
        if label != '应留':
            dirty.add(code)
        by_id.append(dict(seq=i, code=code, label=label, before=a, after=b))

    # One merge via touched IDs, checked against full reconstruction from the current schedule.
    left, right = group(old), group(new)
    patched = dict(left)
    for code in sorted(dirty):
        for day, _, _, room in old.get(code, []):
            patched.pop((day, room, code), None)
        for k, v in group({code:new.get(code, [])}).items():
            patched[k] = v
    ensure(patched == right, i, '按键维护与整版重建不同')
    impact = defaultdict(set)
    for loc in sorted(left.keys() | right.keys()):
        day, room, code = loc
        a, b = left.get(loc, []), right.get(loc, [])
        label = ('待核' if code in alert else '应留' if a == b else
                 '新列入' if not a else '移出本表' if not b else '重排时间')
        locations.append(dict(seq=i, code=code, day=day, room=room, label=label, before=a, after=b))
        impact[day,room].add(label)
    for (day, room), labels in sorted(impact.items()):
        label = '待核' if '待核' in labels else '应留' if labels == {'应留'} else '规则连带'
        halls.append(dict(seq=i, day=day, room=room, label=label, mixed=('应留' in labels and len(labels)>1)))
    candidates = []
    for name in sorted(before_names.keys() & names.keys()):
        departing = sorted(before_names[name] - new.keys())
        incoming = sorted(names[name] - old.keys())
        if departing and incoming:
            candidates.append(dict(seq=i, label='仅同标题，身份未证实', before=departing, after=incoming))
    return by_id, locations, halls, candidates


def press(i, roster, crew, last):
    rows = {}
    for code, owner in crew.items():
        slots = roster.get(code, [])
        if len(slots) == 1:
            last[code] = slots[0], i
        value, source = last[code]
        state = '暂停' if len(slots) == 0 else '待核' if len(slots)>1 else '安排'
        day, start, end, room = value
        rows[code] = dict(owner=owner, day=day, start=start, end=end, room=room, status=state, source=source)
    for code, row in rows.items():
        for other, peer in rows.items():
            if (code != other and row['owner'] == peer['owner'] and row['day'] == peer['day']
                    and len(roster.get(code, [])) == len(roster.get(other, [])) == 1
                    and max(row['start'],peer['start']) < min(row['end'],peer['end'])):
                row['status'] = '待核'
    return rows


def press_diff(i, a, b, old, roster, bad):
    out = []
    fields = ['owner','day','start','end','room','status']
    for code, row in b.items():
        prev = a[code]
        modified = [k for k in fields if prev[k] != row[k]]
        label = direct(old, roster, code, bad) if code in old or code in roster else '应留'
        if label == '应留' and modified:
            label = '规则连带'
        notify = (prev['status']!=row['status'] or
                  (row['status']=='安排' and any(k!='end' for k in modified)))
        out.append(dict(seq=i, code=code, label=label, modified=modified,
                        need_notice=notify, before=prev, after=row))
    return out


def check_press(cutoffs):
    ref = read(OLD / 'assessment/T01.json')
    ensure(list(cutoffs) == [n+1 for n in ref['ends']], '旧版本截断')
    for k, (cut, data) in enumerate(cutoffs.items()):
        for code, row in data.items():
            ensure(all(ref['gold'][k][code][q] == v for q, v in row.items() if q!='source'),
                   '原交接参考不符', cut, code)
            ensure(ref['trace'][k]['basis'][code].startswith(f"agenda/{row['source']:03}_"),
                   '原交接来源不符', cut, code)


def drafts(cutoffs):
    """Extract locations only. No adjudication of model success, no ranking."""
    results = []
    stages = [('I0',1)] + [(a+str(s),i) for s,i in [(1,8),(2,16)] for a in 'BMFR']
    for stage, seq in stages:
        file = OLD / 'runs/G/T01' / stage / 'final.json'
        if not file.is_file():
            results.append(dict(stage=stage, seq=seq, missing=True))
            continue
        work = read(file)['work']
        docs = {}
        for name in ['out/排班.csv','out/群通知.md']:
            lines = work.get(name, '').splitlines()
            anchors = defaultdict(list)
            for n, line in enumerate(lines,1):
                for code in cutoffs[seq]:
                    if re.search(r'(?<![0-9])'+code+r'(?![0-9])', line):
                        anchors[code].append(n)
            docs[name] = dict(rows=len(lines), anchors=dict(anchors), missing=sorted(cutoffs[seq].keys()-anchors.keys()))
        results.append(dict(stage=stage,seq=seq, sha256=digest(file), docs=docs))
    return results


def inventory():
    for path, expected in LOCK.items():
        ensure(digest(path)==expected, '锁定文件发生变化', str(path))
    html, _ = original('changes.html')
    parser = Changelog()
    parser.feed(html.read_text())
    versions = parser.versions[::-1]
    case = read(CASE)
    ensure([len(f) for f in case['intake']] == [1,7,8,8], case['dates'])
    manifest = [x for batch in case['intake'] for x in batch.items()]
    ensure(len(versions)>=len(manifest)==24, '日程版本数',len(versions))
    team = csv.DictReader(io.StringIO(case['initial']['out/排班.csv']))
    crew = {row['选题号']:row['记者'] for row in team}
    ensure(len(crew)==9, '初始派单')
    result = dict(inputs=[], slots=[], rooms=[], sheets=[], suspect=[], editorial=[], windows=[])
    old_labels, old, known_guids = {}, {}, defaultdict(set)
    cutoffs, last, prev_press, press_old = {}, {}, {}, {}
    for i,(filename,material) in enumerate(manifest,1):
        version, released = versions[i-1]
        info, now, names, guids = schedule(i,version,released,filename,material)
        ensure(i == 1 or result['inputs'][-1]['day']<=released, '发布时间倒置',i)
        result['inputs'].append(info)
        for code, observed in guids.items():
            known_guids[code] |= observed
        bad = {k for k, observed in known_guids.items() if len(observed)>1}
        if i>1:
            direct_rows, line_rows, sheet_rows, suspect = delta(i,old,now,bad,old_labels,names)
            result['slots'] += direct_rows
            result['rooms'] += line_rows
            result['sheets'] += sheet_rows
            result['suspect'] += suspect
            result['windows'].append(dict(seq=i, version=version, day=released,
                  slots=tally(direct_rows), rooms=tally(line_rows), sheets=tally(sheet_rows),
                  mixed=sum(r['mixed'] for r in sheet_rows), suspect=len(suspect)))
        current = press(i, now, crew, last)
        if i in (1,8,16,24):
            if prev_press:
                result['editorial'] += press_diff(i,prev_press,current,press_old,now,bad)
            cutoffs[i], prev_press, press_old = current,current,now
        old, old_labels = now, names
    check_press(cutoffs)
    result['drafts'] = drafts(cutoffs)
    stats = dict(versions=len(manifest), pairs=len(result['windows']),
                 rows=sum(x['rows'] for x in result['inputs']),
                 press_table_edits=sum(bool(x['modified']) for x in result['editorial']),
                 press_notice_edits=sum(x['need_notice'] for x in result['editorial']),
                 draft_count=sum(not d.get('missing') for d in result['drafts']),
                 mixed_sheets=sum(x['mixed'] for x in result['sheets']), suspect=len(result['suspect']),
                 same_date_pairs=sum(v['day']==w['day'] for v,w in zip(result['inputs'],result['inputs'][1:])),
                 unchanged_pairs=[r['seq'] for r in result['windows'] if set(r['slots'])=={'应留'}])
    for k in ['slots','rooms','sheets','editorial']:
        stats[k] = tally(result[k])
    stats['press_by_cut'] = {str(i): tally([r for r in result['editorial'] if r['seq']==i]) for i in [8,16,24]}
    stats['source_checks'] = {'changelog':digest(html), 'old_scoring':digest(OLD/'assessment/T01.json'),
                              'plan':digest(PLAN), 'case':digest(CASE), 'rules':digest(RULE)}
    return dict(stats=stats, **result)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',',':'))


def review_existing(case, data):
    """Post-inventory integrity checks. Line numbers are extracted for human review, not semantic outputs."""
    target = OLD / 'runs/G/T01'
    records = []
    fields = ['owner','day','start','end','room','status']
    expected = read(OLD / 'assessment/T01.json')['gold']
    for d in data['drafts']:
        stage, seq = d['stage'], d['seq']
        parents = {1: [], 8: ['I0'], 16: ['I0',stage[0]+'1']}[seq]
        doc = read(target/stage/'final.json')
        source = [target/k/'final.json' for k in parents]
        ensure(doc['start']['parents']==list(map(digest,source)),stage,'父状态')
        last = read(source[-1])['work'] if source else case['initial']
        workhash = hashlib.sha256(json.dumps(last,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        ensure(doc['start']['work_hash']==workhash,stage,'旧稿')
        csv_text = doc['work']['out/排班.csv']
        table = list(csv.reader(io.StringIO(csv_text)))[1:]
        active = expected[{1:0,8:1,16:2}[seq]]
        ensure(len(table)==len(active) and {r[0]:r[1:] for r in table}==
               {k:[row[f] for f in fields] for k,row in active.items()},stage,'旧稿排班')
        lines=doc['work']['out/群通知.md'].splitlines()
        ensure(not d['docs']['out/群通知.md']['missing'],stage,'缺选题号')
        records.append(dict(stage=stage,seq=seq,source='runs/G/T01/'+stage+'/final.json',
                            parents=parents,sha256=d['sha256'],workhash=workhash,
                            states=dict(Counter(row[-1] for row in table)),
                            text={str(i):x for i,x in enumerate(lines,1) if x.strip()}))
    return records


def independent_tsv(case, data):
    """Cross-check changed and retained positions directly from the 24 issued TSVs."""
    def view(rows, field):
        if field=='slots':
            return {r[0]: r[1:5] for r in rows}
        if field=='rooms':
            return {(r[1],r[4],r[0]):r[2:4] for r in rows}
        sheets=defaultdict(set)
        for r in rows:
            sheets[r[1],r[4]].add((r[0],r[2],r[3]))
        return sheets

    versions=[list(csv.reader(io.StringIO(tsv),delimiter='\t'))[2:]
              for batch in case['intake'] for tsv in batch.values()]
    for field, keys in [('slots',['code']),('rooms',['day','room','code']),('sheets',['day','room'])]:
        for i, (then,now) in enumerate(zip(versions, versions[1:]),2):
            a, b = view(then,field), view(now,field)
            ensure(field!='slots' or len(a)==len(then) and len(b)==len(now),i,'不能按单编号核对')
            changed={k for k in a.keys() | b.keys() if a.get(k)!=b.get(k)}
            rows=[r for r in data[field] if r['seq']==i]
            flagged={tuple(r[x] for x in keys) if len(keys)>1 else r[keys[0]]
                     for r in rows if r['label']!='应留'}
            ensure(len(rows)==len(a.keys()|b.keys()) and flagged==changed,i,field)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--save',action='store_true')
    args = parser.parse_args()
    data=inventory()
    case=read(CASE)
    independent_tsv(case,data)
    data['text_review']=review_existing(case,data)
    for key, value in data.items():
        is_table = isinstance(value,list)
        suffix = '.jsonl' if is_table else '.json'
        p = ROOT / 'output' / ('t01_'+key+suffix)
        content = (('\n'.join(map(encode, value))+'\n') if value else '') if is_table else encode(value)+'\n'
        if args.save and not p.exists():
            p.write_text(content,encoding='utf-8')
        else:
            ensure(p.is_file() and p.read_text(encoding='utf-8')==content,p,'存档与复核内容不同或缺少存档')
    print(json.dumps(data['stats'],ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
