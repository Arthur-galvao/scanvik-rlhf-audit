# Round 9 — practical CPU generation, scalable indexing and additional formal contracts

All three batches independently approved; final cumulative snapshot uses the reviewed Python 3.11–3.12 dependency alternative. No lock changes in this round.

## Ordinary local inference failure fixed

[Reproduction and tests](reproduction/README.md), source pin `0be5f0aabe60e742ccbd5e6bbef08c87074dd7ed`. The cached standalone MiniGPT decoder attempted a position outside its learned table when generating the default 200 new tokens; longer prompts also failed. The fixed generator keeps the cached fast path while in-window, then recomputes the shifted suffix to preserve absolute-position semantics. Six newly added cases fail on the previous code and pass on the candidate. Independent review compared 256 cached and 256 uncached token sequences to a fresh full-forward reference (greedy and seeded stochastic inputs); all candidate sequences identical, versus 176 position assertions in the original cached runs. The standalone default generation CLI with an actual locally initialized CPU model returned the input prompt plus all 200 expected sampled characters. No pretrained quality, external model, training or GPU claim.

## Scalable cached-vector ingestion

[Benchmark details and paired result digests](../../audit/r9/DENSE_BATCH.md). Initial runtime `dd24ac87183fc1808d42c0347b962cb8fe37b8ab` HELD by review because a class-level progress/cancellation hook could be bypassed. Corrected runtime `8f35a9558ebac70de02e00356e76df6076900573`; final measured evidence `292bca37a61bb4eeb9c7620b26186f64c21d68d0`, APPROVE in ordinary CPU domain. Both cancellation hooks preserve the expected seven-entry prefix; independent reviewer matched 150 parity scenarios and ran 36 tests / 666 subtests.

| Workload | Author paired-process ratios | Independent final median |
|---|---:|---:|
| 4,096 cached 128-d float32 vectors, ingestion | 2.64–3.55× | 227.04 → 89.33 ms (2.54×) |
| 12,000 cached 128-d float32 vectors, ingestion | 4.41–10.06× | 1,579.99 → 267.39 ms (5.91×) |
| Following 12 top-10 queries, 12,000 vectors | mixed/no reliable improvement | 4.18 → 5.15 ms (0.97 ms slower total) |

All matrices, IDs and ranked scores compared exactly. Large-case benchmark sample counts are small and baseline variance is high. Small controls were near parity. Peak memory, allocation-failure/OOM behavior, simultaneous access, learned embeddings and end-to-end product latency are untested; no universal speedup claimed.

## Lean 4

[Dense batch theorem source and reproduction](../../audit/r9/lean/README.md), pin `43c5418715a8ac1fcc5b943c7101093f1a10d6c9`. Reviewer independently recompiled 5 theorems + 3 examples with Lean 4.22.0, `--trust=0` and warnings fatal; core axioms only. Both theorem and concrete witness rejected reversed row mutation. 1,060 CPU scenarios reproduced against original and initial batch runtime; final integrated candidate also passed all 1,060. The model proves abstract serial/batch publication equivalence, accepted prefix and alignment of IDs with rows, not runtime floating-point or resource/concurrency behavior. All prior verified Lean files also recompiled on the final candidate, for 21 named checked declarations.

## Integration gate

[Final full-suite evidence](integrated-suite.log): **345 passed, 862 subtests, 1 deselected (local Ollama probe), 2 warnings, 35.15 seconds**, exit 0. The four plus 29 verified CPU-compatible wheels were reinstated from lock-bound requirements; the other available CPU dependencies are not an entire clean lock install. No upstream service, real training or pretrained model availability was tested. No claims of a completed security audit or global performance improvement.

Highest-value outstanding validation: fresh exact-lock installation across supported platforms, authorized real-model/GPU workflows and actual application quality/latency/memory benchmarks with representative workloads.
