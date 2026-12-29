"""StateGraph V3 and native CUPMem writes plus V3 cascade, both ending at RQ3.

The CUP-to-graph port is local. There is no scoring, provider or key access here.
Identifiers on the outside never appear as case metadata in model requests.
"""
from __future__ import annotations

from copy import deepcopy

from ._source import common, demand, digest, encode, replay, validate_source
from ._writer import Writer

CASE = "LOCAL_STREAM"


def inspect_inputs(method, history, update):
    """Read back material through the native stream or turn conversion. No prediction."""
    demand(method in ('stategraph', 'cup_cascade'), 'unknown reconstruction')
    case = deepcopy(dict(case_id=CASE, history=history, new_observation=update, query='WITHHELD'))
    validate_source(case)
    encode(case)
    original = [*history, update]
    if method == 'stategraph':
        result = [dict(id=e['observation_id'], text=e['observation_text'])
                  for e in replay.stream(case)]
    else:
        result = []
        for obs in original:
            turns = Writer.session_to_user_turns([dict(role='user', content=obs['text'])])
            demand(len(turns) == 1, 'lost CUP session turn')
            result.append(dict(id=obs['id'], text=turns[0]['content']))
    demand(result == original, 'native observation text differs')
    return result


class Interaction:
    def __init__(self, respond, trace):
        self.respond = respond
        self.requests = []
        self.responses = []
        self.trace = trace

    def send(self, request):
        packet = deepcopy(request)
        fingerprint = packet.pop("request_sha256", None)
        key = digest(encode(packet))
        demand(fingerprint in (None, key), "unexpected request hash")
        packet["request_sha256"] = key
        self.requests.append(packet)
        self.trace.append(dict(request=deepcopy(packet)))
        data = self.respond(deepcopy(packet))
        demand(type(data) is dict, "invalid structured response")
        encode(data)
        self.responses.append(deepcopy(data))
        self.trace[-1].update(response=deepcopy(data))
        return deepcopy(data)

    def drive(self, routine):
        value = None
        while True:
            try:
                packet = routine.send(value)
            except StopIteration as done:
                return done.value
            value = dict(request_sha256=packet["request_sha256"], response=self.send(packet))


def _node(item, visible, io):
    """Project exactly one *selected CUP claim* to one typed V3 node, never raw history."""
    index = item["created_session_index"]
    demand(type(index) is int and 0 <= index < len(visible), "unbound CUP item")
    demand(len(item['source_delta_ids']) == 1, "multi-source CUP item needs separate matching")
    observation_id = visible[index]["id"]
    text = item['value']
    schema = deepcopy(replay.ext.EXTRACTION_SCHEMA_V3)
    schema['properties']['states'].update(minItems=1, maxItems=1)
    system = (replay.ext.EXTRACTION_SYSTEM_V3 + "\nType this one stored CUP profile claim "
              "for dependency checks. Preserve the stored claim. Exactly one node. "
              "Evidence must come from observation_text (the profile value).")
    raw = io.drive(replay._ask('cup.profile_type', system, schema,
                      dict(case_id=CASE, observation_id=observation_id, observation_text=text,
                           bucket=item['bucket'], local_track=item['local_track'])))
    typed = replay.ext.parse_extraction_v3(raw, case_id=CASE, observation_id=observation_id,
                                           source_text=text)
    demand(len(typed) == 1, "CUP item unrepresentable as a single node")
    node = typed[0].to_dict()
    # CUP alone owns the item's old status and identity.
    node.update(state_id=item['item_id'],
                source_status='HISTORICAL' if item['status'] == 'STALE' else 'CURRENT')
    return node


def _cup_update(before, after):
    """Derive V3 root transitions exclusively from actual CUP store events."""
    demand(before.keys() <= after.keys(), "CUP old profile disappeared")
    added = {k: entry for k, entry in after.items() if k not in before}
    decisions = []
    weak = []
    for key, prior in before.items():
        item = after[key]
        if prior['status'] == 'STALE':
            demand(item['status'] == 'STALE', 'previously archived claim reactivated')
            continue
        if item["status"] == "STALE":
            last = item["revision_history"][-1]
            demand(last['event'] == 'archived', "CUP archive missing transition")
            sources = [k for k, new in added.items()
                       if last["invalidated_by_delta_id"] in new["source_delta_ids"]]
            demand(len(sources) <= 1, "ambiguous replacement")
            # For a pure withdrawal with no replacement, V3 requires an ID. Bind
            # it to the already protected root itself, never add a support node.
            decisions.append(dict(incoming_state_id=sources[0] if sources else key,
                                  existing_state_ids=[key], transition='MARK_STALE',
                                  replacement_present=bool(sources), reason=last["reason"]))
        elif item['active_strength'] == 'WEAK':
            weak.append(key)
    return {"decisions": decisions, "weak": weak}


def _finalize(case, history, new, revised, prior, first, io, native):
    """Identical V3 candidate extension, alternative support and propagation."""
    nodes = history + new
    demand(len(nodes) == len({n['state_id'] for n in nodes}), 'duplicate graph identity')
    direct = {frozenset([d["incoming_state_id"], old]) for d in revised["decisions"]
              for old in d["existing_state_ids"]}
    fresh = {n["state_id"] for n in new}
    extra, last = io.drive(replay._discover(nodes, {"history": case["history"],
        "new_observation": case["new_observation"]}, direct, fresh))
    edges = prior + extra
    direct_only = replay.cas.propagate(nodes, revised, [], {"assessments": []})
    roots = set(direct_only["roots"]) | {r["state_id"] for r in direct_only["scoped_overrides"]}
    decisions = []
    available = dict(direct_only['statuses'])
    for key in revised.get('weak', []):
        available[key] = 'DOWNWEIGHT'
    for target in sorted(replay.alt.downstream(roots, edges) - roots):
        packet = replay.alt.support_request(target, nodes, edges, roots, available)
        answer = io.drive(replay._ask('support', replay.alt.ALTERNATIVE_SUPPORT_SYSTEM,
                                       replay.alt.ALTERNATIVE_SUPPORT_SCHEMA, packet))
        decision = replay.alt.normalize_support(answer, packet)
        demand(decision["validation"]["passed"], "invalid support assessment")
        decisions.append(decision)
    final = replay.cas.propagate(nodes, revised, edges, {"assessments": decisions})
    if revised.get('weak'):
        final['downweighted_state_ids'] = sorted(set(final['downweighted_state_ids']) |
                                                set(revised['weak']))
    native.update(case_id=CASE, history_nodes=history, incoming_nodes=new, direct=revised,
                  edges=edges, discovery=[first, last], support=decisions, cascade=final,
                  external_actions=0)


def _run_graph(method, case, io, embed):
    prior_events = case["history"]
    native = {}
    if method == "stategraph":
        stream = replay.stream(case)
        old = []
        for _ in prior_events:
            old.extend(io.drive(replay._extract(next(stream))))
    else:
        cup = Writer(io.send, embed)
        logs = [cup.observe(i, obs['text']) for i, obs in enumerate(prior_events)]
        before = cup.items()
        old = [_node(item, prior_events, io) for item in before.values()]
    demand(old and len(old) == len({node['state_id'] for node in old}), 'empty or repeated historical nodes')
    context = {"history": prior_events, "new_observation": {"id": None, "text": ""}}
    prior, first = io.drive(replay._discover(old, context, set(), None))
    native['history_request_count'] = len(io.requests)
    native['history_sha256'] = digest(encode(dict(nodes=old, edges=prior,
                                                  observations=prior_events)))
    if method == "stategraph":
        event = next(stream)
        new = io.drive(replay._extract(event))
        text = event["observation_text"]
        raw = io.drive(replay._ask("revise", replay.rev.REVISION_SYSTEM_V3,
                    replay.rev.REVISION_SCHEMA_V3, dict(existing_states=old,
                    incoming_states=new, new_observation_text=text)))
        revision = replay.rev.normalize_revision_output(raw, incoming_states=new,
                                                        existing_states=old, source_text=text)
    else:
        update = case["new_observation"]
        logs.append(cup.observe(len(prior_events), update["text"]))
        after = cup.items()
        revision = _cup_update(before, after)
        new = [_node(item, [*prior_events, update], io) for key, item in after.items()
               if key not in before]
        native.update(cup_sessions=logs, cup_retrieval=cup.embedding.calls,
                      cup_before=before, cup_after=after)
    _finalize(case, old, new, revision, prior, first, io, native)
    return native


def run(method, case_id, run_id, history, update, respond, *, embed=None, trace=None):
    """respond receives one packet and returns its response object. Retain trace on failure."""
    demand(method in ('stategraph', 'cup_cascade'), 'unknown reconstruction')
    demand(isinstance(case_id, str) and case_id and case_id.strip() == case_id, 'bad case id')
    demand(isinstance(run_id, str) and run_id and run_id.strip() == run_id, 'bad run id')
    demand(callable(respond), 'explicit responder required')
    if trace is None:
        trace = []
    demand(type(trace) is list and not trace, 'requires a fresh transcript')
    # The historical adapter requires a nonempty query key but never reads it at RQ3.
    observed = inspect_inputs(method, history, update)
    case = dict(case_id=CASE, history=observed[:-1], new_observation=observed[-1], query='WITHHELD')
    io = Interaction(respond, trace)
    native = _run_graph(method, case, io, embed)
    row = common.project_sg(case, run_id, native)
    row.update(case_id=case_id, alt_support=sorted(
        d['dependent'] for d in native['support']
        if d['fully_supported'] and d['dependent'] in row['statuses']))
    return dict(method=method, prediction=row, native=native, requests=io.requests,
                responses=io.responses, observations=observed,
                retrieval=type(embed).__name__ if method == 'cup_cascade' else 'native_v3',
                scope='local_reconstruction_only', external_actions=0)
