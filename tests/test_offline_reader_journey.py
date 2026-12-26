"""Offline reader journey through the public ASGI endpoints; no external model or fetch."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from apps.live_knowledge import LiveKnowledgeService
from apps.server import create_app
from core.config import settings
from core.schemas import ScrapedDocumentSchema
from ingestion.router import QueryIntent
from orchestration.loop_orchestrator import ContinualLearningOrchestrator


PAGES = {
    "observatory": (
        "The observatory opens its dome on Friday evenings. "
        "Visitors can borrow a telescope at the reception desk before joining the guided session. "
        "A volunteer explains how to read a star chart and find the brightest objects above the hill. "
        "The group returns to the building for a short talk after the sky has become too cloudy."
    ),
    "library": (
        "The library lends garden seeds in green envelopes. "
        "Readers can choose vegetables or flowers from a wooden cabinet beside the entrance. "
        "Each packet includes a handwritten note describing the best soil for the plant. "
        "In autumn, volunteers invite local gardeners to return a portion of their harvest so the collection can support another season."
    ),
}
OBS = "When does the observatory open its dome?"
LIB = "How does the library package garden seeds?"


def make_reader(root, pages):
    orch = ContinualLearningOrchestrator(active_model=settings.DEFAULT_MODEL)
    service = LiveKnowledgeService(
        orch.retriever, corpus_path=root / "corpus.jsonl", provenance_path=root / "provenance.jsonl"
    )
    docs = [
        ScrapedDocumentSchema(url="https://example.test/" + key, raw_html=body, clean_markdown=body)
        for key, body in pages.items()
    ]
    service.router.route_and_fetch = AsyncMock(return_value=(QueryIntent.ACADEMIC_RESEARCH, docs))
    return TestClient(create_app(orchestrator=orch, live_knowledge=service))


def echoed_evidence(url, *, json, timeout):
    # Deterministic substitute ONLY at the external model call. The actual prompt
    # is assembled by the gateway; the retrieval result is not injected here.
    prompt = json["messages"][1]["content"]
    first_body = prompt.split("Evidence:\n[1] Source: ", 1)[1].split("\n", 1)[1]
    answer = first_body.split(". ", 1)[0].rstrip(".") + " [1]."
    return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"message": {"content": answer}})


def query(client, question, key, fact):
    r = client.post("/query", json={"query": question, "top_k": 1})
    assert r.status_code == 200, r.text
    payload = r.json()
    assert len(payload["evidence"]) == 1
    assert payload["evidence"][0]["url"] == "https://example.test/" + key
    assert fact in payload["response"] and "[1]" in payload["response"]
    assert payload["learning_job_id"] is None
    return payload


def test_reader_cold_repeat_then_restart(tmp_path):
    with patch("apps.server.httpx.post", side_effect=echoed_evidence) as model:
        with make_reader(tmp_path, PAGES) as client:
            health = client.get("/health")
            assert health.status_code == 200 and health.json()["status"] == "healthy"
            cold = query(client, OBS, "observatory", "Friday evenings")
            assert cold["research"]["indexed"] == 2 and cold["cached"] is False
            repeat = query(client, OBS, "observatory", "Friday evenings")
            assert repeat["research"]["indexed"] == 0 and repeat["cached"] is True
            assert cold["response"] == repeat["response"] and model.call_count == 1
            status = client.get("/status")
            assert status.status_code == 200 and status.json()["knowledge"]["web_count"] == 2

        saved = [json.loads(line) for line in (tmp_path / "corpus.jsonl").read_text().splitlines()]
        assert len(saved) == 2 and len({row["sha256_hash"] for row in saved}) == 2
        # New application objects, empty web fixture, same persistent corpus.
        with make_reader(tmp_path, {}) as restarted:
            other = query(restarted, LIB, "library", "green envelopes")
            assert other["cached"] is False and other["research"]["fetched"] == 0
            assert model.call_count == 2
            print(json.dumps({"health": health.json()["status"], "cold": cold["response"],
                              "indexed": cold["research"]["indexed"], "repeat_cached": repeat["cached"],
                              "repeat_indexed": repeat["research"]["indexed"], "persisted": len(saved),
                              "restart": other["response"], "restart_source": other["evidence"][0]["url"],
                              "restart_fetched": other["research"]["fetched"],
                              "model_stub_calls": model.call_count}, sort_keys=True))


def test_empty_library_does_not_invent_citation(tmp_path):
    with patch("apps.server.httpx.post", side_effect=echoed_evidence) as model:
        with make_reader(tmp_path, {}) as client:
            response = client.post("/query", json={"query": "What hours is the museum open?", "top_k": 1})
            assert response.status_code == 200, response.text
            answer = response.json()
            assert answer["evidence"] == [] and answer["research"]["indexed"] == 0
            assert answer["learning_job_id"] is None and model.call_count == 0
            assert "couldn't find source evidence" in answer["response"]
            assert "[1]" not in answer["response"]
            print(json.dumps({"empty_response": answer["response"], "empty_evidence": answer["evidence"],
                              "model_stub_calls": model.call_count}, sort_keys=True))
