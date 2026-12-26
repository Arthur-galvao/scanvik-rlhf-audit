"""Bounded abstract equality-count proof for integer-vector MinHash.

Assumes each operator.eq evaluation on built-in integers returns bool and
the vectors are not concurrently mutated. Does not verify Python internals.
"""
from z3 import Bool, If, Int, Solver, Sum, unsat
for n in (1, 4, 32, 128, 256):
    solver = Solver()
    matches = [Bool(f"same_{n}_{i}") for i in range(n)]
    old = [Int(f"old_{n}_{i}") for i in range(n)]
    new = [Int(f"new_{n}_{i}") for i in range(n)]
    for i, equal in enumerate(matches):
        # Generator contributes one iff the equality test is true.
        solver.add(If(equal, old[i] == 1, old[i] == 0))
        # Python sum counts booleans as 1/0.
        solver.add(new[i] == If(equal, 1, 0))
    solver.add(Sum(old) != Sum(new))
    result = solver.check()
    assert result == unsat
    print(f"n={n}: unequal counts {result}")
# Normalization denominator is identical; hence the unchanged outer
# argmax comparison, lexicographic tie resolution, and upper-bound exit
# see exactly the same float scores (test separately by generated oracle).
