"""Independent finite-state abstractions for the approved lifecycle invariants.

Run with plain Python; no application imports, network or model calls. These are
bounded protocol checks, not an automatic proof of arbitrary Python executions.
All transitions are explicit and every reachable state is visited by BFS.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from typing import Callable, Generator, Hashable, TypeVar

S = TypeVar("S", bound=Hashable)
Edge = tuple[str, S]


def explore(initial: S, edges: Callable[[S], Generator[Edge[S], None, None]],
            check: Callable[[S], tuple[str, ...]],
            terminal: Callable[[S], bool]) -> dict:
    """Explore reachable states, retain first witness per violated property."""
    queue = deque([initial])
    predecessors: dict[S, tuple[S, str] | None] = {initial: None}
    violations: dict[str, int] = {}
    witnesses: dict[str, list[str]] = {}
    transitions = terminals = 0

    def path_to(state: S) -> list[str]:
        path = []
        while predecessors[state] is not None:
            previous, label = predecessors[state]  # type: ignore[misc]
            path.append(label)
            state = previous
        return list(reversed(path))

    while queue:
        state = queue.popleft()
        next_edges = list(edges(state))
        problems = list(check(state))
        if not next_edges:
            if terminal(state):
                terminals += 1
            else:
                problems.append("nonterminal_deadlock")
        for problem in problems:
            violations[problem] = violations.get(problem, 0) + 1
            if problem not in witnesses:
                witnesses[problem] = path_to(state)
        for label, nxt in next_edges:
            transitions += 1
            if nxt not in predecessors:
                predecessors[nxt] = state, label
                queue.append(nxt)
    return {
        "states": len(predecessors),
        "transitions": transitions,
        "terminal_states": terminals,
        "violations": violations,
        "witnesses": witnesses,
    }


# ---------------------------------------------------------------------------
# 1. Manager's reader/writer protocol and generation CAS.
#
# R0 nests one reentrant read; R1 has an independent read. W0 explicitly
# publishes the same public reference/version, W1 rolls back, W2 publishes an
# approved candidate after capturing a separate generation/version snapshot.
# Each writer can wait, acquire exclusive ownership, commit/reject, and release.
# Manual publishes and rollback may happen before or after the capture.
# This is the manager's own lock protocol (not a FIFO gateway lock model).
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ManagerState:
    readers: tuple[int, int] = (0, 0)  # R0 0..4; R1 0..2
    snapshots: tuple[int, int] = (-1, -1)
    writers: tuple[int, int, int] = (0, 0, 0)  # 0 pending; 1 waiting; 2 owner; 3 decided; 4 done
    model: str = "old"
    version: int = 2
    generation: int = 0
    history: tuple[int, ...] = ()
    captured_generation: int = -1
    captured_version: int = -1
    approval_generation: int = -1  # actual generation when W2 committed, if any
    approval_result: str = "pending"


def setat(values: tuple, index: int, value):
    return values[:index] + (value,) + values[index + 1:]


def active_readers(state: ManagerState) -> int:
    return (2 if state.readers[0] == 2 else int(state.readers[0] in (1, 3))) + int(state.readers[1] == 1)


def writer_owned(state: ManagerState) -> bool:
    return any(phase in (2, 3) for phase in state.writers)


def manager_edges(s: ManagerState, policy: str):
    owns = writer_owned(s)
    waiting = 1 in s.writers
    # An existing thread may reenter even if a writer is waiting.
    if s.readers[0] == 1:
        yield "R0 reenter", replace(s, readers=setat(s.readers, 0, 2))
    if s.readers[0] == 2:
        yield "R0 release inner", replace(s, readers=setat(s.readers, 0, 3))
    if s.readers[0] == 3:
        yield "R0 release outer", replace(s, readers=setat(s.readers, 0, 4),
                                           snapshots=setat(s.snapshots, 0, -1))
    if s.readers[1] == 1:
        yield "R1 release", replace(s, readers=setat(s.readers, 1, 2),
                                     snapshots=setat(s.snapshots, 1, -1))
    if not owns and not waiting:
        for i, phase in enumerate(s.readers):
            if phase == 0:
                yield f"R{i} acquire", replace(s, readers=setat(s.readers, i, 1),
                                              snapshots=setat(s.snapshots, i, s.generation))
        if s.captured_generation < 0:
            yield "W2 capture approval baseline", replace(
                s, captured_generation=s.generation, captured_version=s.version
            )
    for i, phase in enumerate(s.writers):
        if phase == 0 and (i != 2 or s.captured_generation >= 0):
            yield f"W{i} queue", replace(s, writers=setat(s.writers, i, 1))
        elif phase == 1 and not owns and active_readers(s) == 0:
            yield f"W{i} enter exclusive", replace(s, writers=setat(s.writers, i, 2))
        elif phase == 2:
            decided = setat(s.writers, i, 3)
            accepted = (
                i != 2 or policy == "unguarded"
                or (policy == "version" and s.captured_version == s.version)
                or (policy == "generation" and s.captured_generation == s.generation)
            )
            if accepted:
                model, version = (("old", 2), ("anchor", 0), ("candidate", 3))[i]
                yield f"W{i} commit generation {s.generation}", replace(
                    s, writers=decided, model=model, version=version,
                    generation=s.generation + 1, history=s.history + (i,),
                    approval_generation=s.generation if i == 2 else s.approval_generation,
                    approval_result="committed" if i == 2 else s.approval_result,
                )
            else:
                yield "W2 reject outdated approval", replace(
                    s, writers=decided, approval_result="rejected"
                )
        elif phase == 3:
            yield f"W{i} release", replace(s, writers=setat(s.writers, i, 4))


def manager_check(s: ManagerState) -> tuple[str, ...]:
    problems = []
    if sum(phase in (2, 3) for phase in s.writers) > 1:
        problems.append("multiple_writer_owners")
    if writer_owned(s) and active_readers(s):
        problems.append("reader_writer_overlap")
    if any(snapshot != -1 and snapshot != s.generation for snapshot in s.snapshots):
        problems.append("reader_snapshot_changed")
    if s.generation != len(s.history) or len(set(s.history)) != len(s.history):
        problems.append("generation_not_success_count")
    expected = (("old", 2), ("anchor", 0), ("candidate", 3))[s.history[-1]] if s.history else ("old", 2)
    if (s.model, s.version) != expected:
        problems.append("pointer_not_last_commit")
    if s.approval_result == "committed" and s.approval_generation != s.captured_generation:
        problems.append("obsolete_approval_committed")
    if s.approval_result == "rejected" and 2 in s.history:
        problems.append("rejected_approval_changed_history")
    return tuple(problems)


def manager_terminal(s: ManagerState) -> bool:
    return s.readers == (4, 2) and s.writers == (4, 4, 4)


# ---------------------------------------------------------------------------
# 2. Gateway model/cache transition admission. Two query workers and two
# publishers, each may acquire the non-FIFO transition lock when available.
# Existing query workers release readers without reacquiring this lock.
# Model update and cache invalidation are separate phases under that lock.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GatewayState:
    queries: tuple[int, int] = (0, 0)  # pending/active/done
    reads: tuple[tuple[int, int] | None, tuple[int, int] | None] = (None, None)
    publishers: tuple[int, int] = (0, 0)  # pending/wait/changed/invalidated/done
    generation: int = 0
    cache_generation: int = 0


def gateway_edges(s: GatewayState, serialize: bool):
    lock_owner = next((i for i, phase in enumerate(s.publishers) if phase in (1, 2, 3)), None)
    for i, phase in enumerate(s.queries):
        if phase == 0 and (lock_owner is None or not serialize):
            yield f"Q{i} admit", replace(
                s, queries=setat(s.queries, i, 1),
                reads=setat(s.reads, i, (s.generation, s.cache_generation)),
            )
        elif phase == 1:
            yield f"Q{i} worker exits", replace(s, queries=setat(s.queries, i, 2))
    for i, phase in enumerate(s.publishers):
        if phase == 0 and lock_owner is None:
            yield f"P{i} take transition lock", replace(s, publishers=setat(s.publishers, i, 1))
        elif phase == 1 and 1 not in s.queries:
            yield f"P{i} update serving generation", replace(
                s, publishers=setat(s.publishers, i, 2), generation=s.generation + 1
            )
        elif phase == 2:
            yield f"P{i} invalidate cache", replace(
                s, publishers=setat(s.publishers, i, 3), cache_generation=s.generation
            )
        elif phase == 3:
            yield f"P{i} release transition lock", replace(s, publishers=setat(s.publishers, i, 4))


def gateway_check(s: GatewayState) -> tuple[str, ...]:
    problems = []
    if any(read is not None and read[0] != read[1] for read in s.reads):
        problems.append("mixed_model_cache_generation")
    if sum(phase in (1, 2, 3) for phase in s.publishers) > 1:
        problems.append("multiple_transition_lock_owners")
    return tuple(problems)


def gateway_terminal(s: GatewayState) -> bool:
    return s.queries == (2, 2) and s.publishers == (4, 4)


# ---------------------------------------------------------------------------
# 3. Single-instance persistent deployment transaction.
# Two callers each execute two ordered operations (four total). A transaction
# stages a private copy, performs file-write and replacement, then publishes
# memory. The model admits either write/replace success or an IOException.
# The transient post-rename/pre-publish state is allowed while lock is held.
# No process crash, fsync/power-loss semantics, external file mutation, or
# independent RollbackOrchestrator instance is in this state machine.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Deployment:
    anchor: str = "A"
    active: str = "A"
    history: tuple[int, ...] = ()


def stage(d: Deployment, op: int) -> Deployment:
    # Caller 0: promote then rollback; caller 1: register anchor then promote.
    anchor, active = d.anchor, d.active
    if op == 0:
        active = "C"
    elif op == 1:
        active = anchor
    elif op == 2:
        anchor = "B"
    elif op == 3:
        active = "D"
    return Deployment(anchor, active, d.history + (op,))


@dataclass(frozen=True)
class PersistentState:
    memory: Deployment = Deployment()
    disk: Deployment = Deployment()
    finished: tuple[int, int] = (0, 0)
    owner: int = -1
    phase: str = "idle"
    proposed: Deployment | None = None
    successful: tuple[int, ...] = ()
    failed: tuple[int, ...] = ()


def persistent_edges(s: PersistentState, stage_before_publish: bool):
    if s.owner == -1:
        for caller, index in enumerate(s.finished):
            if index < 2:
                op = caller * 2 + index
                proposed = stage(s.memory, op)
                yield f"T{op} begin", replace(s, owner=caller, phase="staged", proposed=proposed,
                                               memory=s.memory if stage_before_publish else proposed)
        return
    caller = s.owner
    op = caller * 2 + s.finished[caller]

    def abort(label: str):
        return label, replace(s, owner=-1, phase="idle", proposed=None,
                              finished=setat(s.finished, caller, s.finished[caller] + 1),
                              failed=s.failed + (op,))

    if s.phase == "staged":
        yield abort(f"T{op} write IOException")
        yield f"T{op} write complete", replace(s, phase="written")
    elif s.phase == "written":
        yield abort(f"T{op} replace IOException")
        yield f"T{op} rename commit", replace(s, phase="renamed", disk=s.proposed)
    elif s.phase == "renamed":
        yield f"T{op} publish and return", replace(
            s, owner=-1, phase="idle", memory=s.proposed, proposed=None,
            finished=setat(s.finished, caller, s.finished[caller] + 1),
            successful=s.successful + (op,),
        )


def persistent_check(s: PersistentState) -> tuple[str, ...]:
    problems = []
    # Public operation boundary, not every instruction between rename and publish.
    if s.owner == -1 and s.memory != s.disk:
        problems.append("returned_memory_disk_divergence")
    expected = Deployment()
    for op in s.successful:
        expected = stage(expected, op)
    if s.owner == -1 and (s.memory != expected or s.disk != expected):
        problems.append("returned_history_not_successful_ops")
    if len(set(s.successful + s.failed)) != sum(s.finished):
        problems.append("operation_accounting")
    return tuple(problems)


def persistent_terminal(s: PersistentState) -> bool:
    return s.finished == (2, 2) and s.owner == -1


def run_models() -> dict:
    models = {}
    for policy in ("unguarded", "version", "generation"):
        models["manager_" + policy] = explore(
            ManagerState(), lambda s: manager_edges(s, policy), manager_check, manager_terminal
        )
    for serialize in (False, True):
        models[f"gateway_serialize_{serialize}"] = explore(
            GatewayState(), lambda s: gateway_edges(s, serialize), gateway_check, gateway_terminal
        )
    for stage_before_publish in (False, True):
        models[f"persist_stage_{stage_before_publish}"] = explore(
            PersistentState(), lambda s: persistent_edges(s, stage_before_publish),
            persistent_check, persistent_terminal,
        )
    # Negative controls ensure the safety invariants discriminate previously
    # reproduced failure classes, rather than succeeding vacuously.
    assert models["manager_unguarded"]["violations"].get("obsolete_approval_committed", 0) > 0
    assert models["manager_version"]["violations"].get("obsolete_approval_committed", 0) > 0
    assert models["gateway_serialize_False"]["violations"].get("mixed_model_cache_generation", 0) > 0
    assert models["persist_stage_False"]["violations"].get("returned_memory_disk_divergence", 0) > 0
    for key in ("manager_generation", "gateway_serialize_True", "persist_stage_True"):
        assert not models[key]["violations"], (key, models[key])
        assert models[key]["terminal_states"] > 0, key
    return models


if __name__ == "__main__":
    import json
    print(json.dumps(run_models(), indent=2, sort_keys=True))
