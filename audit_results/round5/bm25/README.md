# BM25: sort document IDs instead of materializing score tuples

**Decision: narrow Python optimization for review.** The numerical formula, query processing, index, score accumulation, slicing, and result schema are unchanged. A profile of 40 single-term searches on 4,096 synthetic documents spent 0.051 s of 0.153 s in sorted (inclusive of the score lambda, 0.016 s; these times are not additive). The previous ranking step constructed a tuple per matching document before sorting, even when only ten results were returned. The new step sorts IDs by the same dictionary score, then looks up scores for selected results only.

**Why it preserves the ranking.** If the ordered score dictionary contains entries (d₁,s₁), …, (dₙ,sₙ), sorting items by their second component and sorting keys by dictionary lookup present the stable sort with the same key sequence s₁,…,sₙ. Thus the resulting ID permutation and sliced IDs coincide, including ties. The read-only score lookups return the very same stored floats; no floating-point operations were changed. This is a reasoning argument plus differential evidence; it is not a formal proof of Python.

## Measurements

Full public `BM25Index.search` on in-memory prebuilt indexes, including tokenization, BM25 accumulation, ordering and materialization of SearchResult objects. No ingestion, model inference, server or network time is included. Corpora contain variable frequencies and lengths; a common term in every document, 36 moderately frequent terms and one rare term every 97 documents. Synthetic seed 155, Python 3.12.16 CPU. Three warmups, **20 alternating AB/BA pairs per workload**; same existing GC behavior both arms. Primary and second run, Python hash seeds 42 and 12. IQRs, all 15 workloads per run, and raw per-pair microseconds are in [results.json](results.json) and [repeat.json](repeat.json).

| Corpus | Query / k | First run, median µs baseline → candidate | Median paired gain: first / repeat |
|---:|---|---:|---:|
| 128 | common / 10 | 53.84 → 49.23 | 7.57% / 9.56% |
| 2,048 | common / 10 | 854.68 → 753.90 | 11.96% / 8.68% |
| 8,192 | common / 10 | 4,269.72 → 3,369.74 | 19.32% / 19.10% |
| 8,192 | two moderate terms / 10 | 3,168.93 → 2,568.27 | 17.34% / 15.83% |
| 8,192 | rare / 10 | 39.48 → 35.60 | 9.84% / 7.93% |
| 8,192 | common / return all | 18,804.28 → 18,201.69 | 3.66% / 3.18% |

The largest single-term top-10 case favored the candidate in 19/20 pairs in each run. Control: no-hit queries exit *before* the changed code; on 8,192 documents they measured 1.59→1.61 µs in the initial run and 1.65→1.71 µs in the repeat. Tiny rare cases and returning all results show more noise, not a general speedup. Absolute times varied across runs and are not product latency.

## Checks and reproduction

126 baseline/candidate output comparisons (three corpus sizes × six queries × seven k values) per run; IDs, ranks, metadata, URLs, text, subscore keys and floats via `float.hex` all matched. Two new contract tests cover equal-score posting order, replacement, metadata copies and slicing. Focused offline run with existing hybrid/math regressions: 13 tests and 660 subtests passed. No live services.

With the CPU test dependencies available and the root as working directory:

```sh
PYTHONPATH=. PYTHONHASHSEED=42 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
python audit_results/round5/bm25/compare.py --base 8c1bdcb6e2b0228320566757af72f85ab6986ceb --out /tmp/bm25-pairs.json

PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 \
python audit_results/offline_pytest.py -p pytest_asyncio.plugin -p no:cacheprovider -q \
  tests/test_bm25_ranking_stability.py tests/test_m6_hybrid_retrieval.py tests/test_retrieval_math_properties.py
```

The archived measurements used the equivalent local round-3 source tree. The script checks the expected original BM25 blob ID before importing it from a local Git object. This review does not add a native dependency and makes no claim about Blood or end-to-end system speed.
