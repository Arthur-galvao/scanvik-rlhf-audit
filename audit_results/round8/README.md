# Round 8 — exact lexical acceleration and kernel-checked model proofs

Integrated on the separately reviewed Python 3.11–3.12 dependency alternative from round 7. No lockfile changes in this round.

## Performance and ordinary regression checks

[Lexical benchmark and raw A/B pairs](citations/README.md), source pin `35a237fb53aef9588031cc23c2a52725494bee49` against R6 baseline. Replaces repeated scans of the same context with exact default prefix/length membership; duplicate counts and arithmetic unchanged. Custom matcher overrides preserve conventional bound-call order.

| Workload | Author two runs | Independent review |
|---|---:|---:|
| 30 golden cases, lexical check | 4.91× / 4.83× | 4.93× (5.862 → 1.189 ms) |
| 30 cases, full citation verification | 2.32× / 2.23× | 2.22× (12.673 → 5.718 ms) |
| Tiny control | 1.13× / 1.01× | 1.04× |

An independent synthetic all-same-prefix workload was ~14% slower (209 → 238 microseconds per call). Short-circuiting in the old scan can be favorable. No universal speedup, real traffic, LLM inference, factual-quality or training claim. Independent reviewer APPROVE for ordinary inputs; unusual descriptors that change behavior with attribute lookup are outside the verdict. 13 focused tests passed; independent comparisons: 9,000 bit-identical scores/decisions, 500 conventional stateful override call traces, 100 complete reports.

## Lean 4.22.0 actual kernel checks

[Models, exact reproduction commands and limits](../../audit/r8/LEAN.md), proof bundle pin `7a99e28df7ef0e3923906cb3b14e2930f5486084` before its integration with the candidate. Seven new declarations independently reproduced with `--trust=0`, warnings fatal, no sorry/admit/custom axioms; allowed core axioms only. Two semantic mutation cases rejected. Across rounds 6 and 8 there are now **16 compiled declarations**.

- Three lexical projection theorems: exact membership, inclusive length window and indexed predicate equivalence for post-tokenization lists, including weighted/unique hits.
- Four stable-prefix sorting theorems: bounded right-fold insertion matches the full sorted prefix for natural-number rank pairs; equal keys keep earliest original IDs. No new BM25 runtime change. Independent actual BM25 correspondence: **4,008** exact query/limit comparisons across 121 normal corpora.

These are checked abstract contracts plus finite tests against code, not proofs of whole Python implementation, all floats/NaNs, semantics of the text, production safety or timing guarantees. Both proofs were recompiled on the integrated checkout; both deliberate mutations rejected. No security testing or exploit reproduction was performed in this round.

[Integrated regression](integrated-suite.log): 321 passed, 862 subtests, 1 deselected local Ollama probe, 2 warnings, exit zero in 33.07s. Python 3.12 CPU with round 7 strict patched wheel overlays and other available test dependencies; not a full lock install or test of external services.
