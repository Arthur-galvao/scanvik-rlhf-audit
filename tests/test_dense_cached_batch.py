"""Public batch insertion must agree with ordinary per-record insertion."""
import numpy as np
import pytest
import torch

from retrieval import DenseEmbeddingIndex, RetrievalDocument


def index():
    return DenseEmbeddingIndex(dim=3, device=torch.device("cpu"))


def state(idx):
    # Include input-order ties, metadata, URL/rank/subscores, and exact float bits.
    return (idx.doc_ids.copy(), list(idx.documents.items()),
            idx.embedding_matrix.numpy().tobytes() if idx.embedding_matrix is not None else None,
            idx.search([1., 0., 0.], top_k=len(idx)))


def make(n):
    docs = [RetrievalDocument(str(i), str(i), {"i": i}, "u" + str(i)) for i in range(n)]
    raw = np.array([[-0., 0., 0.], [1., 0., 0.], [1.e-30, 1., 0.],
                    [1.e30, -1.e30, 1.], [-1., -1., 2.]], dtype=np.float32)
    return docs, raw[np.arange(n) % len(raw)]


@pytest.mark.parametrize("size", [0, 1, 31, 32, 65])
@pytest.mark.parametrize("existing", [False, True])
def test_normal_batch_preserves_rows_order_and_search(size, existing):
    a, b = index(), index()
    if existing:
        for idx in (a, b):
            idx.add_document(RetrievalDocument("old", "old"), [1., 0., 0.])
    docs, rows = make(size)
    rows = rows[:, ::-1]  # Include a noncontiguous matrix.
    a.add_documents(docs, rows)
    for doc, row in zip(docs, rows):
        b.add_document(doc, row)
    assert state(a) == state(b)


@pytest.mark.parametrize("bad", [0, 1, 25, 63])
def test_invalid_row_leaves_same_prefix(bad):
    a, b = index(), index()
    docs, rows = make(64)
    rows[bad, 1] = np.nan
    with pytest.raises(ValueError) as actual:
        a.add_documents(docs, rows)
    with pytest.raises(ValueError) as expected:
        for doc, row in zip(docs, rows):
            b.add_document(doc, row)
    assert str(actual.value) == str(expected.value)
    assert state(a) == state(b)


def test_replacements_and_duplicate_ids_preserve_reordering():
    a, b = index(), index()
    docs, rows = make(64)
    docs[40] = RetrievalDocument("0", "new")
    for idx in (a, b):
        idx.add_document(RetrievalDocument("17", "old"), [1., 0., 0.])
    a.add_documents(docs, rows)
    for doc, row in zip(docs, rows):
        b.add_document(doc, row)
    assert state(a) == state(b)


def test_add_document_override_and_embedder_see_committed_prefix():
    calls = []

    class Observed(DenseEmbeddingIndex):
        def add_document(self, *args, **kwargs):
            calls.append(len(self))
            return super().add_document(*args, **kwargs)

    docs, rows = make(40)
    observed = Observed(dim=3, device=torch.device("cpu"))
    observed.add_documents(docs, rows)
    assert calls == list(range(len(docs)))
    calls.clear()
    observed = index()
    def embedder(text):
        calls.append(len(observed))
        return rows[int(text)]
    observed.embedder = embedder
    observed.add_documents(docs)
    assert calls == list(range(len(docs)))


@pytest.mark.parametrize("method", ["add_document", "_to_unit_tensor"])
def test_class_level_hooks_see_commits_and_can_cancel(monkeypatch, method):
    observed = index()
    docs, rows = make(40)
    calls = []
    original = getattr(DenseEmbeddingIndex, method)

    def progress(self, *args, **kwargs):
        calls.append(len(self))
        if len(self) == 7:
            raise RuntimeError("cancelled")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(DenseEmbeddingIndex, method, progress)
    with pytest.raises(RuntimeError, match="cancelled"):
        observed.add_documents(docs, rows)
    assert calls == list(range(8))
    assert observed.doc_ids == [doc.doc_id for doc in docs[:7]]
    assert list(observed.documents.values()) == docs[:7]
    assert observed.embedding_matrix.shape == (7, 3)
