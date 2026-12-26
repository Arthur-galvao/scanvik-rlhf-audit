"""Finite BM25 conformance (normal one-token documents; not a speed claim)."""
from collections import Counter
from itertools import product
from math import log
from retrieval.bm25 import BM25Index
from retrieval.schemas import RetrievalDocument


def bounded(rows, k):
    acc = []
    for row in reversed(rows):
        j = next((j for j, other in enumerate(acc) if row[1] >= other[1]), len(acc))
        acc[j:j] = [row]
        del acc[k:]
    return [r[0] for r in acc]


def main():
    corpora = checks = 0
    for size in range(5):
        for texts in product(("alpha", "beta", "other"), repeat=size):
            docs = [RetrievalDocument(f"d{i}", text) for i, text in enumerate(texts)]
            index = BM25Index()
            index.add_documents(docs)
            totals = Counter(texts)
            corpora += 1
            for terms in ((), ("alpha",), ("beta",), ("alpha", "beta"),
                          ("beta", "alpha"), ("alpha", "alpha", "beta")):
                rows = []
                for term, freq in Counter(terms).items():
                    n = totals[term]
                    if not n:
                        continue
                    idf = log((size - n + 0.5) / (n + 0.5) + 1.0)
                    # tf=1 and length=avgdl=1 in this fixture; keep Python
                    # multiply-before-divide grouping for exact float equality.
                    score = freq * (idf * (2.5 / 2.5))
                    rows.extend((doc.doc_id, score) for doc in docs if doc.text == term)
                for k in range(size + 2):
                    actual = [(r.doc_id, r.score, r.rank) for r in index.search(" ".join(terms), k)]
                    ordered = sorted(rows, key=lambda row: row[1], reverse=True)[:k]
                    expect = [(i, s, j) for j, (i, s) in enumerate(ordered, 1)]
                    assert actual == expect, (actual, expect, texts, terms, k)
                    assert [row[0] for row in expect] == bounded(rows, k)
                    checks += 1
    print(f"BM25 normal-use fixtures: {corpora} corpora; {checks} query/limit comparisons passed")


if __name__ == "__main__":
    main()
