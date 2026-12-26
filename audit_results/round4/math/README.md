# Similarity scores under coordinate edits

**New claim, not a bug fix.** The previous round checked equivalence of two match-count implementations. This check certifies how much the score can change when a query signature changes. It uses no text corpus, service, network, LSH lookup or model training.

Let a query and two fixed reference signatures have equal positive length `n`. The scorer counts equal coordinates and divides by `n`. When `e` coordinates of the **signature** are edited:

1. The exact count against *each* fixed reference changes by at most `e`, so the rational similarity changes by at most `e/n`.
2. If reference A led B by **strictly more than** `2e` matches, then A still leads B after the edit. This is a sufficient condition, not a necessary one.
3. The strict inequality matters. With query `[0,0]` and references `[0,0]`, `[1,1]`, a one-coordinate edit to `[0,1]` changes scores from `1,0` to `0.5,0.5`. An initial lead equal to `2e` does not guarantee a strict lead.

**Evidence.** [Python checker](check_stability.py) verifies four exact SMT obligations (one-coordinate bound, induction base/step and order preservation) using Z3. Summing the single-coordinate inequality yields the bound for any finite equal-length vectors; dividing by positive `n` preserves it in rational arithmetic. The Python implementation was compared separately with a count/rational oracle on 1,069 ordered signature pairs. Exhaustive binary lengths 1–4 and ternary length 3 covered 24,363 query/edit/reference triples and 601,345 query/edit/reference-pair tuples. Of the latter, 10,116 satisfied the strict-margin premise, including **1,896 with actual edits**. The real, cached Python scores preserved order in every qualifying case. [Exact output](results.txt).

**Lean status:** [standalone Lean 4 source](SimilarityStability.lean) formalizes the natural-number count bound and ranking implication. It contains no `sorry` or axioms introduced by this file. No Lean toolchain was installed in the validation environment: the source is **not kernel-checked here**. The Z3 run and Python correspondence are checked, independently of Lean source validity. The code imports Lean core rather than Mathlib.

**Reproduce** from the repository root in an isolated environment with the tested project dependencies and `z3-solver`:

```sh
PYTHONPATH=. python audit_results/round4/math/check_stability.py
# With a local Lean 4 toolchain, separately kernel-check the Lean draft:
lean audit_results/round4/math/SimilarityStability.lean
```

**Limits.** A one-word edit to a document need not change only one signature coordinate. The LSH candidate set may change; the guarantee compares fixed references, not end-to-end search or the semantic similarity of texts. The induction is about integer counts and exact normalized rationals. Finite Python checks use normal floating-point division; they do not prove every possible float-level outcome for arbitrary lengths. No runtime or production behavior changed.
