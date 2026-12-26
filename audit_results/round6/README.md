# Round 6 — actual Lean kernel checks and reviewed CPU optimization

## Formal verification

Official Lean 4.22.0 compiled nine declarations in two source files, with `--trust=0` and warnings as errors. Independently reproduced from exact pinned Git objects. Both verifiers produce a nonempty compiled object and check exact transitive axiom inventories; no sorry, admit or custom axioms. Similarity verification rejects a deliberately false strict inequality as a sanity control.

- [Six similarity declarations](lean/README.md): exact shared aligned query edits, invariant count differences and strict rank-margin preservation, with an equality-boundary tie. Pin `52dd25a07e69463af839f2cd33c1ae4a0153a09d`, source SHA-256 `d65da5fb2139ffda59f28dbf031c2ea1e9480e9449ae115c198d8a87cfca4775`. The original round 4 draft was also compiled unchanged.
- [Three bucket-accumulation declarations](lean/BucketAccumulation.lean): natural-number bucket indices and unbounded signed integer counts; ordered fold equals initial coordinate plus independently filtered contributions; untouched coordinates and equal totals. Pin `b4751eb663b6a7d24c96524120c18d9a18c10773`, source SHA-256 `5ae5e3ae548c4dea628aa560ef87c2b73285dbac4340074447cf12f255e1426b`. Reviewer also compiled separate concrete collision/mixed-sign examples.

The [reproduction instructions](lean/README.md) pin compiler release/hash and contain exact verification commands. These are real theorem proofs of abstract arithmetic models, not kernel proofs of the Python runtime, float32 rounding, storage sharing, candidate generation or application safety.

## Measured deterministic lexical embedding

[Benchmark logs, methods and code](text_embedding/README.md). Final pin `ff96630d99c63ce1f15f052b9d618a430a0d99c8`; preliminary pin `11b6d64f002beaf59b0c6146b195df6bdbab5fcb` was held by review.

| Entry point | Author paired speedup (two runs) | Independent paired speedup |
|---|---:|---:|
| Query text encoding | 4.62× / 4.70× | 4.635× |
| Text search top-k | 2.84× / 2.53× | 3.217× |
| Text ingestion | 4.63× / 4.56× | 4.180× |
| Precomputed vector search | 0.96× / 1.00× | 0.994× |

These are normal synthetic CPU workloads including lexical encoding and relevant index operations, not product-level latency. Different corpus sizes in independent review. No arithmetic reorder or new dependency. Final author runs checked 396 exact vectors, 24 full ranked results, matrix and both functionalization modes per run. Reviewer independently checked 289 exact vector/dtype/device comparisons, 48-row matrix with replacement and 60 complete ranked searches.

**Review caught a real compatibility regression:** the preliminary optimization passed its whole suite (315 tests, 856 subtests), yet a normal PyTorch functionalization transform did not retain external NumPy writes. It returned zero rather than the original result. The final guard retains normal tensor updates on functional wrappers and uncertain modes. Both functionalization modes passed, bit-exact; all six focused tests passed independent review; compiler/tracing and unavailable/throwing guard cases tested by mock. Reviewer changed verdict from HOLD to APPROVE within tested eager CPU/functionalization modes. Real GPU, tracing/compiler, other versions and arbitrary tensor subclasses remain unvalidated.

[Provisional log (not accepted)](provisional-suite.log) · [Final integrated log](integrated-suite.log): **318 passed, 862 subtests, 1 deselected local Ollama probe, 2 unchanged warnings, 35.32 s**, exit zero. Test counts are not distinct bug counts. No changes upstream or live provider tests.
