"""A statistical approval must refer to the serving generation it replaces."""
import asyncio
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import httpx

from apps.server import create_app
from apps.serving_manager import ModelServingManager, StaleModelApprovalError
from apps.learning_jobs import LearningJobManager
from evaluation.benchmark_suite import GoldenBenchmarkSuite
from evaluation.statistical_gating import GateDecision, StatisticalReleaseGate


class TestReleaseGeneration(unittest.IsolatedAsyncioTestCase):
    async def test_promotion_rejects_approval_for_replaced_baseline(self):
        """A rollback during training changes the baseline; never apply obsolete approval."""
        suite=GoldenBenchmarkSuite.load_default_suite()
        gate=StatisticalReleaseGate(bootstrap_samples=500,random_seed=42,
                                    paired_delta_std=0.02,min_improvement_delta=0.02)
        scores={name:{case.case_id:value for case in suite.cases}
                for name,value in (("previous",3.8),("candidate",4.6),("anchor",4.8))}
        prior=gate.evaluate_gate(suite=suite,candidate_scores=scores["candidate"],
                                 baseline_scores=scores["previous"])
        current=gate.evaluate_gate(suite=suite,candidate_scores=scores["candidate"],
                                   baseline_scores=scores["anchor"])
        self.assertEqual(prior.decision,GateDecision.PROCEED_DEPLOY)
        self.assertNotEqual(current.decision,GateDecision.PROCEED_DEPLOY)

        started=threading.Event()
        release=threading.Event()
        seen=[]
        def train(*,baseline_model):
            seen.append(baseline_model)
            started.set()
            if not release.wait(4):
                raise TimeoutError("test worker was not released")
            report=gate.evaluate_gate(suite=suite,candidate_scores=scores["candidate"],
                                      baseline_scores=scores[baseline_model])
            if report.decision == GateDecision.PROCEED_DEPLOY:
                return {"status":"APPROVED","ollama_model":"candidate","baseline_model":baseline_model}
            return {"status":"BLOCKED","baseline_model":baseline_model}
        manager=ModelServingManager("previous","anchor",model_version=2)
        orch=SimpleNamespace(active_model="previous",anchor_model="anchor",
                             model_version=2,candidate_model=None,semantic_cache=Mock())
        knowledge=SimpleNamespace(replay_buffer=SimpleNamespace(get_stats=lambda:{"web_count":5}))
        worker=SimpleNamespace(train_evaluate_and_package=train)
        jobs=LearningJobManager()
        app=create_app(orchestrator=orch,serving_manager=manager,
                       live_knowledge=knowledge,training_worker=worker,learning_jobs=jobs)
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as client:
                queued=await client.post("/trigger_learning",json={"force":True})
                self.assertEqual(queued.status_code,200,queued.text)
                self.assertTrue(await asyncio.to_thread(started.wait,2))
                rolled=await client.post("/models/rollback")
                self.assertEqual(rolled.status_code,200,rolled.text)
                release.set()
                await asyncio.to_thread(jobs._future.result,2)
                receipt=await client.get("/learning/jobs/"+queued.json()["job_id"])
                self.assertEqual(receipt.status_code,200,receipt.text)
                self.assertEqual(seen,["previous"])
                self.assertEqual(manager.get_active_model(),"anchor")
                self.assertEqual(manager.model_version,0)
                self.assertEqual(receipt.json()["status"],"BLOCKED")
        finally:
            release.set()
            jobs._executor.shutdown(wait=True)


    def test_reused_version_does_not_reuse_approval_generation(self):
        manager = ModelServingManager("previous", "anchor", model_version=2)
        model, generation = manager.get_generation_snapshot()
        self.assertEqual(model, "previous")
        manager.rollback_to_anchor()
        manager.promote_candidate("previous", new_version=2)
        # Both model reference and public version match the old snapshot.
        # A generation token distinguishes the intervening transitions.
        with self.assertRaises(StaleModelApprovalError):
            manager.promote_candidate("stale", expected_generation=generation)
        self.assertEqual(manager.get_active_model(), "previous")
        self.assertEqual(manager.model_version, 2)
