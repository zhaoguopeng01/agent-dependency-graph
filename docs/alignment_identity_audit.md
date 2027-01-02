# Issue #1: provenance is not historical-state identity

**Proposed prospective protocol and independent public-archive diagnostic.**
Base: `85aaad4a06e19d4fc878f68dc7d309a3dc4b40ea`. No original scores,
predictions, or sealed records are altered. The public archive is a record of
already-seen cases, not a fresh held-out evaluation.

## Research question

Can a one-to-one state alignment distinguish objects that share provenance
without letting target labels or later outcomes decide the match? The
existing source-only alignment intentionally rejects repeated sources and
source-set mismatches. That is defensible as a fail-closed policy; this
analysis asks what information would be required to improve coverage without
turning uncertainty into spurious correctness.

## Public evidence

Independently regrouping the 447 public node rows by (case, method, source)
and reconciling the complete 250-attempt roster reproduces the frozen
40 source-aligned results, 43 duplicate-source rejections, five other
projection rejections and 162 execution stops. The latter are not predictions.
After freezing the provenance grouping, we inspect decision fields; they
are **not** used to establish any alignment.

| Method | Returned | Source-aligned | Duplicate-source attempts | Duplicate source groups | Nodes in duplicate groups | Groups with differing status | Groups with differing invalidation flag |
|---|---:|---:|---:|---:|---:|---:|---:|
| CUPMem + Cascade | 12 | 8 | 0 | 0 | 0 | 0 | 0 |
| Edge cascade | 12 | 4 | 8 | 11 | 27 | 3 | 1 |
| Full context | 49 | 21 | 27 | 42 | 104 | 19 | 13 |
| G6.0 | 12 | 4 | 8 | 11 | 27 | 3 | 1 |
| StateGraph | 3 | 3 | 0 | 0 | 0 | 0 | 0 |
| Total | 88 | 40 | 43 | 64 | 158 | 25 | 15 |

Key new diagnostic: **15 of 64 duplicate-source groups** (23.44%) have both
invalidation flags, occurring in 13 method-case attempts. Those groups are
not merely redundant records: picking an arbitrary representative could
change a downstream invalidation decision. Twenty-five groups have differing
statuses. We cannot identify which candidate (if any) is the reference state.
The 158 nodes are 35.35% of all returned node rows; they are not independent
trials. In particular the paired G6.0 and edge-cascade traces must not be
treated as independent evidence. These descriptive counts are neither
accuracy nor proof that all duplicated nodes are errors.

The public prediction TSV carries the primary source identifier, position,
status and invalidation flag. It does not carry independently canonicalized
object, attribute, temporal scope, or purpose identifiers. Thus **none of
the 447 rows in that TSV can be certified as a full identity match from
that table alone**, even if its source is unique. This does NOT imply that
all source-aligned records are wrong, or that additional authorized historical
evidence could not resolve them. It does not justify retroactively repairing
the rejected predictions. In particular, the post-run field-analysis tables
are not a source of pre-answer mapping keys.

## Proposed prospective identity protocol

1. Define the schema and canonical vocabulary from the **historical material
   alone**, before reading update instructions, reference invalidation
   sets, or model decisions. Record the version and hash of the rules and
   frozen reference descriptors. Separate the reference descriptor file from
   the outcome file. A second annotator should check difficult identities,
   including synonyms, merges and ambiguous temporal scopes. Preserve genuine
   disagreement as unknown rather than resolving using later decisions.
2. The record contains case ID, an exact set of historical source IDs,
   object ID, attribute ID, historical period/revision ID, and purpose ID.
   These are canonical identifiers, not raw strings guessed by the matcher.
   Use an explicit canonical identifier for a truly timeless state; use
   null when it is unknown. Every dimension is reported separately as
   agree, disagree, or unknown. No use of current status, new values,
   invalidation flags, targets, answer IDs, or reference outcomes in matching.
3. Construct prediction descriptors from the same history and the same
   vocabulary, with the same rule for each of the five arms; do not infer
   them from the arm's final decisions. A complete canonical tuple is
   considered matchable if it is unique on both sides. Hash the normalized
   tuple for a stable opaque identity ID. Order of sources and nodes must
   not matter. Distinguish a legitimate multi-source state (explicit
   provenance set) from an unspecified or ambiguous merge.
4. If any required dimension is missing, if the tuple differs, or if
   multiple candidates share a tuple, abstain. Preserve unmatched reference
   states and report mapping coverage, collisions, incomplete descriptors,
   and mismatched dimensions separately. The matcher intentionally does not
   use fuzzy similarity, node order, majority decisions or score-maximizing
   assignment. Freeze the mapping and its digest before opening outcome labels.
5. In a *new* source-disjoint evaluation, report execution coverage and
   mapping coverage for all attempts, a separately annotated false-match
   rate on a blind identity sample, and decision metrics only on predefined
   eligible mappings. Report failed attempts and refusals, and matched
   cross-arm intersections. The published frozen run remains unchanged.

The executable reference matcher implements steps 2–4 for already
canonicalized input. It does not implement natural-language entity
resolution, vocabulary construction, human adjudication, or full experiment
execution. Exact comparison is intentionally conservative; a future
evaluation should test how much useful coverage is lost to canonicalization
errors. If an independent blinded annotation study shows the proposed
contract increases incorrect identity matches or fails to add reliable
coverage at an acceptable cost, retain the current fail-closed approach.

## Constructive controls

All of these mechanisms are original illustrative controls, not additional
benchmark samples. The tests include two distinct states supported by the
same source; an apparent unique-source match between a reminder rule and
an actual booked reminder; same object/attribute with corrected historical
revision; same attribute with a different purpose; full versus partial
multi-source provenance; unresolved and duplicate identities; and
cross-case matches. For every one of 64 independently varied complete
descriptors, an exhaustive 4,096 pair test verifies that only identical
full tuples match. Thirty randomized reorderings verify invariance to
input ordering, while malformed or outcome-bearing descriptor records
are rejected. This establishes reference-contract behavior, not model
ability to construct descriptors from natural language.

## Reproduction

From repository root with Python 3.12 (standard library only):

```sh
python3 -IB tools/alignment_identity_audit.py > /tmp/alignment_audit.json
cmp /tmp/alignment_audit.json docs/alignment_identity_audit.json
python3 -IB -m unittest discover -s tools -p test_alignment_identity_audit.py -v
python3 -IB tools/verify.py --files
```

The [machine-readable audit](alignment_identity_audit.json) pins the
SHA-256 hashes of the archive inputs and the per-arm counts. No external
reference file is required or distributed. No model/API calls were run;
the external v5 reference check was not performed. This is an independent
methodology contribution for discussion, not a replacement evaluator,
a claim of a new leaderboard, or a claim of authorship from a merge.
The implementation, tests and English report were prepared with OpenAI
Codex assistance; independent human scientific review of this proposed
protocol remains necessary before it is used as a publication result.

For a future *prospective* dataset, the same tool also accepts a descriptor-only
JSON document with a `references` map and `predictions_by_method` map keyed by
`cup_cascade`, `edge_cascade`, `full_context`, `g60`, and `stategraph`.
Each record is an opaque local key mapped to the six identity fields above
(`case`, `sources`, `object_id`, `attribute_id`, `period_id`, `purpose_id`).
Use an empty map for an arm with no returned descriptors. Run
`python3 -IB tools/alignment_identity_audit.py --identities descriptors.json`
and save the receipt before reading the outcome file. The receipt includes
a canonical input digest, per-method mappings/abstentions/unmatched references,
and a digest of the receipt content excluding the digest field itself.
Its tests cover missing output and forbidden outcome-bearing input for one
arm. A digest demonstrates reproducible commitment, not proof that the
descriptor producer was blind: the latter requires independent study procedures.
