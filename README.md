# Scanvik RLHF — correctness audit & measured improvements

Private technical audit of the [Scanvik/RLHF continual-learning prototype](https://github.com/scanvik/RLHF/tree/51727ca482704a05e61800c49892dbaa383f91c0), prepared by Arthur Galvão Torres Venceslau with AI-assisted implementation, testing and independent blind review. Original project attribution and history remain with Scanvik; this is not an upstream contribution or public vulnerability disclosure.

**Status:** rounds 1–2 are validated in `main`; round 3 is validated separately in [`audit/round3`](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round3); round 4 adds usage and mathematical verification in [`audit/round4`](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round4). [Round 5](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round5) adds the verified BM25 optimization and an isolated Blood pilot. This branch contains all five rounds. No live services were investigated or modified.

## TL;DR

| Metric | Original baseline | Rounds 1–2 | Round 3 | Round 4 | Round 5 |
|---|---:|---:|---:|---:|---:|
| Offline tests passed | 232 | 296 | 308 | 310 | **312** |
| Generated subtests passed | — | 161 | 821 | 821 | **821** |
| Added test methods (cumulative) | — | 64 | 76 | 78 | **80** |
| Local Ollama probe excluded | 1 | 1 | 1 | 1 | 1 |
| Dependency warnings | 2 | 2 | 2 | 2 | 2 |
| Independent blind review | — | Approved with limits | Approved with limits | Approved with limits | Approved with limits |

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

## Round 4 — ordinary application usage and mathematical contracts

The end-to-end **local ASGI reader journey** passed on the original and candidate: correct source-grounded response, repeated query reuse, persisted corpus reload into a fresh app instance and abstention on an empty corpus. Web fetch and model response are deterministic stubs; application routing, search, citation plumbing, cache and JSONL are real. This is compatibility coverage, not a live LLM test or a new defect. Both test methods were independently reproduced. Full offline suite: 310 passed, 821 subtests, one deselected.

The [new mathematical contract](audit_results/round4/math/README.md) bounds normalized coordinate-match score changes by e/n after e coordinate edits to a length-n query; a fixed-reference lead greater than 2e matches preserves strict order. Four Z3 obligations passed and independent checking reproduced the results plus 9,280 additional edited-query qualifying cases. The Lean 4 source is a draft, not kernel-checked. No runtime changes in round 4.

- [Reader journey](audit_results/usage/README.md) · [Integrated test log](audit_results/round4/integrated-suite.log)
- [Round 4 review and limits](audit_results/round4/README.md)

## Round 5 — BM25 performance and native Blood feasibility

The BM25 ranking step now sorts document IDs by existing scores instead of allocating a tuple for every match. No arithmetic or stable tie order changes. On 8,192 documents with broad top-10 queries, median paired gains were 19.3% and 19.1% in two author runs; on a separate 10,000-document workload, independent review measured 10.7% gain and ~45% lower peak traced Python allocations. Two-term queries also improved; returning all results did not have a consistent speedup. Independent differential checks matched **10,800** searches exactly.

A real compiled Blood 0.0.23 kernel (isolated experiment) was ~3.4× faster on already-packed 128-coordinate buffers, but ~2× slower after per-call Python list conversion. A fixed read-only snapshot that packs references once and each query once achieved 1.73–2.24× speedup for build + pack + 32 dense queries over 512 references in the author runs. Sparse and early-exit workloads lost; the extra snapshot used ~565 KiB at 512 references. This does not establish mutable index consistency or product-level benefits. The production scorer therefore remains Python.

[Round 5 results](audit_results/round5/README.md) · [BM25 benchmark](audit_results/round5/bm25/README.md) · [Blood direct-call pilot](experiments/blood_similarity/README.md) · [Fixed-snapshot experiment](experiments/blood_similarity/SNAPSHOT.md)

## Mathematical verification and empirical method

1. Pin the original repository revision and run the unchanged offline test suite.
2. Map system boundaries and prioritize correctness hypotheses.
3. Test against synthetic inputs and explicit contracts; compare baseline and candidate behavior.
4. Check model-level properties with Z3 and finite state enumeration where appropriate.
5. Review changes independently, address rejected cases and rerun regressions.
6. Measure identical workloads in paired A/B runs; retain raw data and negative results.

Six model scripts were executed during rounds 1–2 and three in round 3. Round 3 enumerates **1,937 corrected reachable states** across three finite protocol models without violations within those models. It also includes exact-output comparisons and correspondence tests against the Python implementation. All three round 3 contributions passed blind review.

Lean 4 was unavailable; Z3 and finite enumeration were used instead. These are proofs of explicitly defined abstract properties and bounded cases, **not a proof of the entire Python program**, arbitrary schedules, all floating-point inputs or production safety.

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

The Python test guard blocks connection, DNS and subprocess calls; it is not a substitute for OS isolation. GitHub Actions are disabled in this private copy. The original implementation overview, prerequisites, quickstart and API reference are preserved in the [original README snapshot](https://github.com/Arthur-galvao/scanvik-rlhf-audit/blob/dffd887f4e083dfb43b6769dbbb4e4c1c6f13dae/README.md).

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
