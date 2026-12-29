"""Executable checks for the selected route, separate from any model-facing module."""
from pathlib import Path
from hashlib import sha256
import json
HERE=Path(__file__).resolve().parent
def read(name):return json.loads((HERE/name).read_bytes())
def h(f):return sha256(f.read_bytes()).hexdigest()
def run():
    seq=read('results/six.json')
    total=read('results/audit.json')['total']
    core=read('results/legacy.json')
    gate=read('results/gate.json')
    tests=(HERE/'results/test_path.log').read_text()
    def passed(name):return ('test_'+name+' ') in tests and any(
        row.startswith('test_'+name+' ') and row.endswith('... ok') for row in tests.splitlines())
    runs=seq[1:]
    checks={
      'before_reader':all(set(x['trace']['called']['action'])==set(x['trace']['route']['focus']) for x in runs)
            and total['action']<total['rows'] and total['materials_input']<total['all_rows_input'],
      'no_dropped_deltas':total['additions']==67 and total['unlinked']==3,
      'truth_coverage':(total['labels_changed'],total['labels_rule'],total['labels_refresh'])==(17,1,50),
      'source_identity':total['versions']==514 and total['bodies']==349 and passed('epoch_does_not_transfer'),
      'same_context_only':passed('independent_reread') and passed('historical_instead_of_current'),
      'selective_author':total['notes']==60 and total['urgent']==30 and total['fallback_checks']==11,
      'no_false_clearance':passed('deferred_is_unknown_and_full_fallback') and all(not x['trace']['authorizations'] for x in seq),
      'authorship':total['historical']==741 and total['origins']==1062 and passed('omitted_or_unseen_not_a_read'),
      'field_reuse':passed('reuse_change_and_equal_value_switch') and passed('field_receipt_to_author'),
      'dependencies':passed('undeclared_unlinked_and_downstream') and passed('withdraw_and_reissue'),
      'safety':all(passed(s) for s in ('scope_expiry','restricted_release','overflow','changed_seal',
             'bad_reply','unregistered_calculation','changed_commission_and_rule')),
      'two_axes':core['all_equal'] and core['action']==215 and core['basis']==128 and core['overall']['uncertain_uncertain']==21,
      'old_failures_visible':total['pending']==3 and total['deferred']==45 and total['stable_in_review']==138,
      'preflight':gate['blocked']==44 and not gate['granted_comparative'] and passed('gate_precedes_work')
    }
    if not all(checks.values()):raise ValueError([k for k,v in checks.items() if not v])
    files=['entry.py','supply.py','route.py','admission.py','cases.json','capabilities.py','replay.py','score_run.py',
           'legacy.py','test_path.py','test_admission.py','results/legacy.json','results/audit.json',
           'results/gate.json','results/six.json','results/test_path.log']
    return dict(build={k:h(HERE/k) for k in files},checked=checks,scope='regression and component evidence only',
                live_quality=None,live_cost=None,superiority=None)
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,indent=1))
