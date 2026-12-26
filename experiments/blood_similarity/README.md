# Blood pilot: coordinate-match count through a real Python/native boundary

**Decision: retain the current Python scorer.** The native Blood implementation is faster for already-contiguous signatures, but the actual index stores Python lists. A drop-in that converts them each time makes the real lookup slower, not faster. This is an isolated pilot; it adds no runtime dependency and changes no production module.

## Scope and correctness

The [kernel](kernel.blood) counts exactly equal coordinates for two read-only unsigned 64-bit slices; it returns zero for unequal lengths. The [experimental adapter and benchmark](compare.py) call the native shared library in-process, retaining the Python GIL, checking the native trap indicator on every nonempty equal-length call, and dividing the count in Python. Conversion failures (e.g. negative or larger-than-u64 integer) fall back to the original scorer. The contract tested is ordinary integer signatures, not arbitrary Python objects or callbacks. There is no change to candidate selection or tie ordering.

Both runs checked **1,671 input pairs** each against the actual Python scorer using exact float hexadecimal equality, plus two direct native guards for empty and unequal lengths. The exhaustive binary lengths 1–5 repeat across seeds; these are not 3,342 distinct cases. Native and VM Blood tests both passed, as did type/ownership checking. These tests are **not** a generic proof about arbitrary foreign callers or all Python inputs.

## Timings on this machine

15 alternating A/B pairs per workload after warm-up, measured twice with separate deterministic data seeds. Speedup is the median paired ratio (Python time / pilot time); numbers below 1 are slower.

| Operation | Seed 321 | Seed 587 |
|---|---:|---:|
| Score 128 coordinates, native buffers prepared outside timing | 3.42× | 3.34× |
| Score 128 coordinates, **including conversion** of actual Python lists | **0.51×** | **0.50×** |
| Real index method, 128 dense candidates, **including conversion** | 0.59× | 0.57× |
| Real index method, 512 dense candidates, **including conversion** | 0.57× | 0.59× |
| Real index method, 512 candidates and exact first match | 0.99× | 1.00× |

At 128 coordinates in the first run, median times were 2.45 μs (Python) vs 4.76 μs (Blood plus list conversion), or 0.72 μs when buffers were already ready. With 512 dense candidates: 1.63 ms vs 2.93 ms. Complete lookup measurements use the real candidate collection, ranking and early-exit method called with the same synthetic corpus, substituting only the scoring callback. They are not whole-service timings. Packed results use immutable-by-convention arrays created once; they exclude creating and maintaining that representation. They do not justify changing production storage.

[Raw timings and results, seed 321](results-321.json) · [seed 587](results-587.json). CPU/OS: x86-64 Linux, Python 3.12. No throughput, GPU or other-platform claims.

## Reproduction

- [Anomaly Blood v0.0.23 release](https://github.com/anomalyco/blood/releases/tag/v0.0.23), compiler reports `blood 0.0.23 (#304e45c1, store vintage #ce5d0f30)`.
- Linux x86-64 archive: `blood-0.0.23-linux-x86_64.tar.gz`, 134,322,005 bytes, downloaded from the official tagged release; matched GitHub's release asset SHA-256 `22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a`. Requires x86-64-v3. Clang 19.1.7; no remote installer script or global install.
- Tested against the implementation in the [round 3 evidence snapshot](https://github.com/Arthur-galvao/scanvik-rlhf-audit/tree/7efc1852036df3301c265e64a944b798915ceefb); Python project dependencies as in that snapshot.
- In an isolated environment, start in this directory with the official Blood toolchain and Clang on PATH:

```sh
blood check
blood test --engine vm
blood test
blood build similarity --emit cdylib --emit-header /tmp/similarity.h -o /tmp/similarity.so
cd ../..
PYTHONPATH=. python experiments/blood_similarity/compare.py /tmp/similarity.so /tmp/measure-321.json --seed 321
PYTHONPATH=. python experiments/blood_similarity/compare.py /tmp/similarity.so /tmp/measure-587.json --seed 587
```

No prebuilt compiler, library, native object or cache is bundled. The Blood release is pre-alpha. A future experiment could store fixed-width signatures once under a clear mutation/invalidation contract and benchmark indexing, memory, calls and multi-query reuse together. This experiment did **not** implement or validate such a change.
