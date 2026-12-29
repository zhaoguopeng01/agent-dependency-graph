"""Price the measured logical call counts with v3 scenarios. No generation or API calls.
Default: compare against the frozen result. --write: save after all checks.
Run with Python 3 -I -S -B. Inputs are JSON, never executed.
"""
from pathlib import Path
import argparse
import hashlib
import json
from math import comb, isfinite

ROOT = Path(__file__).resolve().parents[1]
BOOK = ROOT.parent/'准备_v3_待审/费用与规模/成本情景.json'
MATRIX = ROOT/'records/diagnostics/04_initial_matmul.json'
BEFORE = ROOT/'records/diagnostics/04_before_deadlines.json'
FINAL = ROOT/'results/04_retrieval_scale.json'
TARGET = ROOT/'results/06_cost.json'
READ = lambda p: json.loads(p.read_bytes())
SHA = lambda data: hashlib.sha256(data).hexdigest()
def check(condition, reason):
    if not condition:
        raise ValueError(reason)

def quote(inp, out):
    # Integer quarter-microdollars. No discount for cached input.
    return 3 * inp + 18 * out

def usd(amount):
    return amount/4_000_000

def stable(d):
    """Everything except hardware measurements, revision tags and roundoff near 0.70."""
    r = json.loads(json.dumps(d))
    r.pop('adapter')
    r['encoder'].pop('load_ms')
    audits = r['parity']['summary']
    for row in r['runs']:
        row.pop('hardware')
        if row['independent'] is not None:
            near = row['independent'].pop('distance_to_cut')
            check(isfinite(near) and near > 1e-6, 'recheck numeric threshold')
        audits.append(row['audit'])
    for audit in audits:
        audit.pop('version')
        audit.pop('prompt_id')
    return r

def data_checks():
    m, b, r = map(READ, (MATRIX, BEFORE, FINAL))
    check(m['adapter'] == b['adapter'] != r['adapter'], 'expected version change')
    check(r['adapter'] == SHA((ROOT/'retrieval/adapter.py').read_bytes()), 'rerun I7 after adapter edit')
    intermediate=READ(ROOT/'records/diagnostics/04_before_v43.json')
    check(stable(m) == stable(b) == stable(intermediate) == stable(r), 'non-timing retrieval evidence drift')
    check(r['parity']['detailed_top10_equal'], 'failed shared units')
    items = {(z['shape'],z['entities'],z['method']): z for z in r['runs']}
    check(len(items)==len(r['runs'])==16, 'missing runs')
    for shape,(files,lines,routes) in [('transfer',(26,168,10)), ('ongoing',(28,178,50))]:
        for n in (42,12,3,1):
            a,f = [items[(shape,n,method)] for method in 'RF']
            g=f['audit']
            check(a['event_hash']==f['event_hash'], 'arm material mismatch')
            for row in (a,f):
                s=row['audit']
                check((row['files'],row['lines'],s['queries'])==(files,lines,routes), 'workload mismatch')
                check(s['errors']==s['degraded']==0 and not s['pending'] and row['restores']==1, 'unfinished')
                check(sum(s['calls'].values())==s['logical_calls'], 'counts')
            check(a['audit']['logical_calls']==0, 'R callback')
            q, rem = divmod(lines,n)
            expected = (n-rem)*comb(q,2) + rem*comb(q+1,2)
            check(expected==g['comparisons']==g['cosine_pairs']==f['independent']['pairs'], 'pair count')
            check(g['candidates']==g['verified']==g['calls']['verify']==f['independent']['candidates'], 'candidate count')
            check(g['calls']['route']==routes and g['facts']==g['calls']['halflife']==lines and
                  g['logical_calls']==lines+routes+g['candidates'], 'more than three callback kinds')
            check(len(f['stages'])==8 and f['stages'][-1]['logical_calls']==g['logical_calls']-routes, 'stages')
    return items,dict(previous_adapter=intermediate['adapter'], final_adapter=r['adapter'],
        encoder=r['encoder_fingerprint'], parity_top10=r['parity']['top10_digest'],
        matching_runs=16, scope='All four captures have the same normalized data, including payload volumes, stages, comparisons and verification counts. Excluded clocks, CPU, RSS, version IDs and numeric distance from threshold.',
        normalized_fingerprint=SHA(json.dumps(stable(r),sort_keys=True,separators=(',',':')).encode()))

def scenarios(book):
    check(book['prices']==dict(input_per_million=.75,cache_per_million=.075,output_per_million=4.5),'v3 prices')
    check(book['per_unit_cap']==dict(api=1,fixed=1.5,owner=4), 'v3 limits')
    out={}
    for name,p in book['assumptions'].items():
        units=book['usd'][name]['per_unit']
        for info in units.values():
            check(usd(quote(*info['tokens']))==info['estimated'], 'v3 quote')
        for mode,k in [('fixed',1),('owner',6)]:
            base=k*quote(*p['B'])
            check(usd(base)==units[mode+'_G']['estimated']==units[mode+'_R']['estimated'], 'executor')
            extract, life, verify, route=p[mode]
            orig=base+extract*quote(*p['F'])+(life+verify+route)*quote(*p['S'])
            check(usd(orig)==units[mode+'_F']['estimated'], 'F')
            if k==6:
                check(usd(base+p['tree']*quote(*p['M']))==units['owner_M']['estimated'], 'M')
        out[name]={key:val['estimated'] for key,val in units.items()}
    return out

def one(f,book):
    a=f['audit']
    mode,k=('fixed',1) if f['shape']=='transfer' else ('owner',6)
    cap=int(book['per_unit_cap'][mode]*4_000_000)
    count=a['logical_calls']
    bodies=f['auxiliary_o200k']['in_payload']
    # Project this artificial eight-release timeline onto six windows only to check bursts.
    cum=[row['logical_calls'] for row in f['stages']]
    windows=[count] if k==1 else [cum[2]]+[cum[i]-cum[i-1] for i in range(3,7)]+[count-cum[6]]
    check(sum(windows)==count and min(windows)>=0, 'wall window split')
    peak=max(windows)
    record=dict(shape=f['shape'], entities=f['entities'], facts=a['facts'], pairs=a['comparisons'],
        candidates=a['candidates'], callbacks=a['calls'], logical_calls=count,
        payload_input_o200k=sum(bodies.values()), per_unit_cap_usd=usd(cap),
        if_serial=dict(calls_per_window=windows,seconds_per_call_to_fill_60min=round(3600/peak,5),
                       peak_minutes={str(t):round(peak*t/60,4) for t in (1,3,5)}), levels={})
    for name,p in book['assumptions'].items():
        short_in,short_out=p['S']
        base=k*quote(*p['B'])
        # Do not price the tiny fixed replies as generated tokens. v3 already includes
        # executor inputs (tool results and all re-entry) in the base.
        inp=sum(max(words,a['calls'][kind]*short_in) for kind,words in bodies.items())
        fee=quote(inp,count*short_out)
        total=base+fee
        rec=dict(executor_usd=usd(base),aux_input=inp,aux_output=count*short_out,
            aux_usd=usd(fee),unit_usd=usd(total),over_cap=total>cap,remaining_usd=usd(cap-total),
            unit_if_raw_json_input_no_wrapper_usd=usd(base+quote(sum(bodies.values()), count*short_out)))
        if k==1:
            # Same concentration for both F transfers. S0 here uses the original placeholder.
            rec['S0_plus_S1a_before_caps_usd']=usd(quote(50000,10000)+4*base+2*total)
        if name=='central':
            max_calls=(cap-base)//quote(*p['S'])
            check(inp==short_in*count, 'need size-aware central ceiling')
            rec.update(affordable_short_calls=max_calls,affordable_verifications_if_others_fixed=max_calls-count+a['verified'],
                avg_output_limit_raw_no_wrapper=round((cap-base-3*sum(bodies.values()))/(18*count),4))
        record['levels'][name]=rec
    return record

def summarize():
    items,cross=data_checks()
    book=READ(BOOK)
    orig=scenarios(book)
    rows=[one(items[shape,n,'F'],book) for shape in ('transfer','ongoing') for n in (42,12,3,1)]
    return dict(scope='Non-scoring neutral workload. All generated calls and spend are hypothetical. No model API was used. No S0 or S1 authorization.',
        model='gpt-5.4-mini-2026-03-17',effort='medium',price_basis='v3 standard, no cache deductions',
        book_sha256=SHA(BOOK.read_bytes()),v3_prices=book['prices'],v3_per_unit_cap=book['per_unit_cap'],
        v3_usd=orig,checks=cross,pricing_rule='Keep v3 executor. For each short callback kind use max(v3 input * count, summed local JSON o200k), plus v3 output * count including reasoning. Actual API framing unknown. No generated drafts or long extraction measured. No double-counted retrieval text.',
        wall_rule='Single serial control. Transfer collapsed into one window. Ongoing combines first three releases then one window per remaining release; all 50 routes placed last. No model latency measured.',
        sensitivity=rows)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    save=parser.parse_args().write
    report=summarize()
    if save:
        TARGET.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    check(report==READ(TARGET), 'cost evidence mismatch')
    print('I7 paid API spend USD 0; 16 method rows x 4 captures matched after normalization')
    for row in report['sensitivity']:
        print(row['shape'],row['entities'],row['logical_calls'],[round(level['unit_usd'],6) for level in row['levels'].values()])
