# Scanvik RLHF — correctness audit & measured improvements

Independent technical audit of the [Scanvik/RLHF continual-learning prototype](https://github.com/scanvik/RLHF/tree/51727ca482704a05e61800c49892dbaa383f91c0), prepared by Arthur Galvão Torres Venceslau with AI-assisted implementation, testing and independent blind review. Original project attribution and history remain with Scanvik; this is not an upstream contribution or public vulnerability disclosure.

**Status:** All nine reviewed implementation rounds, including the separated dependency hardening, are integrated in this cumulative audit snapshot. Round 10 adds independently reproduced CPU-only installation and actual local training/inference evidence; runtime code and the canonical lock are unchanged. Runtime requires **Python 3.11–3.12**; [round7](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round7) preserves the older 3.10-compatible dependency option with two remaining advisory-affected packages. The prior checkpoints are preserved as [round3](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round3), [round4](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round4), [round5](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round5), [round6](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round6), [round7-py311](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round7-py311), [round8](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round8), and [round9](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/audit/round9). No live services were investigated or modified.

## TL;DR

| Metric | Original baseline | Rounds 1–2 | Round 3 | Round 4 | Round 5 | Round 6–7 | Round 8 | Round 9 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Offline tests passed | 232 | 296 | 308 | 310 | 312 | 318 | 321 | **345** |
| Generated subtests passed | — | 161 | 821 | 821 | 821 | 862 | 862 | **862** |
| Added test methods (cumulative) | — | 64 | 76 | 78 | 80 | 86 | 89 | **113** |
| Local Ollama probe excluded | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| Dependency warnings | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| Independent blind review | — | Approved with limits | Approved with limits | Approved with limits | Approved with limits | Approved with limits | Approved with limits | Approved with limits |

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

The [new mathematical contract](audit_results/round4/math/README.md) bounds normalized coordinate-match score changes by e/n after e coordinate edits to a length-n query; a fixed-reference lead greater than 2e matches preserves strict order. Four Z3 obligations passed and independent checking reproduced the results plus 9,280 additional edited-query qualifying cases. The initial Lean 4 draft was subsequently compiled and extended under Lean 4.22.0 in round 6. No runtime changes in round 4.

- [Reader journey](audit_results/usage/README.md) · [Integrated test log](audit_results/round4/integrated-suite.log)
- [Round 4 review and limits](audit_results/round4/README.md)

## Round 5 — BM25 performance and native Blood feasibility

The BM25 ranking step now sorts document IDs by existing scores instead of allocating a tuple for every match. No arithmetic or stable tie order changes. On 8,192 documents with broad top-10 queries, median paired gains were 19.3% and 19.1% in two author runs; on a separate 10,000-document workload, independent review measured 10.7% gain and ~45% lower peak traced Python allocations. Two-term queries also improved; returning all results did not have a consistent speedup. Independent differential checks matched **10,800** searches exactly.

A real compiled Blood 0.0.23 kernel (isolated experiment) was ~3.4× faster on already-packed 128-coordinate buffers, but ~2× slower after per-call Python list conversion. A fixed read-only snapshot that packs references once and each query once achieved 1.73–2.24× speedup for build + pack + 32 dense queries over 512 references in the author runs. Sparse and early-exit workloads lost; the extra snapshot used ~565 KiB at 512 references. This does not establish mutable index consistency or product-level benefits. The production scorer therefore remains Python.

[Round 5 results](audit_results/round5/README.md) · [BM25 benchmark](audit_results/round5/bm25/README.md) · [Blood direct-call pilot](experiments/blood_similarity/README.md) · [Fixed-snapshot experiment](experiments/blood_similarity/SNAPSHOT.md)

## Round 6 — kernel-checked proofs and lexical-embedding performance

**Lean 4.22.0:** both proof files were actually compiled with `--trust=0` and warnings as errors, and independently recompiled. Six declarations establish exact natural-count stability and strict-margin preservation for two fixed references sharing aligned query edits, including a checked equality-boundary tie. Three more establish exact integer bucket-accumulation identities (ordered fold equals a filtered sum; untouched coordinate invariant; equality given equal totals). No proof placeholders or custom axioms. The axiom audit records standard dependencies. These are abstract mathematical contracts, not formal proofs of Python, NumPy/PyTorch storage or all floating-point operations.

- [Lean evidence and reproduction](audit_results/round6/lean/README.md)
- [Similarity stability source](audit_results/round4/math/SimilarityStability.lean)
- [Bucket accumulation source](audit_results/round6/lean/BucketAccumulation.lean)

**Lexical CPU encoder:** the final reviewed implementation avoids per-gram scalar PyTorch indexing, using a shared NumPy float32 view only in ordinary eager CPU mode. Paired author runs gave 2.53–2.84× faster text search and 4.56–4.63× faster 32-text ingestion. The initial change passed its targeted tests and the integrated suite but failed the independent reviewer’s functionalization case; the final version conservatively falls back to the original path for functional tensors and uncertain configurations. Both functionalization modes now match baseline exactly. The reviewer reproduced 3.217× faster search and 4.180× ingestion on a different synthetic workload; precomputed vector control was near parity. Final whole suite: 318 passed, 862 subtests, one deselected. No learned model or live service speedup is claimed.

[Round 6 report](audit_results/round6/README.md) · [Embedding benchmark](audit_results/round6/text_embedding/README.md) · [Final regression log](audit_results/round6/integrated-suite.log)

## Round 7 — defensive dependency maintenance

Published advisory lookup of all 133 external package/version pairs in the exact original and compatible lock reduced flagged packages from **6 to 2** (51 to 45 advisory records; aliases may overlap). Four verified patched wheels are installed in the test overlay, with a byte-bound inventory, wheel hashes and offline smoke checks reproduced independently. The integrated round-6 runtime passed 318 tests / 862 subtests using the four patched wheels. The rest of the test environment is not a full lockfile install. That compatibility-preserving branch retains Python 3.10 support with two outstanding packages. This separate branch raises the minimum interpreter to 3.11 and resolves both remaining packages plus required dependency changes. Exact current lock query: **zero returned OSV matches for 124 external package/version combinations**. See [the stricter alternative and its validation limits](audit_results/DEPENDENCIES_PY311.md). The integrated suite with the patched wheel overlays also passed 318 tests / 862 subtests. This is not a guarantee that the software has no vulnerabilities.

[Compatibility-preserving report](audit_results/DEPENDENCIES.md) · [Strict alternative](audit_results/DEPENDENCIES_PY311.md) · [Round 7 evidence](audit_results/round7/README.md). No attack reproduction or tests on external services.

## Round 8 — faster lexical citation matching and more formal contracts

The default lexical citation check now indexes only needed prefixes and context token lengths instead of repeated existential scans, preserving the exact default token predicate, duplicate weighting and arithmetic. Author A/B on 30 stored golden answer/context pairs: **4.83–4.91×** faster lexical check, 2.23–2.32× faster full citation verification. Independent reproduction measured 4.93× and 2.22× respectively. Tiny controls were effectively flat; a synthetic homogeneous-prefix corpus was 14% slower. Independent normal-use tests matched 9,000 exact decisions/scores, 500 stateful custom matcher call traces and 100 full citation reports. No semantic or live model quality claim.

Seven further Lean 4.22.0 declarations were kernel-checked and independently reproduced, taking the cumulative total to **16**. The lexical model proves equivalence of the original existential predicate and restricted projected index for post-tokenization inputs; the stable top-k model proves exact full-sort prefix equivalence for bounded insertion, and earliest-row preservation for all equal natural-number rank keys. Two mutated proof inputs were rejected. BM25 correspondence: 4,008 real comparisons in 121 corpora. Final integrated suite atop the reviewed Python 3.11+ dependency lock: 321 passed, 862 subtests, one local service test deselected. The Lean theorems do not prove Python or float behavior, semantic entailment, or speed.

[Round 8 report](audit_results/round8/README.md) · [Timing and comparator](audit_results/round8/citations/README.md) · [Lean proof and reproduction](audit/r8/LEAN.md).

## Round 9 — practical CPU generation, scalable batch indexing and Lean

**Fixed a reproducible local generation failure:** the MiniGPT standalone generation entry point default requests 200 new tokens, but the cached decoder previously exceeded the learned position window. The corrected path keeps caching in-window and recomputes the shifted suffix when necessary. Six regressions fail on the prior copy and pass after correction. Independent CPU reviewer matched 256 cached and 256 uncached generation runs exactly to a full-forward sliding-window reference, and reproduced the default 200-character local CLI workflow with randomly initialized weights. This is not evidence of pretrained model quality or a live Ollama workflow.

**Cached-vector ingestion:** avoid repeated matrix concatenation for a guarded ordinary batch of fresh distinct IDs and float32 NumPy vectors. At 12,000×128 cached vectors, independently measured median insertion fell 1,579.99 → 267.39 ms (**5.91×**); author runs ranged 4.41–10.06×. At 4,096 rows, independent result was 2.54×. Subsequent 12 searches were 0.97 ms slower total on the biggest independent workload; no query speedup claim. Blind reviewer caught a class-level cancellation callback regression; the final guard retains both tested hook paths. 150 independent result comparisons matched exactly.

Five further Lean 4.22.0 declarations were actually compiled and independently reviewed: serial vs batch publication, first-error accepted prefix, full columns and ID/row alignment. Total across rounds 6/8/9: **21 declarations**. Reversing row order was rejected; 1,060 ordinary API scenarios matched the abstract correspondence in the original and optimized implementation. These proofs do not establish Python/NumPy float semantics, concurrent observation or behavior on memory allocation failures. Final integrated CPU suite: **345 tests passed, 862 subtests**, one service probe deselected. All 21 Lean declarations recompiled on the same cumulative candidate.

[Round 9 report](audit_results/round9/README.md) · [Standalone generation tests](audit_results/round9/reproduction/README.md) · [Batch data and benchmark](audit/r9/DENSE_BATCH.md) · [Lean proofs](audit/r9/lean/README.md).

## Round 10 — clean CPU environment and actual learned-weight usage

Two independent fresh installations of the CPU profile retained all 97 non-CUDA dependency versions from the unchanged lock, plus the project and the official SHA-256-verified PyTorch 2.14.1+cpu wheel. **99/99** expected installed versions matched; both test runs passed **345 tests and 862 subtests**, excluding one live Ollama probe. This is not an installation of the entire canonical Linux CUDA lock.

The native **805,248-parameter MiniGPT** trained for 120 steps on the already versioned TinyShakespeare data. A separate, fixed holdout of 16,384 next-character labels measured perplexity **66.02 → 14.36** and accuracy **2.62% → 27.03%**. Two runs reproduced the same weights and metrics on PyTorch 2.16.0+cpu; a third independently repeated the training in the clean 2.14.1+cpu environment (same accuracy, negligible loss difference). The standard CLI returned 200 new characters with a trained checkpoint and cache/full-forward parity held on the tested cases, including 12 independent additional checks. Long-generation timings were mixed. These measurements verify a small local training/inference workflow, not general model quality or performance with a production LLM.

[CPU validation report](audit_results/round10/README.md) · [Installation script and logs](audit_results/round10/clean_cpu/README.md) · [Training script and metrics](audit_results/round10/usage/README.md).

## Mathematical verification and empirical method

1. Pin the original repository revision and run the unchanged offline test suite.
2. Map system boundaries and prioritize correctness hypotheses.
3. Test against synthetic inputs and explicit contracts; compare baseline and candidate behavior.
4. Check model-level properties with Z3 and finite state enumeration where appropriate.
5. Review changes independently, address rejected cases and rerun regressions.
6. Measure identical workloads in paired A/B runs; retain raw data and negative results.

Six model scripts were executed during rounds 1–2 and three in round 3. Round 3 enumerates **1,937 corrected reachable states** across three finite protocol models without violations within those models. It also includes exact-output comparisons and correspondence tests against the Python implementation. All three round 3 contributions passed blind review.

Lean 4 was unavailable in the first rounds; Z3 and finite enumeration were used there. Rounds 6, 8 and 9 compile twenty-one declarations under Lean 4.22.0 with `--trust=0` and warnings as errors. These are proofs of explicitly defined abstract properties and bounded cases, **not a proof of the entire Python program**, arbitrary schedules, all floating-point inputs or production safety.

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

The audit is not exhausted. Highest-value next checks are a full clean install from the exact resolved lock on supported platforms; representative real-model/GPU workflow and quality evaluation in an authorized environment; and end-to-end latency, memory and scalability measurements against representative datasets. The audited CPU tests and advisory snapshot are not production/security certification.

- No live Ollama/Hugging Face training, real model promotion, GPU run or production infrastructure verification was performed.
- Some potential areas (including deeper HF worker/gate and orchestration investigation) were not completed. Existing passing tests do not establish complete coverage.
- The tested environment differs from the exact lockfile; concurrency, process coordination, recovery after crashes, platform portability and external-service behavior remain unproven.
- A passing suite and blind review establish evidence for the checked contracts only, not absence of all defects. No external submission has been made.

## Revision provenance

- Original public baseline: `51727ca482704a05e61800c49892dbaa383f91c0`.
- Rounds 1–2 validated source imported at [`dffd887`](https://github.com/Arthur-galvao/scanvik-rlhf-audit/commit/dffd887f4e083dfb43b6769dbbb4e4c1c6f13dae); audit-evidence checkpoint [`b4908e4`](https://github.com/Arthur-galvao/scanvik-rlhf-audit/commit/b4908e46a110f934c8fac7991f60eca67715302c).
- Round 3 validated evidence checkpoint: [`7efc185`](https://github.com/Arthur-galvao/scanvik-rlhf-audit/commit/7efc1852036df3301c265e64a944b798915ceefb).
- Documentation-only updates after those checkpoints do not change the audited runtime or merge the branches.
