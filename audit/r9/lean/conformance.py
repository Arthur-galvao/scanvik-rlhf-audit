"""Ordinary dense CPU batch vs expected validated prefix; run against repo on PYTHONPATH."""
from itertools import product
import platform
import numpy as np
import torch
from retrieval.dense import DenseEmbeddingIndex
from retrieval.schemas import RetrievalDocument

# Exactly representable one-hot, negative one-hot, and zero vectors: no
# assumption about approximate float equality, overflow, or transcendental math.
VECTORS = ([1., 0., 0.], [0., -1., 0.], [0., 0., 0.])

def document(pos):
    return RetrievalDocument(f"id-{pos}", f"text-{pos}", {"position": pos}, f"urn:test:{pos}")

def scenario(prior, choices, fail_at, kind, *, matrix=False):
    idx = DenseEmbeddingIndex(dim=3, device=torch.device("cpu"))
    old = [document(i) for i in range(prior)]
    for i, doc in enumerate(old):
        idx.add_document(doc, embedding=VECTORS[i % len(VECTORS)])
    docs = [document(i + prior) for i in range(len(choices))]
    emb = [VECTORS[j] for j in choices]
    if matrix:
        emb = np.asarray(emb, dtype=np.float32)
    if kind == "nonfinite":
        emb[fail_at, 0] = np.nan
    if kind == "shape":
        emb[fail_at] = [1., 0.]
    if kind == "missing":
        emb = emb[:fail_at]
    try:
        idx.add_documents(docs, emb)
    except (ValueError, IndexError) as exc:
        if type(exc) is not {"shape": ValueError, "missing": IndexError, "nonfinite": ValueError}.get(kind):
            raise
    else:
        if kind != "success":
            raise AssertionError(f"{kind} did not raise")
    expected = old + docs[:fail_at]
    if idx.doc_ids != [d.doc_id for d in expected] or list(idx.documents.values()) != expected:
        raise AssertionError((prior, choices, fail_at, kind, idx.doc_ids))
    vectors = [VECTORS[i % len(VECTORS)] for i in range(prior)] + [
        VECTORS[j] for j in choices[:fail_at]]
    if not vectors:
        if idx.embedding_matrix is not None:
            raise AssertionError("expected empty matrix convention")
    else:
        want = torch.tensor(vectors, dtype=torch.float32)
        got = idx.embedding_matrix
        if (got is None or got.dtype != want.dtype or got.shape != want.shape or
                not torch.equal(got.view(torch.int32), want.view(torch.int32))):
            raise AssertionError((choices, fail_at, kind, got, want))

def main():
    counts = dict(success=0, shape=0, missing=0)
    for prior in (0, 1, 2):
        for n in range(4):
            for choices in product(range(len(VECTORS)), repeat=n):
                scenario(prior, choices, n, "success")
                counts["success"] += 1
                for at in range(n):
                    for kind in ("shape", "missing"):
                        scenario(prior, choices, at, kind)
                        counts[kind] += 1
    print(f"Small-list scenarios passed: {sum(counts.values())}; {counts}")
    counts = dict(success=0, nonfinite=0)
    # Exercise the actual bulk-eligible format and threshold; also run against
    # the serial baseline. Failure at every position, beginning and end included.
    for prior in (0, 2):
        for n in (31, 32, 33, 64):
            choices = [i % len(VECTORS) for i in range(n)]
            scenario(prior, choices, n, "success", matrix=True)
            counts["success"] += 1
            for at in range(n):
                scenario(prior, choices, at, "nonfinite", matrix=True)
                counts["nonfinite"] += 1
    print(f"Python {platform.python_version()}, torch {torch.__version__}, NumPy {np.__version__}, CPU")
    print(f"Matrix scenarios passed: {sum(counts.values())}; {counts}")
    print("Compared visible ordered IDs, document payloads, all row bits and ordinary exceptions.")

if __name__ == "__main__":
    main()
