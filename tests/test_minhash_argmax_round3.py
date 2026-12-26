"""Exact-match-count and argmax equivalence of integer MinHash signatures."""
import itertools
import random
import unittest
from unittest.mock import patch

from curation.minhash_lsh import MinHashLSH


def reference_similarity(a, b):
    if not a or len(a) != len(b):
        return 0.0
    return sum(1 for x, y in zip(a, b) if x == y) / float(len(a))


def reference_argmax(index, query, threshold):
    candidates = index.query_candidates(query)
    if not candidates:
        return False, 0.0, None
    scored = [
        (reference_similarity(query, index.signatures[doc_id]), doc_id)
        for doc_id in candidates if doc_id in index.signatures
    ]
    best = max((score for score, _ in scored), default=0.0)
    best_id = min((doc_id for score, doc_id in scored if score == best),
                  default=None) if best else None
    return best >= threshold, best, best_id


class MinHashArgmaxRound3(unittest.TestCase):
    def test_similarity_exhaustive_binary_vectors(self):
        vectors = [list(bits) for n in range(6) for bits in itertools.product((0, 1), repeat=n)]
        for a, b in itertools.product(vectors, repeat=2):
            result = MinHashLSH.jaccard_similarity(a, b)
            self.assertEqual(result, reference_similarity(a, b), (a, b))
            self.assertIs(type(result), float)

    def test_similarity_large_integers(self):
        rng = random.Random(8133)
        for length in (1, 4, 32, 128, 256):
            for i in range(40):
                a = [rng.randrange(1 << 40, 1 << 61) for _ in range(length)]
                b = [int(str(x)) if rng.random() < .5 else rng.randrange(1 << 61) for x in a]
                self.assertEqual(MinHashLSH.jaccard_similarity(a, b), reference_similarity(a, b))

    def test_real_lsh_candidates_argmax_and_ties(self):
        for seed in range(20):
            rng = random.Random(seed)
            for length in (4, 8, 32, 128):
                index = MinHashLSH(num_perm=length, num_bands=length//2)
                query = [rng.randrange(1 << 40, 1 << 61) for _ in range(length)]
                for i in range(16):
                    prefix = min((i % length) + 1, length - 1) if seed % 2 else (i % length) + 1
                    signature = query[:prefix] + [rng.randrange(1 << 61) for _ in range(length-prefix)]
                    index.index(f"doc-{i:02d}", signature)
                # Reindex a doc and add equal-score exact signatures in reverse ID order.
                target = [rng.randrange(1 << 61) for _ in range(length)]
                index.index("doc-00", target)
                tied_signature = query if seed % 2 == 0 else query[:-1] + [query[-1] + 1]
                for name in ("z-tie", "a-tie"):
                    index.index(name, tied_signature)
                target[0] += 1
                self.assertNotEqual(index.signatures["doc-00"][0], target[0])
                self.assertEqual(index.size(), 18)
                self.assertTrue(all(len(bucket)==len(set(bucket)) for bucket in index.buckets.values()))
                for q in (query, index.signatures["doc-00"], [0]*length):
                    for threshold in (0.0, 0.5, 0.8, 1.0, 1.1):
                        self.assertEqual(index.is_duplicate(q, threshold), reference_argmax(index,q,threshold))

    def test_empty_candidates_stale_candidates_and_incompatible_lengths(self):
        index=MinHashLSH(num_perm=4,num_bands=2)
        self.assertEqual(index.is_duplicate([0,1,2,3],0), (False,0.0,None))
        index.signatures={"mismatch":[1,2], "zero":[4,5,6,7], "tie-z":[0,1,0,0], "tie-a":[0,1,0,0]}
        with patch.object(index,"query_candidates",return_value={"missing","mismatch","zero","tie-z","tie-a"}):
            for threshold in (0.,.5,.8,1.):
                self.assertEqual(index.is_duplicate([0,1,2,3],threshold), reference_argmax(index,[0,1,2,3],threshold))
            self.assertEqual(index.is_duplicate([0,1,2,3],.5),(True,.5,"tie-a"))


if __name__ == "__main__":
    unittest.main()
