"""Reference parity for lexical entailment, deliberately independent of index code."""
from itertools import product
import random

from evaluation.citation_verifier import CitationVerifier, _matched_claim_tokens


def matches(a, b):
    return a == b or (min(len(a), len(b)) >= 4 and a[:4] == b[:4] and abs(len(a) - len(b)) <= 6)


def test_index_against_exhaustive_small_contexts():
    words = ["", "a", "ab", "abc", "abcd", "abcde", "abcd0", "xxxx",
             "abcd" + "z" * 6, "abcd" + "z" * 7, "abcd" + "z" * 13, "Áβ中x", "Áβ中xy"]
    for context in product(words, repeat=3):
        expected = {w for w in words if any(matches(w, c) for c in context)}
        assert _matched_claim_tokens(words + words, set(context)) == expected


def test_scores_and_decisions_match_scan_with_repetitions():
    class Scan(CitationVerifier):
        _tokens_match = staticmethod(matches)
    rng = random.Random(86305)
    words = ["a", "the", "do", "1", "123.4", "likes", "likely", "like1", "not", "hardly",
             "something", "someone", "someeeeeeee", "some", "abc", "abcd", "x.y", "x_y"]
    baseline, candidate = Scan(), CitationVerifier()
    for _ in range(600):
        claim = " ".join(rng.choices(words, k=rng.randrange(30)))
        context = " ".join(rng.choices(words, k=rng.randrange(24)))
        ref, ref_score = baseline.check_entailment(claim, context)
        got, got_score = candidate.check_entailment(claim, context)
        assert (ref, ref_score.hex()) == (got, got_score.hex())


def test_overridden_matcher_is_used_and_can_depend_on_calls():
    class Custom(CitationVerifier):
        calls = []
        def _tokens_match(self, a, b):
            self.calls.append((a, b))
            return len(self.calls) % 3 == 0
    v = Custom()
    decision, score = v.check_entailment("cat cat", "dog")
    assert v.calls == [("cat", "dog")] * 3
    assert not decision and score == 0.15
