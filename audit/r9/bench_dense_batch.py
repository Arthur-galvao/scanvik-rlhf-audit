"""Paired offline benchmark of the public cached-vector index API (CPU only)."""
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import time
import types

import numpy as np
import torch

from retrieval.dense import DenseEmbeddingIndex
from retrieval.schemas import RetrievalDocument

BASE = "4b99f02c363d731951a5d01d4ac641f072e94c7d"


def baseline():
    src = subprocess.check_output(["git", "show", BASE + ":retrieval/dense.py"])
    module = types.ModuleType("_pinned_r8_dense")
    exec(compile(src, "<pinned R8 dense.py>", "exec"), module.__dict__)
    return module.DenseEmbeddingIndex


def run(kind, docs, vectors, queries, repeats):
    ingest, searches = [], []
    for _ in range(repeats):
        idx = kind(dim=vectors.shape[1], device=torch.device("cpu"))
        t = time.perf_counter()
        idx.add_documents(docs, vectors)
        ingest.append(time.perf_counter() - t)
        t = time.perf_counter()
        response = [[(r.doc_id, r.score.hex(), r.rank) for r in idx.search(q, 10)] for q in queries]
        searches.append(time.perf_counter() - t)
    h = hashlib.sha256()
    if idx.embedding_matrix is not None:
        h.update(idx.embedding_matrix.numpy().tobytes())
    h.update(repr((idx.doc_ids, response)).encode())
    return statistics.median(ingest)*1000, statistics.median(searches)*1000, h.hexdigest()


def main(seed):
    torch.set_num_threads(1)
    before = baseline()
    print(json.dumps(dict(seed=seed, python=platform.python_version(), torch=torch.__version__,
                          numpy=np.__version__, base=BASE, torch_threads=torch.get_num_threads())))
    # Start both code paths once before times below.
    for kind in (before, DenseEmbeddingIndex):
        run(kind, [RetrievalDocument(str(i), "warm") for i in range(40)],
            np.ones((40, 128), np.float32), np.ones((1, 128), np.float32), 1)
    for size, repeats in ((0, 25), (8, 15), (256, 5), (4096, 3), (12000, 2)):
        rng = np.random.default_rng(seed)
        docs = [RetrievalDocument(str(i), f"Catalog entry {i}", {"catalog": i%50}) for i in range(size)]
        vectors = rng.standard_normal((size, 128), dtype=np.float32)
        queries = rng.standard_normal((12, 128), dtype=np.float32)
        order = [("base", before), ("candidate", DenseEmbeddingIndex)]
        if seed % 2:
            order.reverse()
        rows = {key:run(kind, docs, vectors, queries, repeats) for key, kind in order}
        assert rows["base"][2] == rows["candidate"][2]
        print(json.dumps(dict(n=size, repeats=repeats, queries=12, **rows)), flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]))
