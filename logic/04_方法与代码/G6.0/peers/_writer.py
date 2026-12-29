"""Bind the published CUPMem writer mixins to explicit I/O. No transport."""
from __future__ import annotations

import json
from threading import Lock

from ._cup.core.config import PipelineThresholds, TraceConfig
from ._cup.core.engine_utils import EngineUtilityMixin
from ._cup.memory.schema import schema_prompt_text
from ._cup.query.readout import QueryReadoutMixin
from ._cup.store_layer import ProfileStore
from ._cup.write.chunker import ChunkerMixin
from ._cup.write.delta_extractor import DeltaExtractorMixin
from ._cup.write.update_resolver import UpdateResolverMixin
from ._cup.write.invalidation_resolver import InvalidationResolverMixin
from ._cup.write.stale_linker import StaleLinkerMixin
from ._cup.write.writer import SessionWriterMixin


class TraceRetriever:
    def __init__(self, backend):
        if not callable(getattr(backend, "rank", None)):
            raise ValueError("CUPMem requires an explicit retrieval backend, no fallback")
        self.backend = backend
        self.calls = []

    def rank(self, *, query_text, candidates, text_getter, top_k):
        pool = list(candidates)
        out = self.backend.rank(query_text=query_text, candidates=pool,
                                text_getter=text_getter, top_k=top_k)
        if len(out) != min(top_k, len(pool)) or len({id(e["item"]) for e in out}) != len(out):
            raise ValueError("incomplete or repeated CUP ranking")
        if not {id(e["item"]) for e in out} <= {id(e) for e in pool}:
            raise ValueError("retrieval item not from native candidate set")
        self.calls.append(dict(query=query_text, pool=[text_getter(c) for c in pool], top_k=top_k,
                               ranked=[dict(text=text_getter(e["item"]), score=e["score"]) for e in out]))
        return out


class Writer(EngineUtilityMixin, ChunkerMixin, DeltaExtractorMixin, UpdateResolverMixin,
             InvalidationResolverMixin, StaleLinkerMixin, SessionWriterMixin, QueryReadoutMixin):
    """Same write mixin order and ID counters as pipeline.py. No QA or SDK."""
    def __init__(self, send, embed):
        self.send = send
        self.llm = self
        self.embedding = TraceRetriever(embed)
        self.store = ProfileStore()
        self.thresholds = PipelineThresholds()
        self.trace_config = TraceConfig(enable_debug_trace=True)
        self.chunk_bank, self.delta_store = [], []
        self._chunk_counter = self._delta_counter = self._proposal_counter = 0
        self.schema_text = schema_prompt_text()
        self.lock = Lock()

    def _next_chunk_id(self):
        self._chunk_counter += 1
        return f"c_{self._chunk_counter:05d}"

    def _next_delta_id(self):
        self._delta_counter += 1
        return f"d_{self._delta_counter:05d}"

    def _next_proposal_id(self):
        self._proposal_counter += 1
        return f"lip_{self._proposal_counter:05d}"

    def call_json(self, system, user, *, extra_meta, extra_request_kwargs):
        # Preserve the exact CUP user message. JSON input below is an audit view.
        phase = extra_meta['phase']
        with self.lock:
            response = self.send(dict(stage="cup." + phase, system=system, user=user,
                                      input=json.loads(user), schema=None, meta=extra_meta,
                                      native_options=extra_request_kwargs or {}))
        required = {
            'session_chunker': ('chunks', list),
            'delta_extractor': ('deltas', list),
            'update_judge': ('decision', str),
            'bucket_bridge_proposer': ('affected_buckets', list),
            'latent_invalidation_proposer': ('proposals', list),
            'invalidation_judge': ('decision', str),
            'stale_support_judge': ('link_type', str),
        }
        key, kind = required[phase]
        if type(response.get(key)) is not kind:
            raise ValueError(f"{phase} requires {key}")
        return response

    def observe(self, index, text):
        return self.process_session(session=[{'role': 'user', 'content': text}],
                                    session_index=index, session_time=f"observation_{index + 1}")

    def items(self):
        entries = [x for group in self.store.active_items.values() for x in group]
        entries.extend(self.store.stale_archive)
        if len({x.item_id for x in entries}) != len(entries):
            raise ValueError('ambiguous CUP profile identity')
        return {x.item_id: x.to_dict() for x in sorted(entries, key=lambda n: n.item_id)}
