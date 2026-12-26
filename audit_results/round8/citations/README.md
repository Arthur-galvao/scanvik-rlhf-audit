# Exact lexical prefix matching, round 8

**Scope.** CPU lexical entailment in `CitationVerifier`, not model inference, training,
security or the whole application. The baseline (R6 commit
`c42ee12471244b987532d1c83784a21d1cab5b80`) scanned the context twice per claim,
once with duplicates for containment, then with unique words for intersection.
Before changing code, cProfile on 3 sweeps of the project's 30 golden reference
answers and contexts put the original matcher first by self time (34 ms of 87 ms,
80,847 calls; calls vary with set order). This real workload motivated the change.

**Algorithm and contract.** Match exact words first. A non-exact match requires
both lengths ≥4, equal first four characters, and length gap ≤6. Index the
observed context lengths for just the prefixes for which a claim word still
needs a match. Membership of the resulting set replaces repeated existential scans;
the denominator, duplicate counts, arithmetic order, all numeric/negation rules
and the threshold remain unchanged. A customized `_tokens_match` still uses the
original per-occurrence scan. This is not a change to the meaning or accuracy
of the heuristic. It trades transient prefix/length sets for fewer comparisons.

**Timing** (ms per batch; ratio of medians). Same process and inputs for each pair,
10 paired samples (AB/BA alternating); each sample times 10 executions per
implementation after equality checks/warm-up. Two independent processes with
different hash seeds and shuffled case order. Standard logging sinks disabled
for both; offline Python CPU only, excludes setup and model/network I/O.

|Hash seed|30 golden answer-context pairs, check_entailment|30 complete verify_benchmark_case reports|4 tiny/empty controls|
|---|---|---|---|
|321|6.275 → 1.278 (4.91×)|13.172 → 5.690 (2.32×)|0.01355 → 0.01199 (1.13×)|
|587|6.051 → 1.253 (4.83×)|12.831 → 5.741 (2.23×)|0.01272 → 0.01264 (1.01×)|

Every case produced identical boolean decisions and exact float representations
and identical complete citation reports. The tiny control is noise scale; not a
universal speedup. This is a paired micro/integration benchmark of stored text,
not a benchmark of live user traffic nor a proof of a 4× time bound.

**Checks.** 13 focused tests passed (10 pre-existing, 3 new): all 2,197 contexts
of length three over a boundary-heavy vocabulary vs the original predicate;
600 seeded score/decision differentials; a stateful override exercises the
ordered fallback. Raw samples and their order are in the two JSON siblings.
From repo root with project dependencies available:

```sh
PYTHONPATH=. python -m pytest -q tests/test_{m4_citation_verifier,citation_prefix_index}.py
for seed in 321 587; do
  PYTHONPATH=. PYTHONHASHSEED=$seed python audit_results/round8/citations/compare.py --output /tmp/citations-$seed.json
done
```
