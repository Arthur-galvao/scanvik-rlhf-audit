# Scanvik RLHF — correctness audit & measured improvements

Independent technical audit of the [Scanvik/RLHF continual-learning prototype](https://github.com/scanvik/RLHF/tree/51727ca482704a05e61800c49892dbaa383f91c0), prepared by Arthur Galvão Torres Venceslau with AI-assisted implementation, testing and independent blind review. Original project attribution and history remain with Scanvik; this is not an upstream contribution or public vulnerability disclosure.

**Status:** rounds 1–2 are validated in `main`; round 3 is validated separately in [`audit/round3`](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round3). [Round 4](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round4) adds two ordinary ASGI user-journey tests and a mathematically checked score-stability contract. [Round 5](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round5) adds the independently reviewed BM25 improvement and compiled Blood experiments. [Round 6](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round6) contains actual Lean 4 kernel-checked contracts and a guarded lexical-encoder optimization. [Round 7](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round7) preserves Python 3.10 compatibility while updating four advisory-affected packages; [round7-py311](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round7-py311) is a separate stricter dependency alternative. [Round 8](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round8) adds reviewed lexical scoring acceleration and seven more Lean declarations on the strict Python 3.11+ variant. This branch contains the first integrated checkpoint, not subsequent runtime changes. No live services were investigated or modified.

## TL;DR

| Metric | Original baseline | Rounds 1–2 | Round 3 |
|---|---:|---:|---:|
| Offline tests passed | 232 | 296 | **308** |
| Generated subtests passed | — | 161 | **821** |
| Added test methods (cumulative) | — | 64 | **76** |
| Local Ollama probe excluded | 1 | 1 | 1 |
| Dependency warnings | 2 | 2 | 2 |
| Independent blind review | — | Approved with limits | Approved with limits |

The round 3 suite passed four times in the same CPU environment, including three runs with different Python hash seeds. These are test counts, **not counts of distinct bugs or vulnerabilities**.

## What was found and corrected

The audit concentrated on four correctness families. Findings were verified against the pinned source using synthetic cases, regression tests and explicitly bounded mathematical models, rather than treating plausible failure hypotheses as confirmed defects.

| Area | Observed correctness issue / contract | Change |
|---|---|---|
| Curation & replay | Replay partition consistency, similarity scoring, vocabulary handling and provenance | Corrected sample partitioning, maximum similarity selection, data-state handling and vocabulary accumulation. |
| Retrieval & citations | Numerical edge cases, ranking and citation attribution compatibility | Stabilized normalization and ranking, preserved document identity and citation attribution, restored compatibility with legacy HTML and standalone citations. |
| Serving lifecycle | Consistency of model-state transitions, persistence and job outcomes | Corrected transition coordination, state publication and approval consistency; added regression coverage. |
| Orchestration | Cache consistency, injected dependencies and native learning lifecycle | Corrected scoped cache behavior, metadata handling, capacity and lifecycle invariants in the tested paths. |

The first integrated candidate had a regression in an existing test, and blind review identified additional compatibility and modeling issues. These were corrected before the final integrated run. Eight pinned source batches received independent review; the final verdict was **APPROVE within the tested domains**, not a security certification.

For evidence, precise boundaries and the change history, see the [full validated report (PT-BR)](audit_results/Relatorio_Scanvik_RLHF.md).

## Quantified results

| Measurement | Result | Scope |
|---|---|---|
| MinHash maximum agreement | 28/50 → **50/50** synthetic sets | Independent round 1–2 correctness comparison |
| Replay partition agreement | 3/6 → **6/6** cases | Independent sample-index checks |
| Temporary vocabulary allocation | 8,197,600 → **11,184 bytes** (−99.86%) | Largest synthetic comparison against equivalent complete concatenation; no CPU gain established |
| Round 3 MinHash scoring | **2.05×** independent speedup | Dense synthetic 512-candidate microbenchmark; smaller/sparse workloads vary |
| Round 3 hybrid ranking | **23.0–27.9%** lower median fusion time in author runs | Three synthetic candidate workloads; independent review confirmed direction with variation |

Round 3 improves two isolated operations while preserving tested outputs: similarity-score calculation and hybrid ranking metadata allocation. A third round 3 contribution extends protocol verification without changing production code. These are targeted microbenchmarks, not measured end-to-end inference or training speedups.

## Round 4 — usage and mathematical evidence

The latest separate branch passed **310 tests and 821 subtests**, with one local service probe excluded. Two ordinary in-process ASGI usage tests passed on original and candidate, including corpus reload and empty-corpus abstention. Web/model transport was simulated. A new similarity stability contract was verified with four Z3 obligations and finite real-score comparisons; the initial Lean 4 draft was subsequently compiled in round 6. Both contributions passed independent review; no production edits or newly confirmed defects in round 4.

[Round 4 report and evidence](https://github.com/Arthur-galvao/scanvik-rlhf-audit/blob/audit/round4/audit_results/round4/README.md).

## Round 5 — performance and Blood feasibility

The latest separate branch passed **312 tests and 821 subtests**. BM25 top-10 queries on the 8,192-document synthetic workload improved ~19% in paired runs; an independent 10,000-document run improved 10.7% and reduced traced Python peak allocation ~45%. Full result sets were not consistently faster. 10,800 independent exact differential searches matched.

The compiled Blood native scorer is ~3.4× faster for prepacked buffers but ~2× slower including per-call list conversion. A separate fixed read-only snapshot achieved 1.73–2.24× speedup for index construction + packing + 32 dense queries with 512 references; independent review confirmed 1.842×. Sparse and early-exit workloads lost, memory increased, and mutable snapshot consistency is unverified. Production retains the Python scorer.

[Round 5 report and evidence](https://github.com/Arthur-galvao/scanvik-rlhf-audit/blob/audit/round5/audit_results/round5/README.md).

## Round 6 — actual Lean kernel checks and faster lexical embedding

**Nine declarations** accepted by Lean 4.22.0 with `--trust=0`, warnings as errors, no `sorry` or custom axioms; independently recompiled. These cover exact score stability and ranking under shared coordinate edits plus exact integer bucket accumulation. See the [Lean source, compiler outputs, and reproduction instructions](https://github.com/Arthur-galvao/scanvik-rlhf-audit/blob/audit/round6/audit_results/round6/lean/README.md). They do not prove Python or floating-point runtime behavior.

Guarded CPU lexical encoding improved text search 2.53–2.84× and text ingestion 4.56–4.63× in author measurements; independent review replicated 3.217× and 4.180× on a different synthetic workload. Review identified and corrected a functionalization regression in the initial optimization. Final integrated suite: **318 passed, 862 subtests**, one deselected. [Round 6 full report](https://github.com/Arthur-galvao/scanvik-rlhf-audit/blob/audit/round6/audit_results/round6/README.md).

## Round 7 — dependency maintenance and repository protections

The compatibility-preserving branch updates four locked package versions, reducing the OSV-flagged package count from six to two. The separate Python 3.11–3.12 alternative resolves the remaining package versions and **returned zero OSV matches for all 124 external package/version pairs** on the date of the query. Both passed the integrated 318-test, 862-subtest CPU suite with the respective patched wheel overlays; this is not a full lock install or a guarantee of absence of defects. The stricter branch explicitly drops Python 3.10. [Compatible report](https://github.com/Arthur-galvao/scanvik-rlhf-audit/blob/audit/round7/audit_results/round7/README.md) · [Strict alternative](https://github.com/Arthur-galvao/scanvik-rlhf-audit/blob/audit/round7-py311/audit_results/DEPENDENCIES_PY311.md).

Repository dependency, malware and secret alerts plus push protection are active. No exploits were attempted or live endpoints tested.

## Round 8 — independently reproduced 4.93× lexical acceleration

The optimized lexical comparison in citation verification was 4.83–4.91× faster on the 30 stored golden cases, and the independent reviewer measured 4.93×. Full citation verification was 2.22× faster independently; a synthetic all-same-prefix workload was 14% slower. Decisions and scores matched exactly in 9,000 independent comparisons. Seven further Lean 4.22.0 declarations were compiled and reviewed, for **16 compiled declarations** across rounds 6 and 8. They prove abstract literal-token membership equivalence and stable top-k properties, not complete Python correctness or semantic entailment. The integrated strict-dependency branch passed **321 tests and 862 subtests**. [Round 8 report](https://github.com/Arthur-galvao/scanvik-rlhf-audit/blob/audit/round8/audit_results/round8/README.md).

## Mathematical verification and empirical method

1. Pin the original repository revision and run the unchanged offline test suite.
2. Map system boundaries and prioritize correctness hypotheses.
3. Test against synthetic inputs and explicit contracts; compare baseline and candidate behavior.
4. Check model-level properties with Z3 and finite state enumeration where appropriate.
5. Review changes independently, address rejected cases and rerun regressions.
6. Measure identical workloads in paired A/B runs; retain raw data and negative results.

Six model scripts were executed during rounds 1–2 and three in round 3. Round 3 enumerates **1,937 corrected reachable states** across three finite protocol models without violations within those models. It also includes exact-output comparisons and correspondence tests against the Python implementation. All three round 3 contributions passed blind review.

Lean 4 was unavailable in the early rounds; Z3 and finite enumeration were used there. Round 6 independently compiled nine declarations with Lean 4.22.0 and audited their axioms. These are proofs of explicitly defined abstract properties and bounded cases, **not a proof of the entire Python program**, arbitrary schedules, all floating-point inputs or production safety.

## Evidence and reproduction

- [Audit index](audit_results/README.md)
- [Structural risk map](audit_results/Scanvik_RLHF_Mapa_de_Risco.md)
- [Detailed report: findings, changes, review decisions and limits](audit_results/Relatorio_Scanvik_RLHF.md)
- [Reproduction instructions](audit_results/REPRODUCAO.md)
- [Consolidated correction patch](audit_results/corrections.patch)
- [Original and integrated test/model logs](audit_results/evidence/)
- [Round 1–2 measured performance](audit_results/benchmark_data.json)
- [Round 3 detailed report and benchmarks](https://github.com/Arthur-galvao/scanvik-rlhf-audit/blob/audit/round3/audit_results/round3/README.md)
- [Round 3 repeated full-suite results](https://github.com/Arthur-galvao/scanvik-rlhf-audit/blob/audit/round3/audit_results/round3/stability/README.md)

Run the offline suite in an isolated environment with no secrets, using Python 3.12, CPU PyTorch, pytest and pytest-asyncio installed (see reproduction notes for tested versions):

```sh
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 \
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 \
python audit_results/offline_pytest.py -p pytest_asyncio.plugin \
  -p no:cacheprovider -q -k 'not test_ollama_client_resilience'
```

The Python test guard blocks connection, DNS and subprocess calls; it is not a substitute for OS isolation. GitHub Actions were disabled in this audit copy to avoid unrequested execution. The original implementation overview, prerequisites, quickstart and API reference are preserved in the [original README snapshot](https://github.com/Arthur-galvao/scanvik-rlhf-audit/blob/dffd887f4e083dfb43b6769dbbb4e4c1c6f13dae/README.md).

## Limitations & remaining validation

- No live Ollama/Hugging Face training, real model promotion, GPU run or production infrastructure verification was performed.
- Some potential areas (including deeper HF worker/gate and orchestration investigation) were not completed. Existing passing tests do not establish complete coverage.
- The tested environment differs from the exact lockfile; concurrency, process coordination, recovery after crashes, platform portability and external-service behavior remain unproven.
- A passing suite and blind review establish evidence for the checked contracts only, not absence of all defects. No external submission has been made.

## Revision provenance

- Original public baseline: `51727ca482704a05e61800c49892dbaa383f91c0`.
- Rounds 1–2 validated source imported at [`dffd887`](https://github.com/Arthur-galvao/scanvik-rlhf-audit/commit/dffd887f4e083dfb43b6769dbbb4e4c1c6f13dae); audit-evidence checkpoint [`b4908e4`](https://github.com/Arthur-galvao/scanvik-rlhf-audit/commit/b4908e46a110f934c8fac7991f60eca67715302c).
- Round 3 validated evidence checkpoint: [`7efc185`](https://github.com/Arthur-galvao/scanvik-rlhf-audit/commit/7efc1852036df3301c265e64a944b798915ceefb).
- Documentation-only updates after those checkpoints do not change the audited runtime or merge the branches.
