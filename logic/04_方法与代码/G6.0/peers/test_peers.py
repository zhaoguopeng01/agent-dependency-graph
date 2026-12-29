"""Integration checks on invented, non-benchmark messages and fixed semantic replies."""
import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from jsonschema.exceptions import ValidationError

from peers import demo, demo_inputs, inspect_inputs, run, verify_sources, chain_demo
from peers._source import replay, common, digest, encode
from peers.bridge import CASE
from peers.fixture import _respond, FixtureRanking


METHODS = ("stategraph", "cup_cascade")


def variant(method, callback, *, trace=None):
    return run(method, 'not-a-model-input', 'r1', *demo_inputs(), callback,
               embed=FixtureRanking() if method == 'cup_cascade' else None, trace=trace)


def sources(out):
    return common.by_source(out['prediction'])


class ReconstructedPeers(unittest.TestCase):
    def test_sources(self):
        self.assertEqual(verify_sources(), dict(CUPMem=28, V3=18))

    def test_inputs_have_no_metadata_or_mutation(self):
        for name in METHODS:
            hist, upd = demo_inputs()
            obs = inspect_inputs(name, hist, upd)
            self.assertEqual(obs, hist + [upd])
            obs[0]['text'] = 'mutated'
            self.assertEqual((hist, upd), demo_inputs())
            for field in ('gold', 'query', 'depth', 'tags'):
                with self.assertRaises(ValueError):
                    inspect_inputs(name, hist, dict(upd, **{field: 1}))
            with self.assertRaises(ValueError):
                inspect_inputs(name, hist, hist[0])
            with self.assertRaises(ValueError):
                inspect_inputs(name, [], upd)

    def test_whitespace_loss_blocked(self):
        hist, upd = demo_inputs()
        with self.assertRaisesRegex(ValueError, 'differs'):
            inspect_inputs('cup_cascade', hist, dict(upd, text=' ' + upd['text']))

    def test_no_future_and_equal_observations(self):
        for name in METHODS:
            obj = variant(name, _respond)
            hist, upd = demo_inputs()
            end = obj['native']['history_request_count']
            self.assertGreater(end, 0)
            self.assertNotIn('24 liters', json.dumps(obj['requests'][:end]))
            self.assertIn('24 liters', json.dumps(obj['requests'][end:]))
            self.assertEqual(obj['observations'], hist + [upd])
            self.assertEqual(obj['external_actions'], 0)
            self.assertEqual(obj['scope'], 'local_reconstruction_only')
            self.assertNotIn('not-a-model-input', json.dumps(obj['requests']))
            self.assertNotIn('WITHHELD', json.dumps(obj['requests']))
            self.assertEqual(obj['prediction']['case_id'], 'not-a-model-input')
            self.assertEqual(len(obj['requests']), len(obj['responses']))
            for item in obj['requests']:
                packet = item.copy()
                self.assertEqual(packet.pop('request_sha256'), digest(encode(packet)))
            json.dumps(obj, allow_nan=False)

    def test_sg_prefix_identical_to_old_rq3_boundary(self):
        # Compare canonical requests to the actual public-snapshot driver at each stage.
        hist, upd = demo_inputs()
        generator = replay.replay(dict(case_id=CASE, history=hist, new_observation=upd,
                                       query='An unrelated downstream question'))
        obj = demo('stategraph')
        req = next(generator)
        for packet, response in zip(obj['requests'], obj['responses'], strict=True):
            self.assertEqual(packet, req)
            req = generator.send(dict(request_sha256=req['request_sha256'], response=response))
        self.assertEqual(req['stage'], 'intent')
        generator.close()

    def test_native_write_and_retrieval(self):
        obj = demo('cup_cascade')
        native = obj['native']
        self.assertEqual(len(native['cup_sessions']), 3)
        self.assertTrue(any(x['ranked'] for x in native['cup_retrieval']))
        self.assertEqual([s['delta_logs'][0]['apply_result']['applied_action']
                          for s in native['cup_sessions']], ['ADD', 'ADD', 'REPLACE'])
        self.assertEqual(native['cup_before']['p_00001']['status'], 'ACTIVE')
        self.assertEqual(native['cup_after']['p_00001']['status'], 'STALE')
        # The native profile retains p_00002. Only the ported cascade changes it.
        self.assertEqual(native['cup_after']['p_00002']['status'], 'ACTIVE')
        self.assertEqual(sources(obj)['derived'], ('STALE', True))
        self.assertNotIn('extract', {r['stage'] for r in obj['requests']})
        self.assertNotIn('revise', {r['stage'] for r in obj['requests']})
        for pkt in obj['requests']:
            if pkt['stage'].startswith('cup.') and pkt['stage'] != 'cup.profile_type':
                self.assertEqual(json.loads(pkt['user']), pkt['input'])

    def test_cup_extraction_not_backfilled_by_sg(self):
        def drop(req):
            if req['stage'] == 'cup.session_chunker' and req['input']['session_id'] == 's_001':
                return {'chunks': []}
            return _respond(req)
        obj = variant('cup_cascade', drop)
        self.assertEqual(set(sources(obj)), {'initial'})
        self.assertEqual(len(obj['native']['history_nodes']), 1)

    def test_no_embedding_fallback(self):
        with self.assertRaisesRegex(ValueError, 'explicit retrieval'):
            run('cup_cascade', 'a', 'b', *demo_inputs(), _respond)

    def test_cup_indirect_withdrawal_without_replacement(self):
        def withdrawn(req):
            decision = _respond(req)
            if decision.get('decision') == 'REPLACE':
                decision.update(decision='INDIRECT_INVALIDATE')
            return decision
        obj = variant('cup_cascade', withdrawn)
        self.assertFalse(obj['native']['direct']['decisions'][0]['replacement_present'])
        self.assertFalse(obj['native']['incoming_nodes'])
        self.assertEqual(sources(obj)['derived'], ('STALE', True))

    def test_native_invalidation_merge_and_judge_reach_status(self):
        def invalidate(req):
            stage, x = req['stage'], req['input']
            if stage == 'cup.latent_invalidation_proposer' and x['session_id'] == 's_002':
                return dict(proposals=[dict(target_bucket='finance_and_resources',
                    target_local_track='resource_linked_adjustment', target_item_id_hint='p_00002',
                    target_old_value=demo_inputs()[0][1]['text'], trigger_delta_ids=['d_00003'],
                    evidence_chunk_ids=['c_00003'], reason='Capacity is different.', confidence=1)])
            if stage == 'cup.invalidation_judge':
                return dict(decision='INDIRECT_INVALIDATE', target_item_id='p_00002',
                            reason='The capacity needed for this value is lost.')
            return _respond(req)
        obj = variant('cup_cascade', invalidate)
        final = obj['native']['cup_sessions'][-1]
        self.assertEqual(len(final['invalidation_logs']), 1)
        self.assertEqual(final['invalidation_logs'][0]['apply_result']['applied_action'],
                         'INDIRECT_INVALIDATE')
        self.assertEqual(obj['native']['cup_after']['p_00002']['status'], 'STALE')
        self.assertIn('p_00002', obj['native']['cascade']['roots'])

    def test_counterfactual_can_veto(self):
        def negative(req):
            answer = _respond(req)
            if req['stage'] == 'verify':
                answer.update(decision='NO_DEPENDENCY', direction_supported=False,
                              dependent_if_prerequisite_invalid='HOLDS')
            return answer
        for name in METHODS:
            obj = variant(name, negative)
            self.assertFalse(obj['native']['edges'])
            self.assertEqual(sources(obj)['derived'], ('CURRENT', False))

    def test_alternative_support_veto_is_applied(self):
        # Exercise the mechanism only, not the truth of the scripted assertion.
        def rescue(req):
            answer = _respond(req)
            if req['stage'] == 'support':
                eligible = req['input']['eligible_sources']
                answer.update(fully_supported=True, independence_established=True,
                              support_ids=[eligible[0]['state_id']])
            return answer
        for name in METHODS:
            obj = variant(name, rescue)
            self.assertEqual(sources(obj)['derived'], ('CURRENT', False))
            self.assertEqual(len(obj['prediction']['alt_support']), 1)

    def test_self_support_is_rejected(self):
        def fraud(req):
            answer = _respond(req)
            if req['stage'] == 'support':
                answer.update(fully_supported=True, independence_established=True,
                              support_ids=[req['input']['dependent']['state_id']])
            return answer
        for name in METHODS:
            with self.assertRaisesRegex(ValueError, 'invalid support'):
                variant(name, fraud)

    def test_weak_recomputation_not_scored_as_invalidation(self):
        def weak(req):
            answer = _respond(req)
            if req['stage'] == 'verify':
                answer.update(decision='WEAK_DEPENDENCY',
                              dependent_if_prerequisite_invalid='UNDETERMINED')
            return answer
        for name in METHODS:
            obj = variant(name, weak)
            self.assertTrue(obj['native']['cascade']['needs_recompute'])
            self.assertEqual(sources(obj)['derived'], ('DOWNWEIGHT', False))

    def test_recompute_in_direct_revision_remains_uncertain(self):
        obj = demo('stategraph')
        native = deepcopy(obj['native'])
        native['direct']['decisions'][0]['transition'] = 'RECOMPUTE'
        native['cascade'] = replay.cas.propagate(native['history_nodes'] + native['incoming_nodes'],
            native['direct'], native['edges'], {'assessments': native['support']})
        history, new_observation = demo_inputs()
        row = common.project_sg(dict(query='WITHHELD', case_id=CASE, history=history,
                                      new_observation=new_observation), 'r1', native)
        self.assertEqual(common.by_source(row)['initial'], ('UNCERTAIN', False))

    def test_failed_responses_preserved_and_no_network(self):
        for method in METHODS:
            trace = []
            with self.assertRaises((ValueError, ValidationError)):
                variant(method, lambda r: {}, trace=trace)
            self.assertEqual(trace[0]['response'], {})
            with patch('socket.socket.connect', side_effect=AssertionError('network')):
                variant(method, _respond)

    def test_lamp_chain_coverage(self):
        from fairbench.test_fairbench import synthetic
        for depth in range(4):
            msg = synthetic(depth)
            for name in METHODS:
                out = chain_demo(name, 'fixture', 'r', msg['history'], msg['new_observation'])
                self.assertEqual(sources(out)['P'], ('CURRENT', False))
                steps = out['native']['cascade']['steps']
                self.assertEqual([s['depth'] for s in steps], list(range(1, depth+1)))
                self.assertTrue(all(s['changed'] and s['effect'] == 'STALE' for s in steps))
                prior = out['requests'][:out['native']['history_request_count']]
                self.assertNotIn('offline indefinitely', json.dumps(prior))

    def test_literal_fixture_only(self):
        for name in METHODS:
            with self.assertRaises(ValueError):
                chain_demo(name, 'x', 'r', *demo_inputs())

    def test_weak_queue_behavior_recorded_not_masked(self):
        from fairbench.test_fairbench import synthetic
        from peers.chain import _answers
        msg = synthetic(3)
        def weak_first(req):
            ans = _answers(req)
            if req['stage'] == 'verify' and req['input']['source_evidence']['P'] == 'Supply Z is available.':
                ans.update(decision='WEAK_DEPENDENCY', dependent_if_prerequisite_invalid='UNDETERMINED')
            return ans
        for name in METHODS:
            out = run(name, 'fixture', 'r', msg['history'], msg['new_observation'], weak_first,
                      embed=FixtureRanking() if name == "cup_cascade" else None)
            # Reproduce the V3 snapshot's departure from the paper: weak
            # signals continue downstream and must never count as invalidations.
            self.assertEqual([s['effect'] for s in out['native']['cascade']['steps']],
                             ['DOWNWEIGHT'] * 3)
            self.assertEqual(sources(out)['H3'], ('DOWNWEIGHT', False))
