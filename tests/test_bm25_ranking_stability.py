"""Regression contract for BM25 result materialization, not the scoring formula."""
from retrieval.bm25 import BM25Index
from retrieval.schemas import RetrievalDocument


def test_tied_scores_keep_first_posting_encounter_order_and_metadata():
    idx = BM25Index()
    docs = [
        RetrievalDocument("gamma", "blue", {"mark": "G"}, "urn:g"),
        RetrievalDocument("zeta", "red", {"mark": "Z"}, "urn:z"),
        RetrievalDocument("alpha", "red", {"mark": "A"}, "urn:a"),
        RetrievalDocument("kappa", "blue", {"mark": "K"}, "urn:k"),
    ]
    idx.add_documents(docs)
    # Equal term/document frequencies and lengths give exactly equal scores.
    # The tie-break is query/posting encounter order, NOT corpus or lexical order.
    rs = idx.search("red blue", 3)
    assert [r.doc_id for r in rs] == ["zeta", "alpha", "gamma"]
    assert [r.rank for r in rs] == [1, 2, 3]
    assert len({r.score.hex() for r in rs}) == 1
    assert [(r.text, r.url, r.metadata["mark"]) for r in rs] == [
        ("red", "urn:z", "Z"), ("red", "urn:a", "A"), ("blue", "urn:g", "G")]
    assert all(r.sub_scores["bm25"].hex() == r.score.hex() for r in rs)
    rs[0].metadata["mark"] = "modified"
    assert docs[1].metadata == {"mark": "Z"}


def test_replacement_preserves_current_posting_order_and_slice_semantics():
    idx = BM25Index()
    idx.add_documents([RetrievalDocument(k, "term") for k in ("z", "y", "x")])
    idx.add_document(RetrievalDocument("z", "term"))
    for k, expected in ((-1, ["y", "x"]), (0, []), (1, ["y"]), (9, ["y", "x", "z"])):
        assert [r.doc_id for r in idx.search("term", k)] == expected
    assert idx.search("missing", 10) == []
