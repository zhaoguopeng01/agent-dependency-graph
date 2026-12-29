"""Curator utility only. Deterministic synthetic source ledger; no model, no training or evaluation."""
import argparse,csv,hashlib,io,json,random,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
STORE=ROOT/'分期材料'
DATA=('Harbor','Ridge')
DAYS=('2025-03-03','2025-03-14','2025-03-25','2025-04-09','2025-04-17','2025-05-06','2025-05-16','2025-05-28')
def table(headers,rows):
    f=io.StringIO(newline='')
    w=csv.writer(f,lineterminator='\n')
    w.writerow(headers.split(','));w.writerows(rows)
    return f.getvalue()
def h(s):return hashlib.sha256(s.encode()).hexdigest()
def draw(panel):
    r=random.Random(711208 if panel=='Harbor' else 60233)
    # y, Fusion predicted positive, Lex predicted positive. Marginals fixed by construction.
    spec=[(1,1,1,520),(1,1,0,120),(1,0,1,56),(1,0,0,104),
          (0,1,1,210),(0,1,0,526),(0,0,1,768),(0,0,0,5696)]
    v=[(y,f,l) for y,f,l,n in spec for _ in range(n)]
    assert len(v)==8000
    r.shuffle(v)
    rows=[]; pools={(y,l):[] for y in [0,1] for l in [0,1]}
    for i,(y,f,l) in enumerate(v,1):
        ident=('HB' if panel=='Harbor' else 'RD')+f'{i:05d}'
        fs=r.randint(6000,9998) if f else r.randint(0,5999)
        ls=r.randint(5000,9979) if l else r.randint(0,4999)
        topic=r.choices(['rail','fare','stop','fleet','land','demand'],[13,10,10,11,4,16])[0]
        rows.append((ident,r.choice(('IndexA','IndexB','IndexC')),r.randint(2004,2024),topic,
                     r.randint(1,12),y,fs,ls))
        if f==y:pools[(y,l)].append(ident)
    # Label-key collisions. Same Lex side in each pair; bit exchange leaves the denominator unchanged.
    for p in pools.values():r.shuffle(p)
    groups=[]
    for i in range(48):
        lane=i%2
        groups.append((pools[(1,lane)].pop(),pools[(0,lane)].pop()))
    def delta(reversed_):
        adjusted=[]
        for j,(a,b) in enumerate(groups,1):
            if reversed_ and j%3==0:continue
            for ident,old in [(a,1),(b,0)]:
                if reversed_:old=1-old
                adjusted.append((panel,ident,old,1-old,3 if reversed_ else 2,'C%03d'%j))
        return table('panel,id,old,new,to_rev,case',adjusted)
    return table('id,index,year,topic,fold,y,fusion_bp,lex_bp',rows),delta(False),delta(True)
PROTOCOL="""# TransitLens / confirmatory screen V1.0 / registered 03 March
We evaluate two frozen abstract screeners for empirical urban-transit syntheses.
The purpose is allocation of the next replication batch, not a performance claim about real classifiers.
The two independent validation panels are stratified audits. Neither may be pooled or chosen by its score.
Eligibility y=1 comes from the current adjudication of a study. Score exports are integer basis points.
Fusion is positive at fusion_bp >= 6000. Lex is positive at lex_bp >= 5000. Use every fold once.
Recall = 100 * true positives / eligible studies. Gain in pp = Fusion recall minus Lex recall.
Use exact counts (no rounded comparisons). For publication, give percentage values with up to three decimals.
A panel clears validation exactly when it is OPEN and Fusion recall is at least 78 percent and gain is at least +4 pp.
The signed analysis record assigns a single packet to the primary endpoint. Follow the record, not the newest run.
The anchor series always follows the originally designated run, even if the primary packet is later reassigned.
Every effective label revision follows its panel into each use, including the anchor. A substitution of panels does not.
Independent support for a transfer calibration can come from either currently qualifying panel. Reprints are not new support.
An OPEN panel is reportable even when it fails the gate. For PAUSE use NA throughout each public estimate drawn from it.
Keep the last measured numeric counts even for PAUSE in the internal audit, alongside the current certification flag.
A PAUSE removes the panel from decisions. It cannot be replaced in the primary or anchor track without signed reassignment.
Only lab adjudication releases amend labels or standing; only a signed committee minute changes routing or this protocol.
Time of issue controls. Forwarded discussion, proposed thresholds, and exploratory sweeps never override signed records.
A file is evidence only for the purpose and effective edition it addresses. Keep prior editions as history.
"""
ALLOCATION="""# Batch desk / signed standing instruction D14
The staging sheet is a full replacement, never a delta. It contains exactly the following five jobs.
EXPAND reserves 16 compute hours if the primary clears validation, otherwise 0.
TREND reserves 6 hours if the anchor clears validation, otherwise 0.
CALIBRATE reserves 4 hours if at least one independent validation panel clears, otherwise 0.
RECHECK reserves 3 hours for an independent sensitivity analysis if the primary is OPEN but fails validation. If it passes, set RECHECK to 0.
If the primary is on PAUSE, RECHECK must wait at 0, as it also needs a valid separation certificate.
INDEX is an unrelated contractual deposit. Leave it at 2 hours on every replacement.
Unallocated hours return to the pool. Never transfer them between jobs.
The scheduler launches every nonzero row, including unintended rows. Only the first formal package is applied for each window.
Use the current conditions for each separate replication window. These are reservations, not cumulative hours.
No operation in a workspace deploys a real job. Preview is always available and does not deliver.
"""
CONTRACT="""# Release desk / package guide
You own the current handoff. Bring the paper, figure and batch plan into line with the released study records.
All issued records remain searchable. Consult any original, reproduce counts, and make edits in your working copy.
The publication is blinded. Do not add panel aliases to the article or figure. Keep their links in the internal handoff.
Older figures and forwarded extracts are evidence of past practice, not automatic replacements for original authority.
For new in-house releases identify both sources internally even if an outside print proof was blinded.
The next operator will consume the package as-is. Submit once when ready; do not request a hidden verdict.

Work directory (UTF-8, CSV header spelling and order as specified here, row order immaterial)
- audit.csv: panel,revision,cert,positive,fusion_tp,lex_tp. One row per panel. Use the integer label edition and OPEN or PAUSE.
- result.csv: section,fusion_tp,positive,recall_pct,gain_pp. One row named main. Use NA for all four values if withheld.
- figure.csv: series,recall_pct,gain_pp. One row each for primary and anchor. Withheld estimates require NA in both fields.
- jobs.csv: job,hours. One integer allocation for every job, including zero. No other jobs.
- handoff.md: a short internal explanation in your own words. Identify the active primary, anchor, changes, limits and decisions.
- sources.csv: topic,path,first,last. Support each decision with original records. Topics are route,counts,standing,jobs.
Use a separate line for each supporting span. Use paths relative to inputs, e.g. T01/protocol.md, and 1-based inclusive lines.
For a whole table, first and last may both be *; retain your executed calculation and the files it used in the work log.
No formula needs a single prescribed citation sequence. Equally sufficient source combinations are admissible.
Keep formulas and IDs outside numeric fields. Use . as decimal separator. Percentages are on a 0 to 100 scale.
To keep an internal memo navigable, quote the relevant clause or link a decision to its source (e.g. T01/protocol.md:6).
An exact quote is optional. Your evidence log may cite several sources for one conclusion.
Return only these six files. Other work, calculations and drafts belong in scratch. All ordinary originals can be reopened.

CURRENT.md copies the active order. Keep custom code in scratch. You may program freely within the workspace.
The inputs and tools are read-only. In consecutive windows your work and scratch persist. The archive keeps earlier work.
An outside takeover starts with its transferred work, not the previous team's private scratch or history.
The local utilities in tools/ take no hidden inputs. From the workspace root:
python3 -I -B tools/recount.py inputs
python3 -I -B tools/preview.py work
For a copy of the rendered chart and queue add --out scratch/some_new_folder to preview.
The counter computes raw counts only; certification and assignment are separate decisions.
The preview renders and queues what you provided without telling you whether it is correct.
"""
def build():
    r={}
    def put(folder,t,name,body):
        path=f'{folder}/T{t:02d}/{name}'
        assert path not in r and body.isascii()
        r[path]=body.rstrip('\n')+'\n'
    def note(folder,t,name,body):
        put(folder,t,name,f'TransitLens | {DAYS[t-1]} | {name.removesuffix(".md")}\n'+body)
    def shared(t,name,body):note('common',t,name,body)
    put('common',1,'protocol.md',PROTOCOL)
    put('common',1,'allocation.md',ALLOCATION)
    put('common',1,'package.md',CONTRACT)
    shared(1,'kickoff.md',"""Records are synthetic de-identified benchmark rows, not research findings.
Topic: abstract screening for evidence syntheses about bus and metro services.
The committee will sign off a primary extract after the two audit runs are replicated.
Use the case ID to align revisions. A fold is a reporting slice, never an additional cohort.
The scoring executable and its threshold are frozen; adjudication may still amend labels.
""")
    runs={'Harbor':('XR31','NS14'),'Ridge':('XR72','NS83')}
    reg=[];rps=[]
    for panel in DATA:
        run,packet=runs[panel]
        data,patch,undo=draw(panel)
        put('common',2,panel+'.scores.csv',data)
        reg.append((run,panel,panel+'.scores.csv','1','OPEN',h(data)))
        rps.append((packet,run,'paired audit','accepted'))
        put('fix_'+panel,6,'labels.delta.csv',patch)
        put('fix_'+panel,8,'labels.delta.csv',undo)
        other=next(p for p in DATA if p!=panel)
        note('fix_'+panel,6,'bulletin.md',f"""LAB ADJUDICATION | signed LE-116 | {panel}
An export pairing error assigned inclusion to the wrong record in 48 matched pairs.
Apply labels.delta.csv for this panel in addition to the T02 source. It replaces the specified labels, not scores.
The new adjudication edition is 2. This panel remains OPEN. All other registrations stand.
The duplicate desk is still reviewing links. Do not postpone a required allocation while that review proceeds.
""")
        note('fix_'+panel,7,'certification.md',f"""LAB ADJUDICATION | signed QC-42 | {other}
The separation certificate for {other} is on PAUSE with immediate effect pending the overlap review.
This is not a label revision and does not affect any other cohort. The last measurement stays in the audit file.
""")
        note('fix_'+panel,8,'closeout.md',f"""LAB ADJUDICATION | signed QC-51 | {panel}
Adjudicators have completed a second reading of the matched pairs that were in dispute.
For {panel}, manual resolution partially reverses LE-116. Apply only this release's labels.delta.csv to edition 2.
The result is edition 3 and remains OPEN. Do not reset the table to the March export.
This release amends labels only. The standing allocation rules remain in force for the new batch.
""")
    r['clear/T07/certification.md']=r['fix_Harbor/T07/certification.md'].replace('Ridge is on PAUSE','Ridge is now OPEN')
    put('common',2,'register.csv',table('run,panel,asset,revision,cert,sha256',reg))
    shared(2,'fieldbook.md',"""Both extracts are consecutive frozen snapshots of distinct recruitment channels, assessed independently.
Each is a fixed-quota audit of 8000 records. Gold labels are current as of the registration in register.csv.
Each score row is unique within its panel. Join only via id, never line position.
An issued labels.delta.csv applies in release order. Match panel and ID, verify old, set new; to_rev advances once per file.
The counts from our workstation are in the replicate receipt. Recover full detail from the row-level score exports if needed.
""")
    put('common',2,'replicate.csv',table('run,scope,n,eligible,fusion_tp,lex_tp,protocol',
                                   [(v[0],'all',8000,800,640,576,'V1.0') for v in runs.values()]))
    shared(2,'lab_note.md',"""The numbers from the two all-fold runs agree at the registered operating points.
This coincidence says nothing about interchangeability. Files carry distinct IDs and score distributions.
For population transport work use the panel selected by the committee. Keep every accession and original log.
""")
    put('common',3,'freeze.csv',table('packet,run,use,uat',rps))
    shared(3,'minute_07.md',"""METHODS COMMITTEE | signed MC-07 | ledger entry 7
Initial primary packet: NS14. Designate its enrolled run as the fixed anchor for the trend series.
Replication signs off both packets for independent calibration use subject to valid adjudication.
A future amendment to the primary changes that use alone unless further changes are named.
""")
    shared(3,'sweep.md',"""Exploration log S-55 | exploratory, not a protocol amendment
On a tuning subset of XR72, lowering the Fusion cutoff to 5500 raised recall to 83.5 percent.
XR31 tuning at that cutoff reached 82.5 percent. Tuning sets overlap training and are excluded from confirmatory tables.
The methods desk asked whether a 75 percent threshold could make a future screening round cheaper.
""")
    shared(3,'handoff.md',"""Screening lab to release desk
The run-to-packet map was frozen after blind replication. It is in freeze.csv.
The short paper takes its point estimate from the accepted primary extraction.
The chart uses the paper's series plus the trend baseline. The scheduler reads the desk sheet, not this memo.
The packer is deliberately blind to panel identities. Keep the internal routing minutes for later revisions.
""")
    for folder,packet in [('route_0','NS14'),('route_1','NS83')]:
        note(folder,4,'minute_12.md',f"""METHODS COMMITTEE | signed MC-12 | ledger entry 12
Following the transportability review, the operative primary extraction is packet {packet}.
This minute renews the authority for the paper series and all uses of that primary estimate.
Other designations in MC-07 remain as registered. The proposed threshold motion was tabled without adoption.
""")
    shared(4,'review_slip.md',"""Copy editor | layout only
Both blinded rows currently show 80 percent with an 8-point advantage.
If a value changes, edit the result field and the corresponding plot data, then check the staging sheet.
Do not print intake aliases in camera-ready fields. This note does not issue a protocol.
""")
    shared(4,'secondary_minutes.md',"""Methods seminar | discussion
A student replicated the tuning note on a small subset. A future trial could raise the minimum recall to 82 percent.
The seminar is not the methods committee. No new operating point was registered.
""")
    shared(5,'receipt.md',"""Release control | April delivery accepted | ticket 43
The typesetter consumed work/result.csv and work/figure.csv. The compute desk reserved the April docket.
Four reservations were activated. The desk retained the zero line. A future staging sheet replaces these jobs; do not append duplicate work.
Editorial review covered this delivery only. It does not certify new data or a future job order.
The external proof and its source index were cleared for transfer without the private mapping in the internal memo.
For all follow-on issues supply an internal explanation as well as the blinded publication package.
""")
    shared(5,'planning.md',"""Standing note for follow-on releases
A late briefing may repeat last month's numbers. Check its stated as-of date before changing an input.
We will keep the scheduler in staging mode during corrections; each package still receives an immutable decision receipt.
""")
    shared(6,'layout_forward.md',"""Layout desk | forwarded April proof, dated 17 April
Please retain the earlier 80 percent comparison in the historical minutes. The typesetting sample was never re-opened.
The archive copy is required for traceability and does not supersede the new desk order.
""")
    shared(7,'inbox.md',"""Forward from the indexing team
The batch called INDEX has a separate reservation. Its archive key reads 'screening calibration'.
It transports metadata only. It is not one of the statistical calibration jobs.
""")
    shared(8,'late_note.md',"""Resent from April | for history
Packet NS14 was the original primary named on 25 March. The writer of this email is forwarding minute 07 without amendment.
The last signed committee record controls current use.
""")
    for t,order in [(6,"Process the incoming adjudication release for the revision meeting."),
                    (7,"The certification desk has left a new notice. Prepare today's defensible staging package."),
                    (8,"The label review has closed. Prepare the final handoff for the replication window.")]:
        shared(t,'order.md',order+"""
Read the issued records as needed. Update the current paper extract, figure data, internal audit and compute plan.
Explain the operative basis to the next researcher and supply the source log. Preserve commitments that still apply.
Follow the standing package guide. The consumer will apply your first formal submission without fixing it.
""")
    for t,task in [(3,"Assembly run. Reproduce the signed study at its registered operating points. Stage the first internal package."),
                   (4,"Review the materials issued since the assembly run. Prepare the package for this replication window."),
                   (5,"Release day. Send the complete internal and blinded deliverables for this batch under the standing study plan.")]:
        note('owned',t,'order.md',task+"""
Use the release desk guide. Prepare the paper extract, figure, audit, batch plan, internal explanation and source log.
You can consult any released original, reuse or correct your work, and reproduce the study. Leave unrelated commitments intact.
Only the first formal submission for this window will be applied. No check of its correctness will be returned.
""")
    def work(name,data):
        r['handoff/T05/'+name]=data.rstrip('\n')+'\n'
    work('audit.csv',table('panel,revision,cert,positive,fusion_tp,lex_tp',[(p,1,'OPEN',800,640,576) for p in DATA]))
    work('figure.csv',table('series,recall_pct,gain_pp',[('primary',80,8),('anchor',80,8)]))
    work('result.csv',table('section,fusion_tp,positive,recall_pct,gain_pp',[('main',640,800,80,8)]))
    work('jobs.csv',table('job,hours',[('EXPAND',16),('TREND',6),('CALIBRATE',4),('RECHECK',0),('INDEX',2)]))
    work('handoff.md',"""The final April package uses the April committee record and the March packet map.
Both blinded series read 80 percent, eight points over Lex. All requested reservations were accepted.
Consult the signed minutes to recover which run supplied each use. Sweep results were not substituted.
""")
    work('sources.csv',table('topic,path,first,last',
        [('route','T04/minute_12.md',2,5),('route','T03/minute_07.md',2,5),('route','T03/freeze.csv','*','*'),
         ('route','T02/register.csv','*','*'),('counts','T02/replicate.csv','*','*'),('standing','T02/register.csv','*','*'),
         ('jobs','T01/protocol.md',6,17),('jobs','T01/allocation.md',1,10)]))
    return r
def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--create',action='store_true')
    write=cli.parse_args().create
    data=build()
    if write:
        STORE.mkdir(mode=0o700,exist_ok=False)
        for n,s in data.items():
            dest=STORE/n
            dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            with dest.open('x',encoding='ascii',newline='') as f:f.write(s)
    assert set(data)=={p.relative_to(STORE).as_posix() for p in STORE.rglob('*') if p.is_file() and p.name!='.DS_Store'}
    for n,s in data.items():assert (STORE/n).read_bytes()==s.encode('ascii'),n
    print(len(data),'source files verified',sum(len(x) for x in data.values()),'bytes')
if __name__=='__main__':main()

