"""Finite protocol abstractions, not a proof of universal Python behavior.

Assumptions:
* one reader and one writer execute finite work, no unexpected exception;
* query's result is produced by a worker; reader release occurs only when the
  event loop resumes in the baseline, inside worker in the corrected protocol;
* one cache value initially belongs to model A; one background transition to B;
* write persistence either succeeds or fails atomically before the rename;
* executor rejection means no runnable job was accepted.
"""
from collections import deque
from itertools import product


def reachable(initial, transitions):
    paths = {initial: []}
    queue = deque([initial])
    while queue:
        state = queue.popleft()
        for label, nxt in transitions(state):
            if nxt not in paths:
                paths[nxt] = paths[state] + [label]
                queue.append(nxt)
    return paths


def lifecycle_edges(state, fixed):
    """q = not started, reader+worker active, worker done, reader released;
    w = not started, writer waiting, writer committed.
    """
    q, w = state
    event_loop_free = fixed or w != 1
    if q == 0 and w != 1 and event_loop_free:
        yield "query acquires reader", (1, w)
    if q == 1:
        yield "query worker completes", (2, w)
    if q == 2 and event_loop_free:
        yield "release reader", (3, w)
    if w == 0 and event_loop_free:
        if q in (1, 2):
            yield "writer waits for reader", (q, 1)
        else:
            yield "writer commits", (q, 2)
    if w == 1 and q == 3:
        yield "writer commits", (q, 2)


for fixed in (False, True):
    edges = lambda state: lifecycle_edges(state, fixed)
    states = reachable((0, 0), edges)
    terminal = [s for s in states if not list(edges(s)) and s != (3, 2)]
    print(f"lifecycle fixed={fixed}: reachable={len(states)}, deadlocks={terminal}")
    if terminal:
        print("  counterexample:", " -> ".join(states[terminal[0]]))
    assert bool(terminal) == (not fixed)


def cache_edges(state, fixed):
    # phase: 0=A+cache A; 1=B+cache A; 2=B+cache B/empty
    phase, answer = state
    if phase < 2:
        yield "advance promotion", (phase + 1, answer)
    if answer is None and (not fixed or phase != 1):
        yield "admit query", (phase, ("B", "A") if phase == 1 else (("A", "A") if phase == 0 else ("B", "B")))


for fixed in (False, True):
    states = reachable((0, None), lambda state: cache_edges(state, fixed))
    violations = [s for s in states if s[1] is not None and s[1][0] != s[1][1]]
    print(f"cache transition fixed={fixed}: reachable={len(states)}, stale responses={len(violations)}")
    if violations:
        print("  counterexample:", " -> ".join(states[violations[0]]))
    assert bool(violations) == (not fixed)


# A compact stage/commit model. Exhaust all length-4 sequences of successful or
# unsuccessful transitions across two model identities.
for fixed in (False, True):
    violations, checked = 0, 0
    for seq in product(product(("A", "B"), (False, True)), repeat=4):
        mem, disk = "A", "A"
        for candidate, success in seq:
            # baseline mutates memory first; fixed publishes only after success.
            if success or not fixed:
                mem = candidate
            if success:
                disk = candidate
            if mem != disk:
                violations += 1
            checked += 1
    print(f"persistence fixed={fixed}: {checked} transition prefixes, mismatches={violations}")
    assert bool(violations) == (not fixed)


# Job invariant: active reservation iff executor accepted the work. This is the
# submission boundary only; worker completion is a distinct state machine.
for fixed in (False, True):
    violations = 0
    for success in (False, True):
        accepted = success
        active = success or not fixed
        violations += active != accepted
    print(f"job submission fixed={fixed}: two outcomes, mismatches={violations}")
    assert bool(violations) == (not fixed)
