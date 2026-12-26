# Lean 4 correctness checks (Scanvik RLHF, R8)

Baseline: `c42ee12471244b987532d1c83784a21d1cab5b80`. These are verified
properties of mathematical models, not proofs that Python or its dependencies
implement the models, and not predictions about wall-clock speed.

**LexicalProjection.lean** models the exact-match fast path plus four-character
prefix and length buckets in `CitationVerifier.check_entailment`. For every
claim, context and claim token, eligibility of a token under the original
linear existential test equals exact membership OR membership of an indexed
length within the inclusive ±6 range. Building buckets only for long missing
claim tokens is sufficient. The hit-count theorem works for any list drawn
from the claim (including repetitions or deduplicated representatives), the
two denominators are not changed. Tokens here are lists of characters;
the theorem starts *after* tokenization. It does not prove meaning, factual
entailment, data-structure implementation, Python floating-point behavior,
or end-to-end equivalence of all verifier code.

**StableTopK.lean** proves that, for every cutoff and list of rows with
natural-number rank keys, truncating after every right-fold insertion gives
exactly the same ordered prefix as full insertion sorting and then taking the
cutoff. Separate tie theorem: if all scores are equal, the output prefix keeps
the earliest original IDs. This is a specification and not a new BM25
implementation or speed claim. It does not prove Python's sort, float/NaN
comparisons, or negative Python slicing. The pure BM25 differential imports
the actual index and checks normal homogeneous-length documents, first-posting
order, ties, exact scores/ranks, and zero/beyond-length cutoffs (121 corpora,
4,008 comparisons); this finite check is not a general equivalence proof.

Reproduce from the repository root:
1. `LEAN=/path/to/lean-4.22.0/bin/lean bash audit/r8/verify_lean.sh`.
2. In a Python environment with the project import dependencies:
   `PYTHONPATH=. python audit/r8/ranking_conformance.py`.

The script uses `--trust=0 -DwarningAsError=true`, checks the transitive
axiom reports of all seven public theorems against Lean's standard axioms,
then confirms that each of two deliberately corrupted proof inputs is
rejected. Semantic witnesses: rows with distinct IDs and identical scores at
cutoff 1 reverse winners if the earlier row no longer wins ties; tokens
"abcd" and "abcdxxxxxx" have a gap of exactly 6 and are dropped by the
mutated exclusive upper endpoint.
