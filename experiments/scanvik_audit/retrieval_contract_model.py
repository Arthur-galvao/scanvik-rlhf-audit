"""Symbolic model checks of real-number ranking contracts (not floating-point proofs)."""
from z3 import And, Bool, If, Int, Or, Reals, Solver, sat, unsat


def check_scaled_squared_norm():
    a, b, scale = Reals("a b scale")
    old_sq = a*a + b*b
    scaled_sq = (a*scale)*(a*scale) + (b*scale)*(b*scale)
    solver = Solver()
    solver.add(scale > 0, old_sq > 0, scaled_sq != scale*scale*old_sq)
    assert solver.check() == unsat
    # The squared-dot ratio is invariant under positive rescaling; sign is preserved.
    q1, q2 = Reals("q1 q2")
    dot = a*q1 + b*q2
    scaled_dot = (a*scale)*q1 + (b*scale)*q2
    solver = Solver()
    solver.add(scale > 0, old_sq > 0,
               Or(scaled_dot != scale*dot, scaled_dot*scaled_dot*old_sq != dot*dot*scaled_sq))
    assert solver.check() == unsat
    print("Positive rescaling preserves normalized real-valued direction; extreme float32 behaviour tested separately.")


def check_rrf_zero():
    rank = Int("rank")
    solver = Solver()
    solver.add(rank >= 1, rank + 0 <= 0)
    assert solver.check() == unsat
    # 1/rank != 1/(rank+60) for every positive rank (cross multiplied).
    solver = Solver()
    solver.add(rank >= 1, rank + 60 == rank)
    assert solver.check() == unsat
    print("RRF smoothing k=0 valid for positive ranks; substitution with 60 changes the score.")


def check_failed_insert_state():
    existed, valid = Bool("existed"), Bool("valid")
    old_model = If(valid, True, False)  # removes before validating
    new_model = If(valid, True, existed)
    solver = Solver()
    solver.add(existed, valid == False, old_model != existed)
    assert solver.check() == sat
    solver = Solver()
    solver.add(valid == False, new_model != existed)
    assert solver.check() == unsat
    print("In presence/absence abstraction, rejected replacement preserves state only when validation precedes removal.")


if __name__ == "__main__":
    check_scaled_squared_norm()
    check_rrf_zero()
    check_failed_insert_state()
