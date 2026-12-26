"""Bounded protocol checks and deterministic correspondence tests.

No external services are used. The model explores abstract schedules; the
remaining tests exercise the actual manager or deployment object on synthetic
inputs. This is finite validation, not an unbounded thread scheduling proof.
"""
from __future__ import annotations

import itertools
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from apps.serving_manager import ModelServingManager, StaleModelApprovalError
from evaluation.rollback_orchestrator import RollbackOrchestrator
from experiments.scanvik_audit.lifecycle_protocol_models import run_models


class TestLifecycleProtocolProperties(unittest.TestCase):
    def test_finite_model_safety_and_negative_controls(self):
        models = run_models()
        for name in ("manager_generation", "gateway_serialize_True", "persist_stage_True"):
            self.assertFalse(models[name]["violations"], name)
            self.assertGreater(models[name]["states"], 100, name)
            self.assertGreater(models[name]["terminal_states"], 0, name)

    def test_generation_cas_against_sequence_oracle(self):
        # The oracle tracks only committed changes, not public model/version.
        # Include same-version promotion, rollback, repeated stale approval and
        # fresh snapshot. Exhaust all operation strings of length 5 (3125).
        operations = ("capture", "same_version", "other_version", "rollback", "approve")
        attempts = successful_approvals = rejected_approvals = 0
        for trace in itertools.product(operations, repeat=5):
            manager = ModelServingManager("old", "anchor", model_version=2)
            model, version, generation = "old", 2, 0
            token = manager.get_generation_snapshot()[1]
            promotions = rollbacks = 0
            for op in trace:
                attempts += 1
                if op == "capture":
                    actual_model, token = manager.get_generation_snapshot()
                    self.assertEqual((actual_model, token), (model, generation), trace)
                elif op == "same_version":
                    manager.promote_candidate("old", new_version=2)
                    model, version = "old", 2
                    generation += 1
                    promotions += 1
                elif op == "other_version":
                    manager.promote_candidate("other", new_version=3)
                    model, version = "other", 3
                    generation += 1
                    promotions += 1
                elif op == "rollback":
                    manager.rollback_to_anchor()
                    model, version = "anchor", 0
                    generation += 1
                    rollbacks += 1
                elif token == generation:
                    manager.promote_candidate("candidate", new_version=4, expected_generation=token)
                    model, version = "candidate", 4
                    generation += 1
                    promotions += 1
                    successful_approvals += 1
                else:
                    with self.assertRaises(StaleModelApprovalError, msg=str(trace)):
                        manager.promote_candidate("candidate", new_version=4, expected_generation=token)
                    rejected_approvals += 1
                self.assertEqual(manager.get_generation_snapshot(), (model, generation), trace)
                self.assertEqual(manager.model_version, version, trace)
                stats = manager.get_stats()
                self.assertEqual((stats["total_promotions"], stats["total_rollbacks"]),
                                 (promotions, rollbacks), trace)
        self.assertEqual(attempts, 5 ** 6)
        self.assertGreater(successful_approvals, 0)
        self.assertGreater(rejected_approvals, 0)
        print(f"generation: traces={5**5}, operations={attempts}, "
              f"valid_approvals={successful_approvals}, stale_rejections={rejected_approvals}")

    def test_reader_reentry_two_waiting_writers_then_independent_reader(self):
        manager = ModelServingManager("old", "anchor", model_version=2)
        outer_entered = threading.Event()
        allow_nested = threading.Event()
        nested_done = threading.Event()
        release_outer = threading.Event()
        late_attempted = threading.Event()
        late_acquired = threading.Event()
        errors = []
        observations = {}

        def safe(fn):
            try:
                fn()
            except BaseException as exc:
                errors.append(exc)

        def outer_reader():
            with manager.read_context() as outer:
                outer_entered.set()
                if not allow_nested.wait(4):
                    raise TimeoutError("nested reader release")
                with manager.read_context() as inner:
                    observations["reentrant"] = (outer, inner, manager.get_stats()["active_readers"])
                nested_done.set()
                if not release_outer.wait(4):
                    raise TimeoutError("outer reader release")

        def independent_reader():
            late_attempted.set()
            with manager.read_context() as model:
                observations["independent"] = (model, manager.get_generation_snapshot()[1])
                late_acquired.set()

        def new_thread(fn):
            thread = threading.Thread(target=lambda: safe(fn), daemon=True)
            thread.start()
            return thread

        threads = [new_thread(outer_reader)]
        try:
            self.assertTrue(outer_entered.wait(2))
            threads.append(new_thread(lambda: manager.promote_candidate("new", new_version=3)))
            threads.append(new_thread(manager.rollback_to_anchor))
            deadline = time.monotonic() + 2
            while manager.get_stats()["waiting_writers"] != 2 and time.monotonic() < deadline:
                time.sleep(0.001)
            self.assertEqual(manager.get_stats()["waiting_writers"], 2)
            threads.append(new_thread(independent_reader))
            self.assertTrue(late_attempted.wait(2))
            allow_nested.set()
            self.assertTrue(nested_done.wait(2), "Reentrant reader must not block on waiting writers")
            self.assertEqual(observations["reentrant"], ("old", "old", 2))
            self.assertFalse(late_acquired.is_set(), "Independent reader overtook queued writers")
        finally:
            allow_nested.set()
            release_outer.set()
            for thread in threads:
                thread.join(timeout=4)
        self.assertFalse(any(thread.is_alive() for thread in threads), "Worker failed to finish")
        self.assertFalse(errors, errors)
        self.assertEqual(observations["independent"], manager.get_generation_snapshot())
        self.assertEqual(observations["independent"][1], 2)
        self.assertEqual(manager.get_stats()["active_readers"], 0)
        self.assertEqual(manager.get_stats()["waiting_writers"], 0)

    def test_persistence_interleavings_with_each_failure_prefix(self):
        # Every serial linearization of two callers, preserving each caller's
        # own operation order. For each schedule, exhaust success, open/write
        # rejection and atomic replacement rejection for each of four ops.
        schedules = [
            order for order in itertools.permutations(range(4))
            if order.index(0) < order.index(1) and order.index(2) < order.index(3)
        ]
        outcomes = ("success", "write_error", "replace_error")
        attempted = successes = failures = 0
        for schedule in schedules:
            for result_trace in itertools.product(outcomes, repeat=4):
                with tempfile.TemporaryDirectory() as tmp:
                    deployment = RollbackOrchestrator(tmp)
                    deployment.register_golden_anchor("A", "A.bin")
                    anchor, active = "A", "A"
                    expected_actions = ["REGISTER_ANCHOR"]
                    ops = (
                        lambda: deployment.promote_candidate("C", "C.bin"),
                        deployment.rollback_to_anchor,
                        lambda: deployment.register_golden_anchor("B", "B.bin"),
                        lambda: deployment.promote_candidate("D", "D.bin"),
                    )
                    state_file = Path(tmp) / deployment.STATE_FILENAME
                    for index, (op, result) in enumerate(zip(schedule, result_trace)):
                        attempted += 1
                        before = deployment.state.to_dict()
                        label = f"{schedule} {result_trace} step={index}"
                        if result == "success":
                            ops[op]()
                            successes += 1
                            if op == 0:
                                active = "C"
                                expected_actions.append("PROMOTED")
                            elif op == 1:
                                active = anchor
                                expected_actions.append("ROLLED_BACK")
                            elif op == 2:
                                anchor = "B"
                                expected_actions.append("REGISTER_ANCHOR")
                            else:
                                active = "D"
                                expected_actions.append("PROMOTED")
                        else:
                            failures += 1
                            # No real disk failure; deterministic injection at
                            # the specified pre-publication I/O boundary.
                            failing = (
                                patch("evaluation.rollback_orchestrator.open",
                                      create=True, side_effect=OSError("synthetic write rejection"))
                                if result == "write_error"
                                else patch("evaluation.rollback_orchestrator.os.replace",
                                           side_effect=OSError("synthetic replace rejection"))
                            )
                            with failing, self.assertRaises(OSError, msg=label):
                                ops[op]()
                            self.assertEqual(deployment.state.to_dict(), before, label)
                        snapshot = deployment.state.to_dict()
                        self.assertEqual(snapshot, json.loads(state_file.read_text()), label)
                        self.assertEqual((snapshot["golden_anchor_id"], snapshot["active_model_id"]),
                                         (anchor, active), label)
                        self.assertEqual([entry["action"] for entry in snapshot["history"]],
                                         expected_actions, label)
                        self.assertEqual(snapshot["golden_anchor_checkpoint_path"], f"{anchor}.bin", label)
                        self.assertEqual(snapshot["active_checkpoint_path"], f"{active}.bin", label)
        self.assertEqual(len(schedules), 6)
        self.assertEqual(attempted, 6 * (3 ** 4) * 4)
        self.assertEqual(successes + failures, attempted)
        print(f"persistence: schedules={len(schedules)}, traces={len(schedules)*3**4}, "
              f"operations={attempted}, committed={successes}, aborted={failures}")

    def test_concurrent_persistence_serializes_publish_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            deployment = RollbackOrchestrator(tmp)
            deployment.register_golden_anchor("A", "A.bin")
            original = deployment.state.to_dict()
            replace_entered = threading.Event()
            release_replace = threading.Event()
            second_attempting = threading.Event()
            second_done = threading.Event()
            errors = []
            real_replace = os.replace
            state_file = Path(tmp) / deployment.STATE_FILENAME

            def controlled_replace(src, dst):
                if not replace_entered.is_set():
                    replace_entered.set()
                    if not release_replace.wait(4):
                        raise TimeoutError("test failed to release persistence")
                return real_replace(src, dst)

            def safely(fn):
                try:
                    fn()
                except BaseException as exc:
                    errors.append(exc)

            def second_operation():
                second_attempting.set()
                try:
                    deployment.rollback_to_anchor()
                finally:
                    second_done.set()

            first = threading.Thread(target=lambda: safely(
                lambda: deployment.promote_candidate("C", "C.bin")), daemon=True)
            second = threading.Thread(target=lambda: safely(second_operation), daemon=True)
            with patch("evaluation.rollback_orchestrator.os.replace", side_effect=controlled_replace):
                first.start()
                try:
                    self.assertTrue(replace_entered.wait(2))
                    self.assertEqual(deployment.state.to_dict(), original)
                    self.assertEqual(json.loads(state_file.read_text()), original)
                    second.start()
                    self.assertTrue(second_attempting.wait(2))
                    self.assertFalse(second_done.is_set())
                finally:
                    release_replace.set()
                    first.join(timeout=4)
                    if second.ident is not None:
                        second.join(timeout=4)
            self.assertFalse(first.is_alive() or second.is_alive())
            self.assertFalse(errors, errors)
            snapshot = deployment.state.to_dict()
            self.assertEqual(snapshot, json.loads(state_file.read_text()))
            self.assertEqual(snapshot["active_model_id"], "A")
            self.assertEqual([entry["action"] for entry in snapshot["history"]],
                             ["REGISTER_ANCHOR", "PROMOTED", "ROLLED_BACK"])


if __name__ == "__main__":
    unittest.main()
