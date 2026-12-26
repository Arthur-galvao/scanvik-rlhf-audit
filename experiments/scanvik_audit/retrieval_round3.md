# Retrieval mathematical validation and convex-fusion microbenchmark

Baseline: `cfa62eeebd27be7b4f33678dca2e3bf2d1e5c36e`.
All inputs are synthetic and CPU-local. No models, ingestion, network or external
services were used. Python 3.12.16, PyTorch 2.16.0+cpu.

## Generated properties and independent oracles

`tests/test_retrieval_math_properties.py` uses seeded standard-library PRNG
generators (no new runtime/test dependency). These are generated property tests,
not exhaustive proof of all representable inputs.

* 180 dense cases, seed 51727: dimensions from {1,2,3,5,8,16,32}, 1–10
  documents, integer coordinates in [-6,6], independently chosen positive
  power-of-two scales 2^e, e in {-90,-45,0,45,90}. Includes zero vectors,
  duplicated vectors, query zeros, and k from 0 to N+3. Independent oracle
  uses unscaled integer dot-products, math.fsum and float64 square roots.
  Score absolute tolerance 3e-6; top-k omission tolerance 6e-6. Repeated retrieval
  with the same input/state and scaled/unscaled query at identical k must
  produce equal results. The declared generated domain is exactly representable
  in float32; no guarantee is made for subnormal inputs, nonfinite values,
  cross-platform/backend/device ties, or arbitrarily close scores.
* 240 hybrid candidate scenarios x 2 fusion modes = 480 checks, seed 633488428:
  1–15 synthetic documents; potentially empty candidate subsets; exact source
  scores in integer or eighth increments; weights in [0,4] in quarter
  increments, alpha in [0,1] in eighths, nonnegative explicit/default RRF k
  including 0, requested top-k including 0 and above result count.
  Ordered candidate lists are supplied via fixture indices to the real hybrid
  retrieve path; independent Fraction oracle computes scores, normalization,
  eligibility, score bounds, rank and metadata. Absolute score tolerance
  2e-12 and omission tolerance 4e-12. Numerical ties are admitted by the
  score tolerance; specific exact ties have a fixed source-order fixture.
  Pure lexical/dense blend endpoints exclude zero-weight source candidates;
  RRF retains union participation even when a weight is zero and contributes
  zero score for that source.
* Exact ties verified in four independent processes with PYTHONHASHSEED
  1, 23, 42, and 999. This is a local CPU determinism check, not a cross-device
  ordering promise.
* On the checkpoint before the optimization, 3 methods / 660 generated
  subtests passed. On the candidate, relevant suite (new property tests,
  dense audit, hybrid retrieval, orchestrator) had 30 methods / 666 subtests
  pass. No new bug claim from these properties.

`retrieval_fusion_math_model.py` uses Z3 to refute counterexamples in an
abstract real-number domain: convex-score bounds, alpha=0/1 endpoints,
nonconstant min-max bounds, nonnegative RRF denominators and contribution
upper bound. All six queries UNSAT. These are mathematical contract checks,
**not** formal proofs of Python implementation, float32 precision, or total
ranking correctness. Concrete generated tests provide separate evidence.

## Minimal production optimization

Only convex fusion's sub-score dictionary construction is moved after ranking
and top-k slicing. Candidate eligibility, input normalization, floating-point
arithmetic order, stable sort, score values and all four sub-score keys remain
unchanged. The map of candidate scores is still computed exactly as before,
but only selected documents receive public sub-score dictionaries. No global
retrieval, network or end-to-end performance claim.

`benchmark_convex_fusion.py` loads the actual baseline file at the pinned Git
commit and compares complete returned SearchResult objects. A/B parity checks
250 fixtures (240 seeded generated and ten explicit boundaries) including
empty pools, zero and beyond-pool top-k, endpoint and near-endpoint alpha, equal
and near-constant source scores, overlap and ties. All returned public fields,
ordering, sub-score key ordering and float.hex() representations of scores and
sub-scores agree. Full fixture parameters are preserved in
`convex_fusion_results.jsonl` (seeded generator reconstructs the score lists).

A/B timings use the same ranked source candidates and same fixture, 100
warm-up calls each, 15 alternating-order paired samples, no setup/embedding
inside timing. Pool sizes are per source, 50% overlap, alpha=0.5. Each time
sample is averaged over 1000/500/100 calls depending on workload. Units:
**microseconds per call, convex fusion only**. Q1–Q3 inclusive sample quartiles
and paired candidate/baseline ratios are below; raw samples are in JSONL.

| Pool/source, k | Baseline median (Q1–Q3) | Candidate median (Q1–Q3) | Median paired B/A (Q1–Q3) | Median paired reduction |
|---|---:|---:|---:|---:|
| 20, 5 | 19.855 (19.373–20.281) | 15.282 (15.097–15.500) | 0.770 (0.758–0.780) | 23.0% |
| 80, 20 | 77.091 (76.759–78.775) | 59.423 (58.137–61.118) | 0.763 (0.743–0.792) | 23.7% |
| 400, 100 | 419.331 (417.430–426.774) | 302.795 (297.465–367.538) | 0.721 (0.704–0.731) | 27.9% |

An earlier independent local run (240 parity fixtures, before extra boundary
fixtures) was consistent: paired reductions 23.8%, 24.2%, 29.9%.
Timings are local measurements, not guaranteed savings in production.

## Reproduce

With normal project dependencies and optional pytest/Z3 installed, from the repo root:

```bash
python -m pytest -q tests/test_retrieval_math_properties.py tests/test_dense_retrieval_audit.py tests/test_m6_hybrid_retrieval.py tests/test_m6_orchestrator.py
python experiments/scanvik_audit/retrieval_fusion_math_model.py
PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}" python experiments/scanvik_audit/benchmark_convex_fusion.py --base cfa62eeebd27be7b4f33678dca2e3bf2d1e5c36e
```

The baseline commit must exist in the local history for the benchmark. Install
z3-solver separately only when running the optional mathematical model; ordinary
tests use the repository's existing dependency set.
