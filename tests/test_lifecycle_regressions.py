"""Offline regression checks for the serving and deployment lifecycle."""
import asyncio
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx

from apps.server import create_app
from apps.serving_manager import ModelServingManager
from apps.learning_jobs import LearningJobManager
from evaluation.rollback_orchestrator import RollbackOrchestrator


class TestLifecycleRegressions(unittest.IsolatedAsyncioTestCase):
    async def test_rollback_does_not_block_event_loop_waiting_for_query(self):
        """A query can complete while rollback waits for its read context."""
        manager = ModelServingManager("candidate", "anchor", model_version=2)
        started = threading.Event()
        release_query = threading.Event()
        wait_entered = threading.Event()
        original_wait = manager._writers_ok.wait

        def bounded_wait(timeout=None):
            # Bound the baseline wait to keep this regression test from hanging.
            wait_entered.set()
            if not original_wait(timeout=2.0):
                raise TimeoutError("Rollback blocked while query completion needed the event loop")
            return True

        def process_query(**kwargs):
            started.set()
            if not release_query.wait(timeout=4):
                raise TimeoutError("Test failed to release query")
            return {"query": kwargs["query"], "response": kwargs["active_model"],
                    "cached": False, "similarity": 0.0, "evidence": [],
                    "model_version": 2}

        orchestrator = SimpleNamespace(
            active_model="candidate", anchor_model="anchor", model_version=2,
            candidate_model=None, semantic_cache=Mock(), process_query=process_query,
        )
        client_transport = httpx.ASGITransport(app=create_app(orchestrator=orchestrator,
                                                             serving_manager=manager))
        async def wait_event(event):
            deadline = asyncio.get_running_loop().time() + 3
            while not event.is_set():
                if asyncio.get_running_loop().time() >= deadline:
                    self.fail("Timed out waiting for controlled test phase")
                await asyncio.sleep(0.001)

        with patch.object(manager._writers_ok, "wait", side_effect=bounded_wait):
            async with httpx.AsyncClient(transport=client_transport, base_url="http://test") as client:
                query_task = asyncio.create_task(client.post("/query", json={"query":"example"}))
                try:
                    await wait_event(started)
                    rollback_task = asyncio.create_task(client.post("/models/rollback"))
                    await wait_event(wait_entered)
                    # This coroutine can only run promptly if the rollback wait
                    # is off the event loop.
                    release_query.set()
                    rollback_result = await rollback_task
                    query_result = await query_task
                finally:
                    release_query.set()
        self.assertEqual(query_result.status_code, 200, query_result.text)
        self.assertEqual(rollback_result.status_code, 200, rollback_result.text)
        self.assertEqual(query_result.json()["model_version"], 2)
        self.assertEqual(rollback_result.json()["model_version"], 0)
        self.assertEqual(manager.get_active_model(), "anchor")


    async def test_background_promotion_finishes_cache_transition_before_new_query(self):
        """A response tagged as candidate must not be a previously cached anchor response."""
        manager = ModelServingManager("anchor", "anchor")
        clear_started = threading.Event()
        clear_finish = threading.Event()
        query_entered = threading.Event()
        cache = {"answer": "anchor"}

        def clear():
            clear_started.set()
            if not clear_finish.wait(timeout=4):
                raise TimeoutError("Test failed to release cache transition")
            cache.clear()

        def process_query(**kwargs):
            query_entered.set()
            return {"query": kwargs["query"], "response": cache.get("answer", kwargs["active_model"]),
                    "cached": "answer" in cache, "similarity": 0.0, "evidence": [],
                    "model_version": 1}

        async def collect(query):
            return {"indexed": 0, "replay_stats": {"web_count": 5}}

        orchestrator = SimpleNamespace(
            active_model="anchor", anchor_model="anchor", model_version=1,
            candidate_model=None, semantic_cache=SimpleNamespace(clear=clear),
            process_query=process_query,
        )
        knowledge = SimpleNamespace(
            replay_buffer=SimpleNamespace(get_stats=lambda: {"web_count": 5}),
            collect_and_index=collect,
        )
        worker = SimpleNamespace(train_evaluate_and_package=lambda **kwargs:
                                 {"status": "APPROVED", "ollama_model": "candidate"})
        jobs = LearningJobManager()
        transport = httpx.ASGITransport(app=create_app(
            orchestrator=orchestrator, serving_manager=manager, live_knowledge=knowledge,
            training_worker=worker, learning_jobs=jobs))
        try:
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                queued = await client.post("/trigger_learning", json={"force": True})
                self.assertEqual(queued.status_code, 200)
                self.assertTrue(await asyncio.to_thread(clear_started.wait, 2))
                query_task = asyncio.create_task(client.post("/query", json={"query": "example"}))
                # Baseline admits this query during the incomplete transition.
                # Fixed gateway queues it until the clear finishes.
                await asyncio.to_thread(query_entered.wait, 0.5)
                clear_finish.set()
                response = await query_task
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["model_version"], 2)
                self.assertEqual(response.json()["response"], "candidate")
                self.assertFalse(response.json()["cached"])
        finally:
            clear_finish.set()
            jobs._executor.shutdown(wait=True)


class TestPersistentLifecycle(unittest.TestCase):
    def test_failed_persistence_does_not_publish_uncommitted_state(self):
        """A failed file replacement must leave both snapshots unchanged."""
        with tempfile.TemporaryDirectory() as tmp:
            manager = RollbackOrchestrator(tmp)
            manager.register_golden_anchor("anchor", "anchor.bin")
            original = manager.state.to_dict()
            state_file = Path(tmp) / manager.STATE_FILENAME
            with patch("evaluation.rollback_orchestrator.os.replace",
                       side_effect=OSError("synthetic persistence failure")):
                with self.assertRaises(OSError):
                    manager.promote_candidate("candidate", "candidate.bin")
            self.assertEqual(manager.state.to_dict(), original)
            self.assertEqual(json.loads(state_file.read_text()), original)
            manager.promote_candidate("candidate", "candidate.bin")
            self.assertEqual(manager.state.active_model_id, "candidate")
            self.assertEqual(json.loads(state_file.read_text()), manager.state.to_dict())

    def test_submission_failure_does_not_leave_a_phantom_active_job(self):
        jobs = LearningJobManager()
        try:
            # Simulate a transient executor rejection before a task is queued.
            with patch.object(jobs._executor, "submit", side_effect=RuntimeError("synthetic executor rejection")):
                with self.assertRaises(RuntimeError):
                    jobs.submit(lambda: {"status": "BLOCKED"}, lambda _: 2)
            self.assertIsNone(jobs.active_job_id())
            job_id, created = jobs.submit(lambda: {"status": "BLOCKED"}, lambda _: 2)
            self.assertTrue(created)
            jobs._future.result(timeout=2)
            self.assertEqual(jobs.get(job_id)["status"], "BLOCKED")
        finally:
            jobs._executor.shutdown(wait=True)


if __name__ == "__main__":
    unittest.main()
