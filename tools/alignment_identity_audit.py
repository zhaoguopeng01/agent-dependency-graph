"""Issue #1: outcome-blind state identity + offline ambiguity audit.

Independent diagnostic; it never modifies or replaces the sealed evaluator.
Only the archive audit, after grouping by provenance, reads decision fields.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
PREDICTIONS = Path("evidence/predictions.tsv")
ROSTER = Path("logic/05_实验记录/G60-SCB-FIVE-001/逐题核对.csv")
DIMENSIONS = ("case", "sources", "object_id", "attribute_id", "period_id", "purpose_id")
METHODS = ("cup_cascade", "edge_cascade", "full_context", "g60", "stategraph")


@dataclass(frozen=True)
class Identity:
    """Canonical, independently defined historical identifiers, not free-text guesses.

    Missing fields are None, never wildcards. Source IDs are scoped to the case.
    A period identifies the historical state version, not its current validity;
    a purpose distinguishes otherwise identical facts used for different decisions.
    """
    case: str
    sources: tuple[str, ...] | None
    object_id: str | None
    attribute_id: str | None
    period_id: str | None
    purpose_id: str | None

    @classmethod
    def parse(cls, row: dict) -> Identity:
        if set(row) != set(DIMENSIONS):
            raise ValueError("identity fields only; outcomes and extra fields prohibited")
        def token(v):
            if v is None:
                return None
            if not isinstance(v, str) or not v or v != v.strip():
                raise ValueError("identity identifiers must be canonical nonempty strings")
            return v
        case = token(row["case"])
        if case is None:
            raise ValueError("case required")
        raw = row["sources"]
        if raw is not None:
            if not isinstance(raw, (list, tuple)) or not raw:
                raise ValueError("sources must be a nonempty sequence or null")
            parts = [token(x) for x in raw]
            if None in parts or len(set(parts)) != len(parts):
                raise ValueError("missing or repeated source identifier")
            sources = tuple(sorted(parts))
        else:
            sources = None
        return cls(case, sources, *(token(row[name]) for name in DIMENSIONS[2:]))

    @property
    def complete(self) -> bool:
        return all(getattr(self, k) is not None for k in DIMENSIONS)

    def canonical_id(self) -> str | None:
        if not self.complete:
            return None
        payload = [getattr(self, k) for k in DIMENSIONS]
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False,
                                         separators=(",", ":")).encode()).hexdigest()


def compare(left: Identity, right: Identity) -> dict[str, str]:
    """Per-dimension agreement, without reading decision or answer fields."""
    return {k: ("unknown" if getattr(left, k) is None or getattr(right, k) is None
                else "agree" if getattr(left, k) == getattr(right, k) else "disagree")
            for k in DIMENSIONS}


def align(predictions: dict[str, Identity], references: dict[str, Identity]) -> dict:
    """A conservative one-to-one mapping, with explicit abstention and conflicts.

    Any duplicate complete identity on either side is ambiguous; no order,
    status, majority, desired score or reference answer can break a tie.
    This accepts *canonical descriptors already established from history*;
    it is not a natural-language entity resolver.
    """
    index_p, index_r = defaultdict(list), defaultdict(list)
    for k, v in predictions.items():
        if v.complete:
            index_p[v].append(k)
    for k, v in references.items():
        if v.complete:
            index_r[v].append(k)
    mapped, reasons = {}, {}
    for k, v in sorted(predictions.items()):
        if not v.complete:
            reasons[k] = "missing_identity_fields"
        elif len(index_p[v]) != 1 or len(index_r[v]) > 1:
            reasons[k] = "ambiguous_identity"
        elif not index_r[v]:
            reasons[k] = "no_exact_reference"
        else:
            mapped[k] = index_r[v][0]
    return {"mapping": mapped, "abstentions": reasons,
            "unmatched_references": sorted(set(references) - set(mapped.values()))}


def freeze_mapping(payload: dict) -> dict:
    """Produce one outcome-blind mapping receipt with a deterministic digest.

    One case or many cases can be supplied. Record IDs are opaque local keys;
    the complete canonical identity, not the key, establishes a match.
    """
    if set(payload) != {"references", "predictions_by_method"}:
        raise ValueError("expected references and predictions_by_method only")
    if set(payload["predictions_by_method"]) != set(METHODS):
        raise ValueError("one input map per method required (empty map allowed)")
    references = {key: Identity.parse(value) for key, value in payload["references"].items()}
    output = {
        "schema": "prospective-state-identity-v1",
        "identity_input_sha256": hashlib.sha256(json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()).hexdigest(),
        "methods": {method: align(
            {key: Identity.parse(value) for key, value in
             payload["predictions_by_method"][method].items()}, references
        ) for method in METHODS},
    }
    output["mapping_receipt_sha256"] = hashlib.sha256(json.dumps(
        output, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()).hexdigest()
    return output


def read_rows(path: Path, delimiter=",") -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter=delimiter))


def provenance_groups(rows: Iterable[dict[str, str]]) -> dict:
    """Group using only case, arm and source; positions are integrity keys."""
    groups = defaultdict(list)
    seen = set()
    for r in rows:
        if r["method"] not in METHODS:
            raise ValueError("unknown method")
        pos = int(r["position"])
        key = r["case_id"], r["method"], pos
        if key in seen or pos < 1 or not r["source"]:
            raise ValueError("missing source or duplicate prediction position")
        seen.add(key)
        groups[r["case_id"], r["method"], r["source"]].append(r)
    return groups


def audit(root: Path = ROOT) -> dict:
    prediction_path, roster_path = root / PREDICTIONS, root / ROSTER
    rows = read_rows(prediction_path, "\t")
    roster = read_rows(roster_path)
    groups = provenance_groups(rows)
    attempts = {(r["case_id"], r["method"]): r for r in roster}
    expected = {(f"SCB_{i:03d}", m) for i in range(1, 51) for m in METHODS}
    if len(roster) != len(attempts) or set(attempts) != expected:
        raise ValueError("unexpected attempt roster")
    observed = {k[:2] for k in groups}
    if observed != {k for k, r in attempts.items() if r["prediction"] == "1"}:
        raise ValueError("return coverage differs from roster")
    by_method = {}
    for m in METHODS:
        returned = [k for k in observed if k[1] == m]
        records = [r for r in roster if r["method"] == m]
        duplicate = [g for k, g in groups.items() if k[1] == m and len(g) > 1]
        duplicate_attempts = {(g[0]["case_id"], m) for g in duplicate}
        frozen_duplicate = {(r["case_id"], m) for r in records
                            if r["error"] == "duplicate_source"}
        if duplicate_attempts != frozen_duplicate:
            raise ValueError("source multiplicity differs from sealed summary")
        # Decisions are inspected only AFTER grouping; never used to align.
        decision_conflict = [g for g in duplicate
                             if len({r["invalidated"] for r in g}) > 1]
        status_conflict = [g for g in duplicate if len({r["status"] for r in g}) > 1]
        by_method[m] = {
            "attempts": len(records), "returned": len(returned),
            "execution_stops": sum(r["outcome"] == "execution" for r in records),
            "frozen_source_aligned": sum(r["outcome"] == "aligned" for r in records),
            "duplicate_source_attempts": len(duplicate_attempts),
            "other_projection_rejections": sum(r["outcome"] == "projection" and
                                                r["error"] != "duplicate_source" for r in records),
            "duplicate_source_groups": len(duplicate),
            "nodes_in_duplicate_groups": sum(map(len, duplicate)),
            "groups_with_distinct_statuses": len(status_conflict),
            "groups_with_distinct_invalidation_flags": len(decision_conflict),
            "attempts_with_distinct_invalidation_flags": len({g[0]["case_id"]
                                                               for g in decision_conflict}),
            "nodes_with_full_identity_in_public_tsv": 0,
        }
    fields = next(iter(by_method.values())).keys()
    return {
        "scope": "public archive only; no external reference, matching repair, rescoring, or model call",
        "input_sha256": {str(p): hashlib.sha256((root / p).read_bytes()).hexdigest()
                         for p in (PREDICTIONS, ROSTER)},
        "nodes": len(rows),
        "by_method": by_method,
        "total": {f: sum(v[f] for v in by_method.values()) for f in fields},
        "identity_fields_available_in_tsv": ["case", "sources (one provenance ID)"],
        "identity_fields_missing_in_tsv": list(DIMENSIONS[2:]),
        "interpretation": "A source match does not establish semantic identity; "
                          "conflicting decisions demonstrate selection sensitivity, not errors "
                          "against ground truth. Original scores remain unchanged.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--identities", type=Path,
                        help="prospective outcome-free descriptor JSON; do not pass answer data")
    args = parser.parse_args()
    def reject_duplicate_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result
    result = (freeze_mapping(json.loads(args.identities.read_text(encoding="utf-8"),
                                       object_pairs_hook=reject_duplicate_keys))
              if args.identities else audit(args.root))
    print(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True))
