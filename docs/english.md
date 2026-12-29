# When does an old conclusion stop supporting the next action?

[中文报告](research.md) · [Archive](archive.md) · [Open issues](https://github.com/zhaoguopeng01/agent-dependency-graph/issues) · [Contributing and authorship](../CONTRIBUTING.md)

A class moves from Wednesday to Thursday. Its old room booking and reminder were genuinely recorded. Can either still be used? A new observation may invalidate a specific use while leaving the historical statement true. We study how agents identify such dependencies, preserve independent support and update downstream work.

## Verification

Research cutoff 25 December 2026. Public audit 30 December 2026. The earlier subjective odds of beating published results were withdrawn. No method has demonstrated an end-to-end advantage here. The six-stage delivery study used G5.5. The later host-r1 run reused saved responses. G6.0 studies state changes separately.

The first public snapshot collapsed distinct anonymous filenames into duplicate JSON keys in two early B-stage artifacts. The corrected files restore all four snapshot maps and both groups of six T5 measurements. The original study totals did not change. [Audit with data links](audit.md) · [Flag a discrepancy](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/new?template=correction.md).

In cases 019 and 035, four targets received forward actions and lacked reverse direct actions. Arbitration marked them unresolved before the graph-edit branch. The text of an old-evidence review cannot directly explain the skipped edits. This is a static trace, not a controlled intervention.

## Two different evaluations

**Longitudinal delivery, G5.5.** Across six dependent stages of one project with 90 source documents, both G and active retrieval delivered all six assignments. G recorded 360 declarations and 1,062 evidence spans. The visible token measure was 1,185,648 versus 261,621. A later replay on the same responses reduced reviewer input by 7.87%. Live savings and an end-to-end advantage remain unverified. In an earlier seven-project component study, scanning the same read receipts prevented the same 19 omissions as G.

**State updates, G6.0.** We tried five arms on the same 50 previously seen StateChangeBench v5 cases. The two paper baselines are local reconstructions. We retained execution stops and ambiguous projections. Each arm had the same request, token and monetary ceilings. Across 250 attempts, 162 stopped and 48 of 88 predictions failed strict alignment. There are 40 aligned outputs spanning 29 different cases and zero cases aligned in all five arms. **No full score or cross-method ranking is supported.** Separately, 29 cases have at least one gold downstream target. Only 16 cases belong to both sets of 29.

| Method | Returned | Aligned | Aligned cases shared with G |
|---|---:|---:|---:|
| G6.0 | 12 | 4 | 4 |
| CUPMem + Cascade | 12 | 8 | 0 |
| StateGraph | 3 | 3 | 2 |
| Full context | 49 | 21 | 1 |
| Edge cascade | 12 | 4 | 4 |

The 12 completed G outputs contained nine invalidations. All nine came from direct decisions. Reverse inspection added six source-pair nominations, all at depth one. None of 26 completed history graphs contained two alternative conjunctions supporting the same target. That topology is the condition under which the tested G and edge solvers can give different answers. A scripted fixture demonstrates the distinction. It says nothing about how often a model extracts this topology correctly.

[Per-case table](../logic/05_实验记录/G60-SCB-FIVE-001/逐题核对.csv) · [Machine-readable assessment](../logic/05_实验记录/G60-SCB-FIVE-001/assessment.json) · [G6.0 solver](../logic/04_方法与代码/G6.0/g60/graph.py) · [Case 019 trace](../logic/05_实验记录/G60-SCB-FIVE-001/ledgers/SCB_019-g60.jsonl) · [Case 035 trace](../logic/05_实验记录/G60-SCB-FIVE-001/ledgers/SCB_035-g60.jsonl)

## Reproduce locally

Use Python 3.12 from the repository root. These commands require only the standard library and make no model calls.

```sh
python3 -IB tools/verify.py --files
python3 -IB tools/trace.py 19
python3 -IBS examples/handoff.py
```

The [decision table](../evidence/predictions.tsv) contains 447 nodes across 88 predictions. Position means export order only. If you have the [pinned v5 data](https://github.com/tz6g22/naacl_memagent/blob/53f84ad0fac90e1c0644252dd1247d695c220a70/data/benchmarks/statechangebench_cases_001_050_v5.jsonl), run `python3 -IBS tools/verify.py --reference ../statechangebench_cases_001_050_v5.jsonl` with the correct local path. This checks the digest, 88 source matches and all 40 aligned sets of hits, false positives, misses and over-invalidations. Without that file the checks are internal to the archive. Keep the reference outside the repository.

For the G6.0 synthetic example and 31 core tests, install Pydantic in an isolated environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-core.txt
.venv/bin/python -IB examples/alternatives.py
.venv/bin/python -IB tools/test_core.py
```

The [archive manifest](../evidence/inventory.tsv) distinguishes byte-identical files, filtered copies and structural event projections. The release omits private identifiers, live credentials, machine-specific environments, unrestricted raw logs and third-party material for which redistribution was not established. Historic checksum lists describe their original snapshots. The public scripts verify exported statistics and behavior on fixtures. Full inference replay requires additional data and infrastructure.

## What would change the conclusion?

1. [Issue #1](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/1) · **Align old states without answer leakage**. Define what is being scored before choosing a matching rule. Test both ambiguous matches and plausible but wrong ones.
2. [Issue #2](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/2) · **Separate graph validation from edit permissions**. Make malformed or inapplicable edits diagnosable without granting permission to change unrelated history.
3. [Issue #3](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/3) · **Recover causal prerequisites beyond the first hop**. Distinguish evidence that an old statement was true from evidence that its original use still applies.
4. [Issue #4](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/4) · **Audit StateGraph and CUPMem + Cascade adapters**. Identify which differences come from the adapter, validation or projection. Reproduction gaps must remain explicit.
5. [Issue #5](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/5) · **Test joint support and alternative paths**. Separate a solver's behavior on a known graph from a model's ability to discover that graph in new documents.
6. [Issue #6](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/6) · **Test end-to-end value against equal-budget controls**. Find a public multi-stage project where decisions depend on older evidence. Count all work, including failures.

Please share counterexamples, independent analyses or reproducible improvements in [Issues](https://github.com/zhaoguopeng01/agent-dependency-graph/issues). Work with a substantive impact on the research and manuscript can lead to co-authorship under the [published contribution policy](../CONTRIBUTING.md).
