# Dense index: checked batch/serial publishing contract

**Problem.** Collecting normalized rows before a single matrix concatenation
must not lose earlier inserts if a later row fails validation. IDs and row
positions also must not drift. An all-or-nothing batch would silently change
the existing public method's behavior.

**Lean result.** `DenseBatch.lean` models a serial method that publishes each
successful pair immediately, and a batch method that buffers already validated
pairs and publishes their prefix. Inputs are successes carrying arbitrary
key/row values, or errors carrying arbitrary error values. For every finite
input, both models return exactly the same two complete columns and the same
first error (or no error). With initially paired rows, the output pairs are the
old pairs followed by the accepted prefix in original order. Equality of both
full columns is proved in addition to equality of their zip, since zip alone
could hide a dropped trailing entry. These are proofs about return/exception
boundaries, **not** visibility to concurrent observers during an operation.

**Limits.** Mapping this model to the optimized dense index requires ordinary
fresh, distinct IDs and the explicit float32 matrix fast path. The key/row
payload is opaque; the proof does not model normalization, rounding, NumPy,
PyTorch, device/storage behavior, allocation/cat failures, metadata dictionary
implementation, callbacks, subclasses, or simultaneous access. The collection
definition is an extensional specification, not the algorithm for packing a
tensor. No theorem claims a timing speedup, or verifies Python itself.

**Empirical bridge.** `conformance.py` independently checks the public CPU API
against expected state at return/failure: order, document objects/contents,
all float32 row bits, empty-state convention and exception class. It uses
exactly representable normalized/zero rows. Small-list cases cover empty
through three records, bad dimensions and missing vectors. Float32 NumPy
matrices cover 31/32/33/64 fresh documents, nonempty and empty initial state,
success and nonfinite row at every offset. 31 is below the candidate threshold;
32/33/64 meet its input guard. Cases are finite conformance evidence, not a
general equivalence proof about Python floats.

**Reproduce.** At the repository root with Lean 4.22.0 and the Python runtime
dependencies installed:

```sh
# Set LEAN to an absolute path if lean is not on PATH.
python3 audit/r9/lean/check.py
HF_HUB_OFFLINE=1 PYTHONPATH=. python3 audit/r9/lean/conformance.py
```

The verifier sets `--trust=0 -DwarningAsError=true -j 1`, writes compiled
output only in a temporary directory, checks every named theorem's axiom
report, then reverses the accepted rows and requires both an unsolved theorem
and a false concrete witness. Only the core axioms `propext` and `Quot.sound`
are admitted by this checker; no placeholders/custom axioms are used. The
toolchain was reinstalled from Lean's official v4.22.0 Linux x86-64 archive
(394335390 bytes; SHA-256
`85097a4d659fe388193a5efb0c413b880e101f1290cc41d00eb60847b18f064e`).
Baseline/candidate revision IDs, tool versions and counts are in
[evidence.txt](evidence.txt).
