# Dense cached-vector batch insertion

Base: `4b99f02c363d731951a5d01d4ac641f072e94c7d`; candidate runtime and tests: `8f35a9558ebac70de02e00356e76df6076900573`.

**Observation.** A pre-change CPU cProfile of public `DenseEmbeddingIndex.add_documents` with 4,096 distinct catalog documents and 128 float32 components per row took 0.272 s, including 0.120 s in 4,095 calls to `torch.cat`. When building a fresh index this copies matrices of lengths 2 through N, although the final matrix only has N rows.

**Change.** For a list of >=32 ordinary documents with distinct, fresh string IDs and an explicit, plain float32 NumPy embedding matrix, normalize each row using the existing routine and concatenate once. Existing matrix rows come first. Publish only the accepted prefix if normalization fails. Replacements, duplicate IDs, dynamic embeddings, instance/subclass/class-level overridden methods, shorter inputs and other representations use the ordinary insertion loop. Search and hybrid code are unchanged. The fast path retains a temporary tensor object per input row until concatenation; maximum memory was not benchmarked. This is not a streaming algorithm.

## Paired public-API timings

Single-thread torch, CPU, 128 dimensions, synthetic cached vectors with fixed seeds. Two fresh Python processes; A then B in run 742, B then A in run 743; a warmup precedes samples. Cells show median baseline → candidate in milliseconds. Last two columns time the subsequent twelve top-10 queries, **not** ingestion. Each JSONL file includes repeats, dependency versions and SHA-256 digests of the matrix bytes, IDs, top-ten IDs, ranks and score hex values. Digests match within every pair.

| Records | Insertion: seed 742 | Insertion: seed 743 | Twelve queries: 742 | Twelve queries: 743 |
|---:|---:|---:|---:|---:|
| 0 | <0.001 → <0.001 | <0.001 → <0.001 | 0.004 → 0.004 | 0.002 → 0.002 |
| 8 | 0.327 → 0.305 | 0.175 → 0.177 | 0.764 → 0.735 | 0.410 → 0.402 |
| 256 | 6.225 → 5.264 | 5.974 → 5.850 | 0.716 → 0.651 | 0.555 → 0.615 |
| 4,096 | 348.40 → 98.03 | 216.36 → 81.98 | 1.876 → 2.595 | 1.627 → 2.906 |
| 12,000 | 3364.72 → 334.54 | 1674.51 → 380.09 | 10.20 → 5.554 | 4.235 → 5.571 |

Insertion speedups on this fixture: **2.64–3.55× at 4,096**, **4.41–10.06× at 12,000**. Large-case medians use only two samples per process; run-to-run baseline variance is large. Immediate post-build query times vary; the query code was unchanged and there was no demonstrated query speedup. This is not an overall speedup for RLHF, hybrid retrieval, text embedding, or GPU, nor a general multiplier. No live services, real customer corpora or memory profiles used.

From the repository root with the CPU requirements installed, run:

```sh
PYTHONPATH=. python audit/r9/bench_dense_batch.py 742
PYTHONPATH=. python audit/r9/bench_dense_batch.py 743
python -m pytest -q tests/test_dense_cached_batch.py tests/test_dense_retrieval_audit.py tests/test_m6_hybrid_retrieval.py tests/test_retrieval_math_properties.py
```

Local scoped suite: 36 passed and 666 subtests passed. Covering existing state, threshold controls, ties, signed zero, non-contiguous slices, duplicate/replacement order, bad-row partial commits, custom embedder/subclass callbacks, class-level hooks observing progress and cancellation and normal retrieval results.
