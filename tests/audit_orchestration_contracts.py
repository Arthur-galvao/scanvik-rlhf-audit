"""Standalone Z3 proofs for abstract orchestration contracts.

This is not a proof of the complete Python/PyTorch implementation. The tests in
test_audit_orchestration.py connect concrete counterexamples to those contracts.
All constraints model finite/valid values; IEEE exceptional values and external
callbacks are outside the arithmetic models.
"""
from z3 import And, Bool, If, Int, Not, Real, Solver, sat, unsat


def check(name, assumptions, violation, expected):
    s = Solver()
    s.add(*assumptions, violation)
    result = s.check()
    assert result == expected, (name, result, expected)
    print(f"{name}: {result}" + (f", witness={s.model()}" if result == sat else ""))


# ORCH-BUCKET: ideal real-valued tokens, capacity, times and cost.
C, T, r, dt, cost = map(Real, ["capacity", "tokens_before", "rate", "elapsed", "cost"])
refill = If(T + r * dt <= C, T + r * dt, C)
updated = If(refill >= cost, refill - cost, refill)
valid = [C >= 0, T >= 0, T <= C, r >= 0, dt >= 0, cost >= 0]
check("BUCKET bound invariant", valid, Not(And(updated >= 0, updated <= C)), unsat)
check("BUCKET charge cannot add credit", valid, updated > refill, unsat)
check("BUCKET historical signed-cost witness", [C == 2, T == 2, r == 0, dt == 0, cost == -1],
      updated > C, sat)
check("BUCKET historical wall-regression witness", [C == 2, T == 1, r == 1, dt == -10, cost == 1],
      updated < 0, sat)

# ORCH-PENDING: arrivals after training's captured pending count must remain.
n, a = Int("pending_start"), Int("arrivals_after_start")
check("PENDING conservation", [n >= 0, a >= 0], n + a - n != a, unsat)
check("PENDING historical reset witness", [n >= 0, a > 0], 0 != a, sat)

# ORCH-STALE: a promotion must preserve the training snapshot epoch.
epoch0, epoch1 = Int("baseline_epoch"), Int("current_epoch")
gate_approves = Bool("gate_approves")
new_guard = And(gate_approves, epoch0 == epoch1)
check("STALE promotion blocked after rollback", [epoch1 > epoch0, gate_approves], new_guard, unsat)
check("STALE historical approval permits stale state", [epoch1 > epoch0, gate_approves], gate_approves, sat)

# ORCH-SCOPE: a cached result produced within a different contract is ineligible.
k_stored, k_requested, ev = map(Int, ["stored_k", "requested_k", "evidence_count"])
check("CACHE scoped cardinality", [k_stored >= 0, k_requested == k_stored, ev >= 0, ev <= k_stored],
      ev > k_requested, unsat)
check("CACHE historical unscoped witness", [k_stored >= 1, k_requested >= 1, ev >= 0, ev <= k_stored],
      ev > k_requested, sat)
check("CACHE scoped model/knowledge epoch", [epoch0 != epoch1], epoch0 == epoch1, unsat)

# ORCH-CAPACITY: no invalid pop at zero, and size <= capacity under append/replace.
cap, size = Int("entry_capacity"), Int("cache_size")
replacing = Bool("replacing")
after_remove = size - If(replacing, 1, 0)
new_size = If(cap == 0, size, If(after_remove >= cap, after_remove - 1, after_remove) + 1)
check("CACHE bounded size", [cap >= 0, size >= 0, size <= cap, If(replacing, size >= 1, True)],
      Not(And(new_size >= 0, new_size <= cap)), unsat)
check("CACHE historical zero-capacity pop", [cap == 0, size == 0], size >= cap, sat)
