"""Offline mathematical and state-consistency contracts for retrieval."""
import unittest

import numpy as np
import torch

from retrieval import DenseEmbeddingIndex, HybridRetriever, RetrievalDocument


class TestDenseNumericalContracts(unittest.TestCase):
    def test_one_dimensional_embedding_representations_are_equivalent(self):
        for vector in ([2.0], np.array([2.0]), torch.tensor([2.0])):
            with self.subTest(type=type(vector)):
                idx = DenseEmbeddingIndex(dim=1, device=torch.device("cpu"))
                idx.add_document(RetrievalDocument("d", "document"), embedding=vector)
                scores = idx.search(vector, top_k=1)
                self.assertAlmostEqual(scores[0].score, 1.0, places=6)

    def test_cosine_is_invariant_to_finite_positive_scaling(self):
        base = [1.0, 2.0]
        for scale in (1e-30, 1.0, 1e30):
            with self.subTest(scale=scale):
                idx = DenseEmbeddingIndex(dim=2, device=torch.device("cpu"))
                idx.add_document(RetrievalDocument("d", "document"), embedding=[scale*x for x in base])
                self.assertAlmostEqual(idx.search(base)[0].score, 1.0, places=6)

    def test_cosine_matches_float64_reference_on_extreme_vectors(self):
        vectors = ([1e30, 1e30], [1e-30, 2e-30], [1.0, 3.0], [0.0, 0.0])
        query = np.array([2.0, 1.0], dtype=np.float64)
        idx = DenseEmbeddingIndex(dim=2, device=torch.device("cpu"))
        for i, vector in enumerate(vectors):
            idx.add_document(RetrievalDocument(str(i), "document"), embedding=vector)
        observed = {res.doc_id: res.score for res in idx.search(query, top_k=4)}
        for i, vector in enumerate(vectors):
            v = np.array(vector, dtype=np.float64)
            expected = 0.0 if not np.any(v) else np.dot(v/np.linalg.norm(v), query/np.linalg.norm(query))
            self.assertAlmostEqual(observed[str(i)], expected, places=6)


class TestRetrievalStateAndRanking(unittest.TestCase):
    def test_rejected_dense_replacement_preserves_existing_record(self):
        idx = DenseEmbeddingIndex(dim=2, device=torch.device("cpu"))
        idx.add_document(RetrievalDocument("d", "original"), embedding=[1.0, 0.0])
        with self.assertRaises(ValueError):
            idx.add_document(RetrievalDocument("d", "replaced"), embedding=[1.0, 2.0, 3.0])
        self.assertEqual(len(idx), 1)
        self.assertEqual(idx.search([1.0, 0.0])[0].text, "original")

    def test_rejected_hybrid_insert_preserves_index_consistency(self):
        retriever = HybridRetriever(dense_index=DenseEmbeddingIndex(dim=2, device=torch.device("cpu")))
        retriever.add_document(RetrievalDocument("d", "original"), embedding=[1.0, 0.0])
        with self.assertRaises(ValueError):
            retriever.add_document(RetrievalDocument("d", "replaced"), embedding=[1.0, 2.0, 3.0])
        self.assertEqual([len(retriever), len(retriever.bm25), len(retriever.dense)], [1, 1, 1])
        self.assertEqual(retriever.retrieve("original", query_embedding=[1.0, 0.0])[0].text, "original")

    def test_rrf_respects_explicit_zero_smoothing(self):
        retriever = HybridRetriever(dense_index=DenseEmbeddingIndex(dim=2, device=torch.device("cpu")))
        retriever.add_document(RetrievalDocument("d", "relevant"), embedding=[1.0, 0.0])
        score = retriever.retrieve("relevant", query_embedding=[1.0, 0.0], k_rrf=0)[0].score
        self.assertAlmostEqual(score, 2.0) # 1/(0+1) + 1/(0+1)

    def test_pure_lexical_blending_has_no_zero_weight_dense_candidates(self):
        retriever = HybridRetriever(dense_index=DenseEmbeddingIndex(dim=2, device=torch.device("cpu")))
        retriever.add_document(RetrievalDocument("d1", "cat"), embedding=[1.0, 0.0])
        retriever.add_document(RetrievalDocument("d2", "rock"), embedding=[0.0, 1.0])
        actual = retriever.retrieve("cat", query_embedding=[0.0, 1.0], fusion_mode="blend", alpha=1.0, top_k=2)
        self.assertEqual([r.doc_id for r in actual], [r.doc_id for r in retriever.bm25.search("cat", top_k=2)])
        self.assertEqual(retriever.retrieve("absent", query_embedding=[1.0, 0.0], fusion_mode="blend", alpha=1.0), [])
