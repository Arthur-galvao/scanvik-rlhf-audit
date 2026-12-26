# Round 3 — measured improvements and stronger verification

The private `main` checkpoint remains unchanged. This follow-up branch adds two small algorithm optimizations, twelve additional test methods, and three formal-model scripts. All workloads are synthetic and local.

## Independent verification

The original integrated checkpoint: **296 tests passed**, 161 subtests passed, one local service probe excluded. Round 3: **308 tests passed**, 821 subtests passed, one local service probe excluded. Full run performed with the same offline Python audit guard, real PyTorch CPU dependencies and network/subprocess calls blocked. The two dependency warnings are unchanged.

### MinHash similarity scoring

- Coordinate-match count uses the equivalent built-in integer equality operation, preserving argmax, ordered tie behavior, reindexing, early exit and return value.
- Same 35 focused tests and 17 subtests passed on both branches; 3,969 finite binary signature pairs, 200 generated integer pairs, 1,200 actual LSH argmax checks; five UNSAT model checks.
- Two author benchmarks of 15 paired AB/BA samples per workload, plus independent reviewer benchmark. In dense synthetic workloads with 512 candidates the speedup was 2.21× / 2.07× in two runs; independently 2.05×. For early exact matches the effect was small or inconsistent. Sparse and low counts vary. This is microbenchmarked `is_duplicate` only, not end-to-end.
- [Benchmark script](../../audit/minhash_round3_benchmark.py), [verification model](../../audit/minhash_round3_model.py), [first raw measurements](benchmark_argmax.json), [repeat](benchmark_argmax_repeat.json).

### Hybrid convex ranking

- Allocate subscore metadata only for top-k results, preserving scores, ranks, fields and dictionary key order. 250 A/B full-result comparisons exactly identical, including bit representations; reviewer independently checked 500 generated candidate sets.
- 180 generated dense cases, 480 hybrid checks using independent float64/Fraction oracles. Six real-domain UNSAT queries; not proof for all IEEE float inputs.
- Paired median isolated fusion time reductions: 23.0% for 20 candidates/index,k=5; 23.7% at 80,k=20; 27.9% at 400,k=100. Fifteen alternating pairs per workload, raw samples retained; independent runs confirmed direction, with more variance in 80,k20. No claim of E2E retrieval improvement.
- [Technical report](../../experiments/scanvik_audit/retrieval_round3.md), [raw results](../../experiments/scanvik_audit/convex_fusion_results.jsonl), [model](../../experiments/scanvik_audit/retrieval_fusion_math_model.py).

### Lifecycle protocol

- No production changes: expanded reachable-state enumeration and correspondence tests for the already-reviewed lifecycle transitions. **1,937** states across three corrected finite protocol models without violations in those models.
- Real implementation correspondence: 15,625 generation/CAS operations across 3,125 sequences; 1,944 persistence operations across 486 traces; 30 repetitions per concurrent fixture. This does not establish fairness, arbitrary interleavings, process-level coordination or crash durability.
- [Detailed model and limits](../../experiments/scanvik_audit/LIFECYCLE_PROTOCOL_VALIDATION.md), [model checker](../../experiments/scanvik_audit/lifecycle_protocol_models.py).

## Reproducing on this private clone

From the repo root in an isolated test environment with the same CPU dependencies and no secrets:

```sh
# the previous private import commit has the identical source tree of cfa62ee
PYTHONHASHSEED=0 python audit/minhash_round3_benchmark.py minhash_reproduced.json dffd887f4e083dfb43b6769dbbb4e4c1c6f13dae
PYTHONHASHSEED=0 PYTHONPATH=. python experiments/scanvik_audit/benchmark_convex_fusion.py --base dffd887f4e083dfb43b6769dbbb4e4c1c6f13dae
python audit/minhash_round3_model.py
python experiments/scanvik_audit/retrieval_fusion_math_model.py
python experiments/scanvik_audit/lifecycle_protocol_models.py
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 python audit_results/offline_pytest.py -p pytest_asyncio.plugin -p no:cacheprovider -q -k 'not test_ollama_client_resilience'
```

The benchmark scripts read local Git objects and execute the verified baseline algorithm for comparison; they do not contact model or web services. Run them outside the subprocess-blocking test harness. The previous and new output log snapshots accompany this branch. No new bugs are claimed for this round; proofs relate to explicitly delimited abstract domains, not universal verification of Python.

## Independent blind-review decision: APPROVE

All three pinned candidates and the reproduction-only benchmark argument change were approved. The reviewer independently reproduced dense MinHash microbenchmark speedups of 2.07× (128 candidates) and 2.05× (512), 500 exact complete convex-fusion comparisons, and bounded protocol-state counts plus 15,625 real generation operations. The independent fusion timings confirmed the direction of the improvement, with a weaker/noisier middle workload. No blocking issues remained **within these validation domains**.

Reviewed source commits: `498cb91717e543c94326b2beef61e7446228421b`, `39ab05531f91a3b3d14459c688fa79f78b115e62`, `0678dc58de2753bc54a98a4c1e8e614dfa55f4a9`.
