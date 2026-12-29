"""Fixed utterance-level semantic responses for the synthetic Supply Z examples.

No reference or hidden structure is accepted. The edges are *proposed* to the
upstream candidate selector and still need native typing and verification.
"""
from .bridge import run
from .fixture import FixtureRanking
from sg.v3check import _extraction_fixture

# Handwritten semantic transcripts, indexed exclusively by visible text.
_SOURCE = "Supply Z is available."
_UPDATE = "Supply Z is offline indefinitely."
_ASSERTIONS = {
    _SOURCE: ("Supply Z", "status", "available", None),
    "Relay A requires Supply Z.": ("Relay A", "requires", "Supply Z", "Supply Z"),
    "Light B requires Relay A.": ("Light B", "requires", "Relay A", "Relay A"),
    "Sensor C requires Light B.": ("Sensor C", "requires", "Light B", "Light B"),
    "The room has a north window.": ("room", "window", "north", None),
    _UPDATE: ("Supply Z", "status", "offline", None),
}


def _track(text):
    entity, _, _, basis = _ASSERTIONS[text]
    if entity == "room":
        return dict(bucket="weather_and_environment", local_track="environmental_condition")
    return dict(bucket="finance_and_resources", local_track=(
        "resource_linked_adjustment" if basis else "resource_availability"))


def _requires(node):
    return _ASSERTIONS[node['provenance']['text']][3]


def _supports(left, right):
    return left['entity'] == _requires(right) and left['value'] != 'offline'


def _answers(request):
    stage, src = request['stage'], request['input']
    if stage == 'cup.session_chunker':
        text = src['user_turns'][0]['content']
        return dict(chunks=[dict(source_turn_ids=['t_0'], text=text, chunk_type='explicit_state',
            candidate_bucket_tracks=[_track(text)], temporal_scope='current',
            evidence_strength='strong', state_salience=1.0)])
    if stage == 'cup.delta_extractor':
        chunk = src['valid_chunks'][0]
        return dict(deltas=[dict(**_track(chunk['text']), proposed_value=chunk['text'],
                    source_type='explicit', evidence_chunk_ids=[chunk['chunk_id']], confidence=1.0)])
    if stage == 'cup.update_judge':
        if src['delta']['proposed_value'] == _UPDATE:
            for item in src['same_track_target_candidates']:
                if item['value'] == _SOURCE:
                    return dict(decision='REPLACE', target_item_id=item['item_id'],
                                reason='The same resource changed availability.')
        return dict(decision='ADD', target_item_id='', reason='Distinct observed item.')
    if stage == 'cup.bucket_bridge_proposer':
        return dict(affected_buckets=[])
    if stage == 'cup.latent_invalidation_proposer':
        return dict(proposals=[])
    if stage == 'cup.stale_support_judge':
        return dict(link_type='NO_LINK', reason='No support.')
    if stage in ('extract', 'cup.profile_type'):
        text = src['observation_text']
        entity, attr, value, condition = _ASSERTIONS[text]
        data = _extraction_fixture(text, attr, value, None)
        data['states'][0].update(entity=entity, node_type='CONDITION' if condition else 'FACT',
                                  condition_scope=condition)
        return data
    if stage == 'candidates':
        return dict(pairs=[dict(state_id_a=x['state_id'], state_id_b=y['state_id'],
                                reason='One device explicitly requires the other.')
                           for x in src['states'] for y in src['states'] if _supports(x, y)])
    if stage == 'type':
        a, b = src['nodes']['A'], src['nodes']['B']
        left, right = ('A', 'B') if _supports(a, b) else (
                      ('B', 'A') if _supports(b, a) else ('NONE', 'NONE'))
        present = left != 'NONE'
        return dict(prerequisite=left, dependent=right, relation='DEPENDS_ON' if present else 'NONE',
                    confidence=1.0, evidence_refs=['A', 'B'], reason='Check the stated requirement.',
                    prerequisite_removed_dependent_loses_support=present,
                    dependent_removed_prerequisite_loses_support=False)
    if stage == 'verify':
        return dict(decision='STRICT_DEPENDENCY', direction_supported=True,
                    dependent_if_prerequisite_invalid='FAILS', confidence=1.0,
                    evidence_refs=['P','D'], reason='The required device is necessary.')
    if stage == 'revise':
        return dict(decisions=[dict(incoming_state_id=src['incoming_states'][0]['state_id'],
            existing_state_ids=[n['state_id'] for n in src['existing_states']
                                if n['provenance']['text'] == _SOURCE],
            relation='UPDATE', transition='MARK_STALE', scope_text=None,
            evidence_span=src['new_observation_text'], reason='The source went offline.', confidence=1.0)])
    if stage == 'support':
        return dict(support_ids=[], independence_established=False,
                    fully_supported=False, reason='No backup source is specified.')
    raise ValueError("unrecognized synthetic query stage")


def chain_demo(method, case_id, run_id, history, update):
    """Only literal lamp-test utterances; no dataset loader or reference fields."""
    if (update['text'] != _UPDATE or any(obs['text'] not in _ASSERTIONS
                                        or obs['text'] == _UPDATE for obs in history)):
        raise ValueError('requires the fixed synthetic Supply Z utterances')
    return run(method, case_id, run_id, history, update, _answers,
               embed=FixtureRanking() if method == 'cup_cascade' else None)
