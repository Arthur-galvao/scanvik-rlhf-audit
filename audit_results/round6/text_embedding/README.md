# Default lexical text embedding: a shared CPU float32 bucket array

**Candidate:** keep the same integer bucket selection, sign, character preprocessing, n-gram enumeration, float32 increments in their original order and final PyTorch norm. On an eager CPU tensor, update through a NumPy view of the original zero-filled tensor instead of doing get/add/set through scalar PyTorch indexing for each n-gram. The view is restricted to ordinary eager CPU tensors; functionalization wrappers, compiler/tracing flags, subclasses, unavailable wrapper checks and failed view creation use the original tensor update path. No new dependency, persistent cache, foreign binary or device conversion. This is about the deterministic lexical baseline, not a pretrained model.

**Why this stage:** cProfile on the pre-change `SimpleHashEmbedder.encode`, 15 fixed paragraphs generating 18,450 increments: 0.111 s total, 0.093 s attributed to encode itself. Hash and UTF-8 calls were individually smaller. Profiling motivated testing scalar dispatch overhead; the self-time is *not* a direct isolated measurement of indexing. A preliminary BM25 tokenizer simplification did not show adequate benefit and was not adopted.

## Equivalence contract

Let `(b_i, s_i)` be the ordered fixed bucket/sign stream. For a position `j`, its value after the first `i` updates is the left fold of float32 addition on only the signs whose bucket equals `j`, from zero. This invariant follows by induction: updating another bucket leaves `j` unchanged; updating `j` appends precisely that sign to its filtered sequence. This change does **not** sort, sum in batches, widen the final accumulator or change the order. A NumPy view writes directly into the original float32 tensor. PyTorch receives that tensor for the same normalization. The argument concerns the specified accumulator; it is not a proof of the implementations of PyTorch/NumPy or the hash primitive.

## Measurements: time for public entry points

Python 3.12, PyTorch CPU, one BLAS/OMP thread. Two separately seeded synthetic runs; 15 alternating A/B pairs per workload following warmup, medians. Ratio = median paired baseline time / candidate time. Results and all paired microsecond samples: [run 871](seed871.json), [run 62](seed62.json).

| Entry point / workload | First arm medians, before → after | Paired ratio, first / repeat |
|---|---:|---:|
| encode, 23-character query | 317.34 → 69.12 µs | 4.62× / 4.70× |
| encode, paragraph of ~375 characters | 6.118 → 1.149 ms | 5.11× / 5.01× |
| encode, non-ASCII paragraph | 2.370 → 0.509 ms | 4.55× / 5.10× |
| DenseEmbeddingIndex.search, text query, top 5 of 32 | 224.53 → 76.89 µs | 2.84× / 2.53× |
| DenseEmbeddingIndex.add_documents, 32 short texts | 38.00 → 8.31 ms | 4.63× / 4.56× |
| search with precomputed vector (untouched control) | 26.08 → 27.42 µs | 0.96× / 1.00× |
| encode empty string (early return) | 1.00 → 0.99 µs | 1.00× / 1.01× |

The nonempty text arms favored the candidate in 15/15 pairs in each run except for the single-character arm, which favored it in 14/15 and 15/15 pairs. These times are not an estimate for a live application or large index; precomputed vectors bypass this optimization, and larger matrix products can dominate overall search.

**Validation:** per run, 396 exact tensor comparisons via integer views (same float bits), 24 complete search-result comparisons including ranks, scores, metadata and subscores, and one exact full embedding-matrix comparison. Deterministic tests cover empty, short/repeated/non-ASCII text, small collision-heavy dimensions, nonstandard n-gram ranges, no inter-call buffer aliasing, and fallback when a CPU view is unavailable. Offline focused suite: 19 tests, 701 subtests, 2 dependency warnings. A blind reviewer found an incompatibility in the first candidate under `torch.func.functionalize`: NumPy could expose a view whose writes did not become registered mutations. The first candidate returned a zero vector for the public encoding fixture, while the pinned baseline returned an absolute-value sum of 2.3212194442749023. The corrected candidate retains the original path for functional tensors; both `mutations` and `mutations_and_views` modes now reproduce the baseline and eager output bit-for-bit. This is asserted in both benchmark runs and the regression test. Mocked checks confirm tracing/compilation flags and an unavailable private wrapper check skip the NumPy path. No GPU, arbitrary tensor subclass, real tracing/compiler or alternate array ABI validation. CPython/Torch eager CPU with ordinary input strings is the tested domain.

## Reproduce

From the repo root with the same test dependencies; the benchmark reads the original dense.py from an existing local Git object and checks its exact blob ID before importing it:

```sh
PYTHONPATH=. OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python audit_results/round6/text_embedding/compare.py --base e03d22431ecaac133943dedf507820efafd90eb0 --seed 871 --out /tmp/embedding-871.json
PYTHONPATH=. OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python audit_results/round6/text_embedding/compare.py --base e03d22431ecaac133943dedf507820efafd90eb0 --seed 62 --out /tmp/embedding-62.json
PYTHONPATH=. OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python audit_results/offline_pytest.py -p pytest_asyncio.plugin -p no:cacheprovider -q tests/test_text_embedding_bucket_updates.py tests/test_m6_hybrid_retrieval.py tests/test_retrieval_math_properties.py tests/test_offline_reader_journey.py
```
