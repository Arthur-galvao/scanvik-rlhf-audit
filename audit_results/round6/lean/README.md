# Kernel-checked score stability in Lean 4.22.0

The original three round-4 declarations were first checked unmodified with Lean 4.22.0 (exit 0). The [final proof source](../../round4/math/SimilarityStability.lean) additionally ties both references to the same sequence of query edits and checks a concrete tight-bound example. The compiler produced an actual `.olean` with `--trust=0` and warnings as errors. [Recorded compiler output](verified.txt) · [axiom inventory](expected-axioms.txt).

| Declaration | Precisely what was checked |
|---|---|
| `point_stability` | An edit to one natural-number query coordinate can gain or lose at most its 0/1 edit cost in agreement with a fixed reference. |
| `count_stability` | The bound sums over **every finite list** of aligned old-query, new-query and reference coordinates, not just the previously enumerated cases. |
| `rank_gap` | Given the scalar score bounds, a lead greater than twice the edit count stays strict. |
| `same_edit_budget` | Projecting a shared list of aligned coordinates onto either of two references gives the same query edit count. |
| `rank_after_shared_edits` | The rank claim holds for the two projections; it derives their score bounds by induction rather than taking them as assumptions. |
| `equality_boundary` | A specific two-coordinate, one-edit example with initial lead exactly twice the edit count becomes a tie. |

The scored domain is **exact, unnormalized natural-number agreement counts for aligned vectors and fixed references**. Dividing by a common positive length preserves the mathematical ordering, but no rational or IEEE-754 float division theorem is asserted to be compiled here. This does not prove LSH candidate membership, document-level semantic similarity, Python source correctness, or the whole service. It complements rather than replaces the [Python correspondence checks](../../round4/math/README.md).

## Reproduce

With a local Lean 4.22.0 on PATH, run `sh audit_results/round6/lean/verify.sh` from the repository root. To use a portable install, set `LEAN` to its absolute `bin/lean` path. The [toolchain pin](lean-toolchain) is for elan users. No Mathlib, package downloads, or credentials are required during verification.

The [official tagged Linux x86-64 archive](https://github.com/leanprover/lean4/releases/tag/v4.22.0) is `lean-4.22.0-linux.tar.zst`, 394,335,390 bytes. Its downloaded SHA-256 matched the digest listed by the [official release API](https://api.github.com/repos/leanprover/lean4/releases/tags/v4.22.0): `85097a4d659fe388193a5efb0c413b880e101f1290cc41d00eb60847b18f064e`. Compiler build commit: `ba2cbbf09d4978f416e0ebd1fceeebc2c4138c05`. No native binary, compiled object, or compiler archive is committed.

The [verification script](verify.sh) checks the pinned version, emits a temporary compiled object, requires exactly the recorded transitive axiom inventory for all six theorems and rejects a deliberately false strict inequality. Only the standard Lean principles `propext` and `Quot.sound` occur in that inventory; two declarations use no axioms at all. No custom axioms or proof placeholders were introduced.

## Additional exact-integer bucket accumulation model

[BucketAccumulation.lean](BucketAccumulation.lean) models the ordered bucket update fold underlying the encoder. It proves a coordinate-wise formula via induction against a separate filter/map/sum expression, not by comparing two copies of an implementation.

| Declaration | Precisely what was checked |
|---|---|
| `coordinate_sum` | Given any initial integer count function, any finite list of signed contributions and any coordinate, the ordered fold equals the initial coordinate plus the sum of precisely the entries assigned to that bucket. |
| `untouched_coordinate` | If no input entry targets a coordinate, that coordinate does not change. |
| `equal_totals_equal_coordinate` | Sequences with equal starting values and equal matching signed totals produce equal final values at that coordinate. |

The model includes repeated buckets and arbitrary integer deltas, hence also the encoder's ±1 case. It abstracts state as a total function on natural-number bucket identifiers. It says nothing about bounded indices, hashing, float32 rounding, normalization, Torch/NumPy aliasing or allocation, device placement, or performance. In particular, equal exact totals do **not** authorize reordering floating-point additions. The runtime optimization still requires direct implementation parity and benchmark evidence.

Run `sh audit_results/round6/lean/verify-buckets.sh` from the repository root. [Recorded compiler output](verified-buckets.txt) · [axiom inventory](expected-bucket-axioms.txt). With Lean 4.22.0, trust level zero, warnings as errors and actual temporary compiled object, all three were accepted. The declarations use only the standard Lean axioms `propext`, `Classical.choice`, and `Quot.sound`; no custom axioms or proof placeholders were introduced.
