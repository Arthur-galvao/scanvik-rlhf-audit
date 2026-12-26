"""Deterministic, generated properties; only synthetic CPU data.

The oracles use stdlib float64 (math.fsum) / exact Fractions rather than
the implementation's tensor normalization or fusion arithmetic. No extra
test dependency is needed.
"""
from fractions import Fraction
import math
import random
import unittest

import torch

from retrieval import DenseEmbeddingIndex, HybridRetriever, RetrievalDocument, SearchResult


def reference_cosine(a, b):
    aa = math.fsum(x*x for x in a)
    bb = math.fsum(x*x for x in b)
    return math.fsum(x*y for x, y in zip(a, b)) / math.sqrt(aa*bb) if aa and bb else 0.0


class TestDenseGeneratedProperties(unittest.TestCase):
    def test_scale_cosine_and_topk_with_float64_oracle(self):
        rng = random.Random(51727)
        # Integer vectors scaled by powers of two are represented exactly
        # in the finite, normal float32 domain used here.
        tol = 3e-6
        for trial in range(180):
            dim = rng.choice([1, 2, 3, 5, 8, 16, 32])
            count = rng.randint(1, 10)
            query = [rng.randint(-6, 6) for _ in range(dim)]
            if trial % 9 == 0:
                query = [0] * dim
            vectors = [[rng.randint(-6, 6) for _ in range(dim)] for _ in range(count)]
            if trial % 3 == 0:
                vectors[0] = [0] * dim
            if count > 1 and trial % 4 == 0:
                vectors[-1] = vectors[0].copy()
            scale = lambda v, e: [math.ldexp(x, e) for x in v]
            index = DenseEmbeddingIndex(dim=dim, device=torch.device("cpu"))
            oracle = {}
            for i, v in enumerate(vectors):
                name = str(i)
                exponent = rng.choice([-90, -45, 0, 45, 90])
                index.add_document(RetrievalDocument(name, f"item {i}"), embedding=scale(v, exponent))
                oracle[name] = reference_cosine(v, query)
            exponent = rng.choice([-90, -45, 0, 45, 90])
            query_scaled = scale(query, exponent)
            top_k = rng.randint(0, count + 3)
            with self.subTest(trial=trial, count=count, dim=dim, top_k=top_k):
                complete = index.search(query_scaled, top_k=count)
                self.assertEqual(len(complete), count)
                self.assertEqual({r.doc_id for r in complete}, set(oracle))
                for hit in complete:
                    self.assertLessEqual(abs(hit.score-oracle[hit.doc_id]), tol)
                    self.assertGreaterEqual(hit.score, -1.0-tol)
                    self.assertLessEqual(hit.score, 1.0+tol)
                hits = index.search(query_scaled, top_k=top_k)
                self.assertEqual(len(hits), min(top_k, count))
                self.assertEqual([r.rank for r in hits], list(range(1, len(hits)+1)))
                self.assertEqual(hits, index.search(query_scaled, top_k=top_k))
                # Power-of-two scaling in the declared FP domain must yield
                # the same float32 directions and the same deterministic ordering
                # at fixed k. This does not assert a cross-device tie policy.
                self.assertEqual(hits, index.search(query, top_k=top_k))
                self.assertEqual([h.score for h in hits], sorted((h.score for h in hits), reverse=True))
                if hits:
                    omitted = set(oracle) - {h.doc_id for h in hits}
                    self.assertTrue(all(oracle[doc] <= oracle[hits[-1].doc_id]+2*tol for doc in omitted))


class FixtureIndex:
    """Fixed, ordered candidate scores fed into the real HybridRetriever."""
    def __init__(self, results):
        self.results = results

    def add_document(self, document, **kwargs):
        pass

    def search(self, query, top_k=10):
        return self.results[:top_k]


def normalized_reference(scores, doc):
    if doc not in scores:
        return Fraction(0)
    low, high = min(scores.values()), max(scores.values())
    return (scores[doc]-low)/(high-low) if high != low else Fraction(1)


def make_ranked_fixture(rng, docs, sparse):
    """Exact integer/1/8 scores, sorted independently before injection."""
    names = list(docs)
    rng.shuffle(names)
    names = names[:rng.randint(0, len(names))]
    score = {doc: Fraction(rng.randint(0, 10) if sparse else rng.randint(-8, 8), 1 if sparse else 8)
             for doc in names}
    order = sorted(names, key=score.__getitem__, reverse=True)
    results = [SearchResult(doc, float(score[doc]), docs[doc].text, rank=i+1)
               for i, doc in enumerate(order)]
    return results, score


class TestHybridGeneratedProperties(unittest.TestCase):
    def test_fraction_oracle_rrf_blending_and_weight_boundaries(self):
        rng = random.Random(633488428)
        tol = 2e-12
        for trial in range(240):
            docs = {str(i): RetrievalDocument(str(i), f"item {i}", metadata={"number": i}, url=f"https://example.invalid/item/{i}")
                    for i in range(rng.randint(1, 15))}
            sparse, sparse_scores = make_ranked_fixture(rng, docs, True)
            dense, dense_scores = make_ranked_fixture(rng, docs, False)
            w_s, w_d = [Fraction(rng.randint(0,16),4) for _ in range(2)]
            alpha = Fraction(rng.randint(0,8),8)
            default_k = rng.choice([0, 1, 60, 1000])
            explicit_k = rng.choice([None, 0, 1, 7, 60, 999])
            k = default_k if explicit_k is None else explicit_k
            top_k = rng.randint(0, len(docs)+3)
            r = HybridRetriever(bm25_index=FixtureIndex(sparse), dense_index=FixtureIndex(dense),
                                bm25_weight=float(w_s), dense_weight=float(w_d), k_rrf=default_k)
            r.add_documents(list(docs.values()))
            sparse_ranks = {hit.doc_id: hit.rank for hit in sparse}
            dense_ranks = {hit.doc_id: hit.rank for hit in dense}
            for mode in ("rrf", "blend"):
                if mode == "rrf":
                    eligible = set(sparse_ranks) | set(dense_ranks)
                    oracle = {doc: (w_s/(k+sparse_ranks[doc]) if doc in sparse_ranks else Fraction(0))+
                                   (w_d/(k+dense_ranks[doc]) if doc in dense_ranks else Fraction(0))
                              for doc in eligible}
                    upper = (w_s+w_d)/(k+1)
                else:
                    eligible = (set(sparse_scores) if alpha else set()) | (
                        set(dense_scores) if alpha != 1 else set())
                    oracle = {doc:alpha*normalized_reference(sparse_scores,doc)+
                                   (1-alpha)*normalized_reference(dense_scores,doc)
                              for doc in eligible}
                    upper = Fraction(1)
                with self.subTest(trial=trial, mode=mode, k=k, alpha=alpha, weights=(w_s,w_d), top_k=top_k):
                    kwargs = dict(top_k=top_k, fusion_mode=mode, k_rrf=explicit_k, alpha=float(alpha))
                    got = r.retrieve("synthetic", **kwargs)
                    self.assertEqual(len(got), min(top_k, len(eligible)))
                    self.assertEqual(len({hit.doc_id for hit in got}), len(got))
                    self.assertEqual([hit.rank for hit in got], list(range(1,len(got)+1)))
                    self.assertEqual(got, r.retrieve("synthetic", **kwargs))
                    self.assertEqual([hit.score for hit in got], sorted((hit.score for hit in got), reverse=True))
                    for hit in got:
                        self.assertIn(hit.doc_id, eligible)
                        self.assertLessEqual(abs(hit.score-float(oracle[hit.doc_id])), tol)
                        self.assertGreaterEqual(hit.score, -tol)
                        self.assertLessEqual(hit.score, float(upper)+tol)
                        self.assertEqual(hit.metadata, docs[hit.doc_id].metadata)
                        self.assertEqual(hit.url, docs[hit.doc_id].url)
                        self.assertEqual(hit.text, docs[hit.doc_id].text)
                        if mode == "blend":
                            self.assertEqual(set(hit.sub_scores), {"bm25_raw", "bm25_norm", "dense_raw", "dense_norm"})
                            self.assertAlmostEqual(hit.sub_scores["bm25_raw"], float(sparse_scores.get(hit.doc_id, 0)), places=12)
                            self.assertAlmostEqual(hit.sub_scores["dense_raw"], float(dense_scores.get(hit.doc_id, 0)), places=12)
                            self.assertAlmostEqual(hit.sub_scores["bm25_norm"], float(normalized_reference(sparse_scores,hit.doc_id)), places=12)
                            self.assertAlmostEqual(hit.sub_scores["dense_norm"], float(normalized_reference(dense_scores,hit.doc_id)), places=12)
                    if got:
                        omitted = eligible - {hit.doc_id for hit in got}
                        self.assertTrue(all(float(oracle[doc]-oracle[got[-1].doc_id]) <= 2*tol for doc in omitted))

    def test_exact_ties_keep_source_order(self):
        docs = [RetrievalDocument(doc,"item") for doc in ("b","a","c")]
        sparse = [SearchResult(doc.doc_id,1.0,doc.text,rank=i+1) for i,doc in enumerate(docs)]
        dense = [SearchResult(hit.doc_id, hit.score, hit.text, rank=i+1)
                 for i, hit in enumerate(reversed(sparse))]
        r = HybridRetriever(bm25_index=FixtureIndex(sparse),dense_index=FixtureIndex(dense),
                            bm25_weight=0.0,dense_weight=0.0)
        r.add_documents(docs)
        self.assertEqual([h.doc_id for h in r.retrieve("x", top_k=2, fusion_mode="blend")], ["b","a"])
        self.assertEqual([h.doc_id for h in r.retrieve("x", top_k=2, fusion_mode="rrf")], ["b","a"])
        self.assertEqual([h.doc_id for h in r.retrieve("x", top_k=2, fusion_mode="blend", alpha=0.0)], ["c","a"])


if __name__ == "__main__":
    unittest.main()
