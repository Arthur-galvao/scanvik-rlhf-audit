"""Bounded abstraction of release generation, independent of the Python implementation."""
from itertools import product

# Score ordering shows why approval cannot transfer from one baseline to another.
from z3 import Int, Solver, sat
old, candidate, anchor = Int("old"), Int("candidate"), Int("anchor")
s = Solver()
s.add(0 <= old, old < candidate, candidate < anchor, anchor <= 50)
s.add(old == 38, candidate == 46, anchor == 48)
assert s.check() == sat
print("score witness (tenths):", s.model())

# Enumerate transitions between submission and approval: rollback or explicit
# promotion (possibly reusing the old public version). Generation increments
# on either state change. At this abstraction each change invalidates approval.
for policy in ("unguarded", "version_only", "generation"):
    violations = 0
    aba_examples = []
    traces = 0
    for length in range(4):
        for actions in product(("rollback","promote_v2","promote_v3"), repeat=length):
            model, version, generation = "old", 2, 0
            for action in actions:
                generation += 1
                if action == "rollback":
                    model,version="anchor",0
                elif action == "promote_v2":
                    model,version="old",2
                else:
                    model,version="new",3
            allowed = (policy=="unguarded" or
                       (policy=="version_only" and version==2) or
                       (policy=="generation" and generation==0))
            if allowed and generation != 0:
                violations += 1
                if model=="old" and version==2:
                    aba_examples.append(actions)
            traces+=1
    print(f"{policy}: traces={traces}, obsolete approvals={violations}; "
          f"version/identity ABA count={len(aba_examples)}; example={aba_examples[:1]}")
    assert (violations == 0) == (policy == "generation")
