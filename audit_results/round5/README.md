# Round 5 — measured BM25 optimization and Blood native-scorer pilot

## Decision and evidence

**Accept** one narrow Python BM25 improvement. **Keep** the current Python MinHash scorer in the application. A compiled Blood alternative and read-only packed-snapshot prototype are preserved as reproducible experiments, not production dependencies. The independent reviewers approved the three pinned artifacts within their stated domains.

| Work | Author measurements | Independent review |
|---|---|---|
| BM25 common top-10, broad workload | 19.32% / 19.10% median paired gains for 8,192 docs | 10.7% gain on separate 10k docs; ~45% less peak Python allocation |
| BM25 two moderate terms, top-10 | 17.34% / 15.83% gains | 11.5% gain on independent workload |
| Blood score, prepacked inputs | 3.42× / 3.34× | 3.464× |
| Blood score, Python-list conversion included | 0.51× / 0.50× (slower) | 0.508× |
| Blood fixed snapshot, 512 dense refs, build + pack + 32 queries | 1.73× / 2.24× | 1.842× |
| Blood fixed snapshot, 512 dense refs, build + pack + 1 query | 1.01× / 0.98× | 0.953× |

Blood results are Python time / pilot time. Returning every BM25 result had no consistent gain (reviewer median -2.9%). The Blood snapshot lost on sparse and early perfect-match queries. On 512 references, it retains an additional 578,816 bytes of traced Python allocations; reviewer packing cost was about 1.079 ms. The snapshot only works with a fixed input index by experimental contract, not enforced immutable storage. It is not approved for production replacement or mutable indexes. Blood is pre-alpha; passing its checks and tests is not a general formal proof.

## Reproduction links and reviews

- [BM25 benchmark and raw A/B pairs](bm25/README.md): pin `e429e9572f160bfecfaacd9381a5ca8098b4cfbe`. Independent review matched all 10,800 searches after 2,700 ordinary additions/replacements/removals, including 17,183 result rows and float bit representations. Two new focused tests passed.
- [Native Blood kernel, compile and check instructions, raw data](../../experiments/blood_similarity/README.md): pin `7cc9d07f837895a756754c0dd6921a09e393a92d`. Reviewer verified archive and version against saved official release metadata; 1,671 parity cases plus 2 native guards with independent seed 899. No performance benefit for direct replacement.
- [Fixed snapshot pilot](../../experiments/blood_similarity/SNAPSHOT.md): pin `09cae12aa298d969775a0063a69ec3cf69124a3c`. Reviewed raw report statistics and independently ran 400 exact decision/score/ID comparisons under seed 811. Dense 128/512 warm speeds 2.331×/2.631×. Cold 512, 1/8/32 queries: 0.953/1.277/1.842×. Actual index construction and packing included. No reliable single-query crossover; no promotion.
- [Integrated regression output](integrated-suite.log): 312 passed, 821 subtests, one deselected local Ollama probe, 2 warnings, 40.11s. Same CPU setup and offline guard. Log paths normalized. The standalone Blood artifacts added during or after the suite are not part of pytest collection and do not affect production.

Only retrieval/bm25.py changes runtime behavior in this round; no upstream modifications, external submissions, live-provider checks or end-to-end product latency claims.
