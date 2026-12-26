# Lifecycle protocol validation (bounded third round)

Source: integrated candidate `cfa62eeebd27be7b4f33678dca2e3bf2d1e5c36e`.
This round changes only tests, an independent model checker, and this report.
It extends validation of previously reproduced correctness properties, not a
search for new defects or validation of a deployed service.

## Finite-state model checking

Run:

```sh
python experiments/scanvik_audit/lifecycle_protocol_models.py
```

The checker performs breadth-first traversal of each finite transition system,
checks every reachable state, records every explored edge, and retains a
shortest witness for each violated property. A terminal state must correspond
to every scheduled participant completing. State counts are **distinct
reachable states**, not counts of independent failures in the application.
The negative controls are deliberate protocol abstractions of previously
reproduced failure classes.

| Protocol | Variant | Reachable states | Edges | Terminal states | Violated states |
|---|---|---:|---:|---:|---|
| Manager RW + CAS | No generation guard | 1,510 | 2,933 | 12 | 198 obsolete approvals |
| Manager RW + CAS | Public version only | 1,510 | 2,933 | 12 | 80 obsolete approvals |
| Manager RW + CAS | Monotonic generation | 1,480 | 2,889 | 10 | 0 |
| Gateway admission and cache | Unserialized admission | 539 | 910 | 25 | 315 generation mismatches |
| Gateway admission and cache | Serialized admission | 168 | 220 | 9 | 0 |
| Persistence transaction | Mutate before write | 411 | 492 | 96 | 82 memory/disk divergence; 146 history mismatch |
| Persistence transaction | Stage, replace, publish | 289 | 372 | 52 | 0 |

The counts for distinct violated properties may overlap and are not additive.
The corrected finite protocols have no reachable nonterminal deadlocks.

### Manager read/write and release generation

Model: one thread takes a nested/reentrant read, one independent thread takes
a read, and three writers execute once each (same-reference same-version
promotion, rollback, approved candidate). The approval snapshot can occur at
any admissible point before its writer is queued. Waiting writers and the
exclusive owner are represented explicitly; any queued writer may acquire
exclusive ownership once the readers drain, with no FIFO assumption.

Safety invariants:

- At most one writer owns exclusive access; an owner never overlaps a live
  reader.
- The generation of every live reader snapshot is stable.
- The serving generation equals the count of successful transitions; the
  reference and public version equal the latest committed transition.
- A candidate approval can commit only when its captured generation equals
  the current generation at the point of exclusive publication. A rejected
  candidate cannot enter the committed history.

Shortest counterexample for both unguarded and public-version-only policies:
capture generation 0/version 2; another writer republishes the original
reference/version 2 (generation becomes 1); the old approval commits despite
an intervening transition. When the guard compares the monotonic generation
instead of the public version, the obsolete approval is rejected. No claim is
made that reusing a version must imply changed weights; the guard is
conservative and prevents using a previously issued approval after any
publication or rollback.

Implementation correspondence: `apps/serving_manager.py` increments
`total_promotions + total_rollbacks` after a successful write and checks
`expected_generation` while exclusive. The gateway captures the token by
`get_generation_snapshot`; `tests/test_release_generation.py` exercises the
actual local API, synthetic worker, and real statistical gate against an
intervening rollback, including public-version ABA.

### Gateway model/cache transition

This is a separate transition-lock model, not a claim that the gateway's
non-FIFO lock is the same as the manager's writer-priority condition.
Two query workers and two publishers arbitrate the transition lock; an
already-admitted reader finishes without taking that lock. Publishing updates
the model generation, invalidates the cache, then releases admission. A query
records both generations at admission; equality is the invariant. The
abstract cache generation tracks validity rather than its contents or text
similarity.

Shortest counterexample without serialized admission: publisher acquires,
updates model generation, a query is admitted before invalidation. The
candidate excludes this intermediate state from query admission. Existing
offline API regressions exercise the contention episode and the previously
observed old cached response tagged with the new model version.

### Single-instance persistent deployment transaction

Two callers each execute two ordered operations (promotion then rollback;
register anchor then promotion). All schedules and separately modeled
file-write rejection and rename rejection are explored. Each transaction
owns the lock, creates a private staged copy, writes it, replaces the file,
publishes memory and returns. In each success or failure return state,
the in-memory and file states must agree and equal the replay of successful
operations, including their ordered history. Failed operations are recorded
as aborted and do not contribute to history.

The legitimate transient gap after successful replace but before assignment
to in-memory state is **inside** the modeled transaction and excluded from
the return-boundary invariant. The negative control mutates memory before
file I/O, so a write failure returns an uncommitted state. The staged-copy
variant excludes this divergence. Correspondence: `evaluation/rollback_orchestrator.py`
holds a per-instance RLock, stages a deepcopy, and assigns memory after
`os.replace`.

## Correspondence tests against the actual candidate

```sh
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -m pytest -q \
  tests/test_lifecycle_protocol_properties.py \
  tests/test_release_generation.py tests/test_lifecycle_regressions.py \
  tests/test_learning_jobs.py tests/test_m6_serving_gateway.py \
  tests/test_m4_statistical_gating.py tests/test_live_learning_api.py
```

The new tests execute the real ModelServingManager and RollbackOrchestrator:

- All 3,125 operation strings of length five over capture, same-version
  promotion, different-version promotion, rollback and approval:
  **15,625 operations**, 1,125 accepted approvals, 2,000 stale rejections.
  An independent oracle compares model, version, generation and both
  transition counters after every operation.
- All six serial linearizations of two two-operation callers, with all
  3^4 combinations of success, injected open/write rejection and injected
  replace rejection: **486 traces, 1,944 operations**, 648 commits and
  1,296 aborts. Every return is compared with file contents, expected
  anchor/active pointer and ordered successful history. Failed writes leave
  the previous snapshot exactly unchanged and subsequent operations retry.
- One controlled nested reader with two queued writers and a late
  independent reader; no FIFO requirement between the queued writers.
- Two real persistence threads, one paused at the replace boundary and the
  other entering rollback; the history and both snapshots agree after
  completion.

The seven related test files passed **62/62** in 4.47 seconds on the audit
environment (CPU-only torch, dependencies available locally). The 5 new
tests passed alone in 3.63 seconds. Repeating the two synthetic threaded
scenarios 30 times each, plus the two exhaustive sequence tests once, passed
**62/62** in 0.703 seconds. This repeated-thread result is stability sampling,
not a proof of fairness. The related-suite and repeated runs used an audit
hook denying Python socket connects, DNS resolution and external process
launches; no model download, service or external source was required.

## Scope and limitations

- The finite models are handwritten protocol abstractions, not extracted
  from bytecode, nor checked against arbitrary external access to mutable
  objects. The correspondence tests are complementary, not a universal
  refinement proof of the Python implementation.
- The manager model bounds threads and operations as described; it treats a
  successful publication as one abstract commit and admits arbitrary ordering
  of waiting writers. It does not establish temporal fairness/starvation
  freedom for infinite arrival streams, arbitrary scheduler/cancellation
  behavior, or resource exhaustion. No latency or performance gain is
  claimed.
- The gateway model treats cache invalidation as finite synchronous work that
  completes without exceptional interruption; it does not reason about
  embedding equivalence, retrieval changes, external cache mutation or direct
  access that bypasses gateway admission.
- The persistence model is scoped to one in-process deployment instance,
  successful atomic rename or a failure before rename, and operation return
  boundaries. It does not prove power-loss durability, post-rename crash
  recovery, cross-process coordination, filesystem semantics on every
  platform, or simultaneous external edits to state files.
- The finite negative controls establish discrimination of the modeled
  prior failure classes, not new vulnerability findings; no live service,
  external network or production data was used. No production code changed.
