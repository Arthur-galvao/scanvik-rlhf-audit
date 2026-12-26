"""Offline synthetic regression tests for orchestration contracts."""
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import torch

from orchestration.async_queue import TokenBucketRateLimiter
from orchestration.coalescer import RequestCoalescer
from orchestration.semantic_cache import SemanticCache
from orchestration.loop_orchestrator import ContinualLearningOrchestrator
from retrieval.schemas import SearchResult
from evaluation.statistical_gating import GateDecision


class LocalRetriever:
    def __init__(self, ids=("one", "two")):
        self.ids = list(ids)
    def __len__(self):
        return len(self.ids)
    def retrieve(self, query, top_k=3):
        return [SearchResult(doc_id=i, text=i, score=1.0) for i in self.ids[:top_k]]
    def add_documents(self, documents):
        self.ids.extend(doc.doc_id for doc in documents)


class LocalReplay:
    def __init__(self, samples=("anchor",)):
        self.samples = list(samples)
    def __len__(self):
        return len(self.samples)
    def sample_batch(self, batch_size):
        return self.samples[:batch_size]
    def add_web_sample(self, sample):
        self.samples.append(sample.text)
        return True


class GoodCitation:
    def verify_response(self, **kwargs):
        return SimpleNamespace(factual_sentences=0)


class Gate:
    def __init__(self, decision):
        self.decision = decision
    def evaluate_candidate(self, **kwargs):
        return SimpleNamespace(to_dict=lambda: {"gate_decision": self.decision.value})


class MutableModel:
    def __init__(self, value):
        self.value = value
    def generate(self, text):
        return self.value


def make_orch(**kwargs):
    defaults = dict(
        active_model="initial",
        anchor_model="anchor",
        retriever=LocalRetriever(),
        replay_buffer=LocalReplay(),
        citation_verifier=GoodCitation(),
        benchmark_suite=Gate(GateDecision.PROCEED_DEPLOY),
    )
    defaults.update(kwargs)
    return ContinualLearningOrchestrator(**defaults)


class TestOrchestrationAudit(unittest.TestCase):
    def test_empty_dependencies_preserved(self):
        cache = SemanticCache()
        retrieval = LocalRetriever(())
        replay = LocalReplay(())
        o = make_orch(semantic_cache=cache, retriever=retrieval, replay_buffer=replay)
        self.assertIs(o.semantic_cache, cache)
        self.assertIs(o.retriever, retrieval)
        self.assertIs(o.replay_buffer, replay)

    def test_top_k_is_respected_on_cache_hit(self):
        o = make_orch()
        fn = lambda q, docs, model: ",".join(d.doc_id for d in docs)
        self.assertEqual(len(o.process_query("same query", top_k=2, generator_fn=fn)["evidence"]), 2)
        self.assertEqual(len(o.process_query("same query", top_k=1, generator_fn=fn)["evidence"]), 1)

    def test_ingestion_invalidates_prior_response(self):
        o = make_orch(retriever=LocalRetriever(("old",)))
        fn = lambda q, docs, model: ",".join(d.doc_id for d in docs)
        o.process_query("query", top_k=2, generator_fn=fn)
        self.assertEqual(o.ingest_coalesced_knowledge(lambda qs: ["new valid document"], force_drain=True), 1)
        self.assertEqual(len(o.process_query("query", top_k=2, generator_fn=fn)["evidence"]), 2)

    def test_inflight_response_reports_snapshot_version(self):
        o = make_orch(active_model="current", anchor_model="anchor")
        o.model_version = 2
        entered, release = threading.Event(), threading.Event()
        result = []
        def generate(q, docs, model):
            entered.set()
            if not release.wait(3):
                raise TimeoutError("test wait")
            return model
        def run():
            result.append(o.process_query("query", generator_fn=generate))
        t = threading.Thread(target=run)
        t.start()
        try:
            self.assertTrue(entered.wait(3))
            o.rollback_to_anchor()
        finally:
            release.set()
            t.join(3)
        self.assertFalse(t.is_alive())
        self.assertEqual(result[0]["response"], "current")
        self.assertEqual(result[0]["model_version"], 2)

    def test_inflight_response_does_not_repopulate_after_rollback(self):
        o = make_orch(active_model="current", anchor_model="anchor")
        o.model_version = 2
        entered, release = threading.Event(), threading.Event()
        def generate(q, docs, model):
            entered.set()
            if not release.wait(3):
                raise TimeoutError("test wait")
            return model
        t = threading.Thread(target=lambda: o.process_query("query", generator_fn=generate))
        t.start()
        try:
            self.assertTrue(entered.wait(3))
            o.rollback_to_anchor()
        finally:
            release.set()
            t.join(3)
        self.assertFalse(t.is_alive())
        result = o.process_query("query", generator_fn=lambda q, docs, model: model)
        self.assertEqual(result["response"], "anchor")

    def test_private_candidate_rejection_does_not_mutate_active_model(self):
        model = MutableModel("original")
        o = make_orch(active_model=model, anchor_model=model,
                      benchmark_suite=Gate(GateDecision.BLOCK_RELEASE))
        def train(candidate, batch):
            candidate.value = "modified"
            return candidate
        r = o.execute_continual_learning_cycle(force=True, train_fn=train)
        self.assertEqual(r["status"], "REJECTED")
        self.assertIs(o.active_model, model)
        self.assertEqual(o.active_model.value, "original")
        self.assertEqual(o.anchor_model.value, "original")

    def test_arrivals_during_training_remain_pending(self):
        o = make_orch(active_model=MutableModel("original"))
        o.new_web_samples_since_train = 1
        def train(candidate, batch):
            o.coalescer.add_query("new query while training")
            self.assertEqual(o.ingest_coalesced_knowledge(lambda qs: ["new sample"], force_drain=True), 1)
            return candidate
        r = o.execute_continual_learning_cycle(force=True, train_fn=train)
        self.assertEqual(r["status"], "PROMOTED")
        self.assertEqual(o.new_web_samples_since_train, 1)

    def test_stale_training_cannot_undo_rollback(self):
        o = make_orch(active_model=MutableModel("current"), anchor_model=MutableModel("anchor"))
        o.model_version = 2
        def train(candidate, batch):
            o.rollback_to_anchor()
            return candidate
        r = o.execute_continual_learning_cycle(force=True, train_fn=train)
        self.assertNotEqual(r["status"], "PROMOTED")
        self.assertIs(o.active_model, o.anchor_model)
        self.assertEqual(o.model_version, 0)

    def test_answer_fallback_considers_multiline_plain_text(self):
        source = SearchResult(doc_id="d", score=1.0,
                              text="An introductory note.\nRibosomes synthesize proteins.")
        answer = ContinualLearningOrchestrator._extractive_fallback("What synthesizes proteins?", [source])
        self.assertEqual(answer, "Ribosomes synthesize proteins. [1]")

    def test_explicit_model_uses_distinct_cache_context(self):
        o = make_orch()
        fn = lambda q, docs, model: model
        o.process_query("query", active_model="model A", generator_fn=fn)
        result = o.process_query("query", active_model="model B", generator_fn=fn)
        self.assertEqual(result["response"], "model B")

    def test_concurrent_training_is_not_double_started(self):
        o = make_orch(active_model=MutableModel("original"))
        entered, release = threading.Event(), threading.Event()
        result = []
        def train(candidate, batch):
            entered.set()
            if not release.wait(3):
                raise TimeoutError("test wait")
            return candidate
        t = threading.Thread(target=lambda: result.append(o.execute_continual_learning_cycle(force=True, train_fn=train)))
        t.start()
        try:
            self.assertTrue(entered.wait(3))
            other = o.execute_continual_learning_cycle(force=True, train_fn=lambda candidate,batch: candidate)
            self.assertEqual(other["status"], "SKIPPED")
            self.assertEqual(other["reason"], "TRAINING_ALREADY_RUNNING")
        finally:
            release.set()
            t.join(3)
        self.assertFalse(t.is_alive())
        self.assertEqual(result[0]["status"], "PROMOTED")
        self.assertEqual(o.training_cycles_completed, 1)

    def test_cache_ttl_resists_wall_clock_rollback(self):
        cache = SemanticCache(ttl_seconds=1, embedder=lambda q: [1.0, 0.0])
        with patch("orchestration.semantic_cache.time.time", side_effect=[100.0, 90.0]), \
             patch("orchestration.semantic_cache.time.monotonic", side_effect=[100.0, 102.0]):
            cache.put("q", "response")
            self.assertIsNone(cache.lookup("q"))

    def test_cache_mutable_metadata_isolated(self):
        cache = SemanticCache(embedder=lambda q: [1.0, 0.0])
        metadata = {"docs": [{"id": "original"}]}
        cache.put("q", "response", metadata)
        metadata["docs"][0]["id"] = "changed"
        found = cache.lookup("q")
        self.assertEqual(found[2]["docs"][0]["id"], "original")
        found[2]["docs"][0]["id"] = "other change"
        self.assertEqual(cache.lookup("q")[2]["docs"][0]["id"], "original")

    def test_exact_key_replaced(self):
        cache = SemanticCache(embedder=lambda q: [1.0, 0.0])
        cache.put("q", "first")
        cache.put("q", "second")
        self.assertEqual(cache.lookup("q")[0], "second")

    def test_single_component_embedding(self):
        cache = SemanticCache(embedder=lambda q: torch.tensor([2.0]))
        cache.put("q", "answer")
        self.assertEqual(cache.lookup("q")[0], "answer")

    def test_zero_capacity_does_not_crash(self):
        cache = SemanticCache(max_entries=0, embedder=lambda q: [1.0, 0.0])
        cache.put("q", "response")
        self.assertEqual(len(cache), 0)

    def test_bucket_resists_wall_clock_rollback(self):
        with patch("orchestration.async_queue.time.time", side_effect=[100.0, 100.0, 90.0]), \
             patch("orchestration.async_queue.time.monotonic", side_effect=[100.0, 100.0, 100.0]):
            limiter = TokenBucketRateLimiter(rate_per_second=1, burst_limit=2)
            self.assertTrue(limiter.allow())
            self.assertTrue(limiter.allow())
            self.assertEqual(limiter.tokens, 0.0)

    def test_bucket_cannot_be_refilled_by_negative_cost(self):
        limiter = TokenBucketRateLimiter(rate_per_second=0, burst_limit=2)
        with self.assertRaises(ValueError):
            limiter.allow(-1.0)
        self.assertEqual(limiter.tokens, 2)

    def test_coalescer_resists_wall_clock_rollback(self):
        with patch("orchestration.coalescer.time.time", side_effect=[100.0, 90.0]), \
             patch("orchestration.coalescer.time.monotonic", side_effect=[100.0, 101.0]):
            c = RequestCoalescer(debounce_window_seconds=1)
            c.add_query("query")
            self.assertEqual(c.drain_coalesced_queries(), ["query"])

if __name__ == "__main__":
    unittest.main()
