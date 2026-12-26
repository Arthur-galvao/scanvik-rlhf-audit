"""Finite symbolic checks of the attribution contract, not Python code verification.

Run with z3-solver installed: python experiments/scanvik_audit/citation_attribution_model.py
"""
from z3 import And, Bool, Contains, If, Ints, Or, Solver, String, Sum, sat, unsat


def check_disjoint_span_ownership():
    start1, end1, start2, end2, startc, endc = Ints("a b c d x y")
    ordered = And(start1 <= end1, end1 <= start2, start2 <= end2, startc < endc)
    owner1 = And(start1 <= startc, endc <= end1)
    owner2 = And(start2 <= startc, endc <= end2)
    solver = Solver()
    solver.add(ordered, owner1, owner2)
    assert solver.check() == unsat
    # The old +10 allowance admits an overlap; one citation cannot own two disjoint sentences.
    solver = Solver()
    solver.add(ordered, start1 == 0, end1 == 10, start2 == 10, end2 == 30,
               startc == 13, endc == 16,
               start1 <= startc, endc <= end1 + 10, owner2)
    assert solver.check() == sat
    print("Disjoint non-empty spans: exact ownership is unique; old tolerance has a witness.")


def check_group_count():
    # Boolean support is abstracted independently of the lexical entailment heuristic.
    # This all-or-nothing old_count is an illustrative abstraction of group-wide
    # credit, not an exact model of the old Python lookup (which selected the
    # first matching document, and used fallback context when no map existed).
    for n in range(1, 5):
        support = [Bool(f"supported_{n}_{i}") for i in range(n)]
        exact_count = Sum([If(x, 1, 0) for x in support])
        old_count = If(Or(*support), n, 0)
        solver = Solver()
        solver.add(Or(exact_count < 0, exact_count > n))
        assert solver.check() == unsat
        solver = Solver()
        solver.add(old_count != exact_count)
        assert solver.check() == (sat if n > 1 else unsat)
    print("For groups of 1–4 references, component-wise count obeys bounds; old group count diverges for >1.")


def check_id_identity():
    a, b = String("a"), String("b")
    solver = Solver()
    solver.add(a != b, a == "1", b == "10", Contains(b, a))
    assert solver.check() == sat
    solver = Solver()
    solver.add(a != b, a == b)
    assert solver.check() == unsat
    print("Substring matching admits distinct reference IDs; equality excludes them.")


if __name__ == "__main__":
    check_disjoint_span_ownership()
    check_group_count()
    check_id_identity()
