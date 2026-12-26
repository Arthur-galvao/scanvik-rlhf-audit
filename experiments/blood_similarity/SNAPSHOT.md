# Fixed-index feasibility: pack once, reuse for multiple user queries

The [direct call pilot](README.md) showed that converting two Python lists for each candidate loses. In this second, **read-only synthetic experiment**, an immutable snapshot of a fully built Python index holds one extra contiguous copy of each reference. Each lookup converts its query exactly once. The same Python candidate selection, sorting, early exit and maximum-selection method runs; only scoring calls the compiled Blood kernel. Nothing was changed in the production index.

## What paid off

| Workload | Warm lookup, two seeds | Full build + pack + 1 lookup | Full build + pack + 8 lookups | Full build + pack + 32 lookups |
|---|---:|---:|---:|---:|
| 128 dense candidates | 2.29× / 2.26× | 1.01× / 0.99× | 1.29× / 1.27× | 1.74× / 1.82× |
| 512 dense candidates | 2.91× / 2.66× | 1.01× / 0.98× | 1.31× / 1.34× | 1.73× / 2.24× |
| 128 stored, sparse matches | 0.86× / 0.90× | 0.92× / 0.92× | 0.90× / 0.89× | 0.93× / 0.96× |
| 512 stored, exact first match | 0.98× / 0.98× | 0.94× / 0.90× | 0.91× / 0.89× | 0.98× / 0.96× |

Speedup = Python / frozen native snapshot; lower than 1 loses. Warm includes query conversion and real candidate discovery. Cold totals include common index construction, native snapshot setup, actual lookups, and disposal. Data generation and compiler startup are excluded. Complete one-query totals are close to parity in dense cases, so **no reliable single-query win**. The marginal estimate (median reference-packing time divided by paired warm per-query savings, rounded up) was two dense queries in both runs; this approximate crossover is not a measured guarantee at two queries. Direct cold measurements establish improvement at 8 and 32 dense queries, not at 1. No estimated crossover for sparse/exact-first in either run.

## Evidence and limits

- Two seeds (404, 607), 128 coordinates, 16 queries per warm sequence; 15 alternating pairs for warm costs, 9 for each full cold workload. In the early-exit control the same exact query is intentionally repeated.
- 400 return-value comparisons per seed across these workloads: boolean decision, score (exact float bits) and winning document ID; five thresholds per query. Repeated controls aren't distinct defects or proofs.
- One additional packed copy of the reference data costs **145,152 bytes** at 128 refs or **578,816 bytes** at 512 refs, measured incrementally with Python tracemalloc (not process RSS). This is on top of the original lists, keys, buckets and index. Query conversion allocates a temporary array. At 512 dense refs the extra packing pass took medians **1.89 / 1.08 ms** in the two runs.
- **No promotion.** This prototype assumes fixed unsigned-64 reference vectors and no mutations to membership or original public lists after construction. Maintaining consistency across edits, eviction or reindexing would be a distinct design, not validated by this experiment. Sparse lookup, an early perfect match, and one-off jobs do not benefit. Real workload mix, other CPUs and end-to-end application impact remain unmeasured.

[Script](fixed_snapshot.py) · [Raw seed 404](snapshot-404.json) · [Raw seed 607](snapshot-607.json). After building the shared library as in the [reproduction instructions](README.md), from the repository root:

```sh
PYTHONPATH=. python experiments/blood_similarity/fixed_snapshot.py /tmp/similarity.so /tmp/snapshot-404.json --seed 404
PYTHONPATH=. python experiments/blood_similarity/fixed_snapshot.py /tmp/similarity.so /tmp/snapshot-607.json --seed 607
```
