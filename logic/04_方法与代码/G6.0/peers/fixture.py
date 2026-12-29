"""Synthetic calibration of transport only. Never connect this responder to a benchmark."""
from .bridge import run
from sg.v3check import _OBSERVATIONS, _extraction_fixture


def demo_inputs():
    rows = [dict(id=obs[0], text=obs[1]) for obs in _OBSERVATIONS]
    return rows[:-1], rows[-1]


class FixtureRanking:
    """Canned order for the tiny test. No encoder, no lexical fallback."""
    def rank(self, *, query_text, candidates, text_getter, top_k):
        return [dict(score=1.0, item=item) for item in list(candidates)[:top_k]]


def _profile(text):
    by_text = {x[1]: x[0] for x in _OBSERVATIONS}
    key = by_text[text]
    return dict(bucket='finance_and_resources', local_track=(
        'resource_linked_adjustment' if key == 'derived' else 'resource_availability'))


def _respond(request):
    stage, src = request["stage"], request["input"]
    if stage == 'cup.session_chunker':
        text = src['user_turns'][0]['content']
        return dict(chunks=[dict(source_turn_ids=['t_0'], text=text, chunk_type='explicit_state',
                    candidate_bucket_tracks=[_profile(text)], temporal_scope='current',
                    state_salience=1.0, evidence_strength='strong')])
    if stage == 'cup.delta_extractor':
        chunk = src['valid_chunks'][0]
        return dict(deltas=[dict(**_profile(chunk['text']), proposed_value=chunk['text'],
                                source_type='explicit', evidence_chunk_ids=[chunk['chunk_id']],
                                confidence=1.0)])
    if stage == 'cup.update_judge':
        previous = src['same_track_target_candidates']
        return dict(decision='REPLACE' if previous else 'ADD',
                    target_item_id=previous[0]['item_id'] if previous else '',
                    reason='One currently stated capacity.')
    if stage == 'cup.bucket_bridge_proposer':
        return dict(affected_buckets=[])
    if stage == 'cup.latent_invalidation_proposer':
        return dict(proposals=[])
    if stage == 'cup.stale_support_judge':
        return dict(link_type='NO_LINK', reason='Independent task.')
    if stage in ('extract', 'cup.profile_type'):
        _, text, attr, value, basis = next(obs for obs in _OBSERVATIONS if obs[0] == src["observation_id"])
        if text != src["observation_text"]:
            raise ValueError("fixture observation mismatch")
        return _extraction_fixture(text, attr, value, basis)
    if stage == 'candidates':
        nodes = src['states']
        pairs = [] if len(nodes) > 2 else [dict(state_id_a=nodes[0]['state_id'],
                 state_id_b=nodes[1]['state_id'], reason='Half capacity depends on capacity.')]
        return dict(pairs=pairs)
    if stage == 'type':
        by_obs = {n['provenance']['observation_id']: k for k,n in src['nodes'].items()}
        yes = set(by_obs) == {'initial','derived'}
        return dict(prerequisite=by_obs['initial'] if yes else 'NONE',
                    dependent=by_obs['derived'] if yes else 'NONE',
                    relation='DERIVED_FROM' if yes else 'NONE',
                    confidence=1.0, evidence_refs=['A','B'], reason='Evaluate recorded input.',
                    prerequisite_removed_dependent_loses_support=yes,
                    dependent_removed_prerequisite_loses_support=False)
    if stage == 'verify':
        return dict(decision='STRICT_DEPENDENCY', direction_supported=True,
                    dependent_if_prerequisite_invalid='FAILS', confidence=1.0,
                    evidence_refs=['P','D'], reason='The stated formula needs capacity.')
    if stage == 'revise':
        return dict(decisions=[dict(incoming_state_id=src['incoming_states'][0]['state_id'],
            existing_state_ids=[src['existing_states'][0]['state_id']], relation='UPDATE',
            transition='MARK_HISTORICAL', scope_text=None,
            evidence_span=src['new_observation_text'], reason='Capacity changed.', confidence=1.0)])
    if stage == 'support':
        return dict(support_ids=[], independence_established=False,
                    fully_supported=False, reason='Value changed.')
    raise ValueError('unexpected stage ' + stage)


def demo(method, case_id='LOCAL_VOLUME_FIXTURE', run_id='r1'):
    history, update = demo_inputs()
    return run(method, case_id, run_id, history, update, _respond,
               embed=FixtureRanking() if method == 'cup_cascade' else None)
