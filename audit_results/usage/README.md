# Reader journey: an offline application-usage check

Two integration tests exercise ordinary requests through the actual FastAPI ASGI entry points. The same two tests passed on the original source at `51727ca` and the round 3 candidate at `7efc185` (candidate code unchanged by subsequent README updates). This is a compatibility result, **not a newly discovered defect**.

| User action | Expected | Observed |
|---|---|---|
| Open the app and ask when the observatory opens its dome | Healthy service; index the two fixture pages; return the correct fact and citation from the observatory source | HTTP 200; two pages indexed; “The observatory opens its dome on Friday evenings [1].” |
| Ask the same question again | Same answer; no duplicate documents; reuse cached response | Cache hit; zero newly indexed; no additional model call; two JSONL records, distinct IDs |
| Reconstruct the app over the saved corpus. With no new fetches, ask how the library packages seeds | Retrieve the other document from disk, not the prior answer; cite the correct source | “The library lends garden seeds in green envelopes [1].” Evidence URL matched the library page; zero documents fetched |
| Open an empty corpus and ask about museum hours | Admit lack of evidence without inventing a citation | Empty evidence and “I couldn't find source evidence to answer this query.” No model call |

**Real components:** in-process HTTP routing, request/response schemas, curation, indexing, hybrid retrieval, prompt construction, citation handling, response caching, status and persistent JSONL. **Replaced boundaries:** fixture web fetch and an extractive deterministic response at the Ollama transport; this tests neither a model's intelligence nor actual network transport. The restart creates new app/service instances, not a new OS process. No model training, live server, worker, GPU or third-party endpoint was exercised.

[Tests](../../tests/test_offline_reader_journey.py) · [Original output](baseline.log) · [Candidate seed 1](hashseed-1.log) · [Candidate seed 23](hashseed-23.log). Logs contain the emitted JSON and pytest summary, not the entire console output. The same two dependency warnings were present throughout. The second candidate run only varies Python's hash seed.

With test dependencies installed (Python 3.12, CPU PyTorch), from the repository root:

```sh
PYTHONPATH=. PYTHONHASHSEED=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 \
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 \
python audit_results/offline_pytest.py -p pytest_asyncio.plugin -p no:cacheprovider \
  -qs tests/test_offline_reader_journey.py
```

The original revision was run with the unchanged new test file and the same offline guard supplied from the candidate checkout. No production code was modified.
