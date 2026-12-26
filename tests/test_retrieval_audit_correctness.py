"""Offline regression tests for citation attribution and ingestion data contracts."""
from itertools import combinations, product
import unittest

from evaluation.citation_verifier import CitationVerifier
from ingestion.sources.duckduckgo import DuckDuckGoSource


class TestCitationAttribution(unittest.TestCase):
    def setUp(self):
        self.verifier = CitationVerifier()

    def test_sentence_spans_preserve_offsets_and_original_abbreviations(self):
        text = "Dr. Ada published results [1]. Subsequent evidence [2] confirmed them."
        spans = self.verifier.split_sentences_safely(text)
        self.assertEqual(len(spans), 2)
        for sentence, start, end in spans:
            self.assertEqual(sentence, text[start:end].strip())
        self.assertEqual(spans[0][0], "Dr. Ada published results [1].")
        claims = self.verifier.segment_claims(text)
        self.assertEqual([[c.normalized_indices for c in s.citations] for s in claims], [[["1"]], [["2"]]])

    def test_citation_not_shared_with_previous_sentence(self):
        text = "The result is stable. Data [2] remains valid."
        claims = self.verifier.segment_claims(text)
        self.assertEqual([len(c.citations) for c in claims], [0, 1])

    def test_markdown_links_are_single_reference_and_not_sentence_boundaries(self):
        text = "The measured value is 2.5 [Paper](https://example.org/report)."
        context = "The measured value is 2.5."
        tags = self.verifier.extract_citations(text)
        self.assertEqual([tag.tag_type for tag in tags], ["markdown_url"])
        self.assertEqual(len(self.verifier.segment_claims(text)), 1)
        metrics = self.verifier.verify_response(text, context, {"https://example.org/report": context})
        self.assertEqual(metrics.total_citations, 1)
        self.assertEqual(metrics.valid_citations, 1)

    def test_multiple_ids_are_scored_individually(self):
        text = "The study obtained improved accuracy [1, 2]."
        context = "The study obtained improved accuracy."
        metrics = self.verifier.verify_response(text, context, {"1": context, "2": "Ocean salinity and coastal tides."})
        self.assertEqual(metrics.total_citations, 2)
        self.assertEqual(metrics.valid_citations, 1)
        self.assertEqual(metrics.citation_precision, 0.5)
        self.assertEqual(metrics.citation_recall, 1.0)
        self.assertIn("2", metrics.hallucinated_citations)

    def test_standalone_trailing_citation_belongs_to_previous_claim(self):
        context = "The study obtained improved accuracy."
        response = context + " [2]"
        claims = self.verifier.segment_claims(response)
        self.assertEqual(len(claims), 1)
        self.assertEqual([c.normalized_indices for c in claims[0].citations], [["2"]])
        metrics = self.verifier.verify_response(response, context, {"2": context})
        self.assertEqual(metrics.total_citations, 1)
        self.assertEqual(metrics.valid_citations, 1)

    def test_citation_prefix_with_subsequent_text_stays_in_next_claim(self):
        claims = self.verifier.segment_claims("The result is stable. [2] Data remains valid.")
        self.assertEqual([[c.normalized_indices for c in claim.citations] for claim in claims], [[], [["2"]]])

    def test_numeric_reference_identity_is_exact(self):
        context = "The study obtained improved accuracy."
        metrics = self.verifier.verify_response("The study obtained improved accuracy [1].", context, {"10": context})
        self.assertEqual(metrics.valid_citations, 0)
        self.assertIn("1", metrics.hallucinated_citations)

    def test_grouped_reference_metrics_exhaustive_finite_domain(self):
        """Oracle enumerates all nonempty ID subsets and 8 support masks."""
        context = "The study obtained improved accuracy."
        expected_count = 0
        for mask in product((False, True), repeat=3):
            doc_map = {
                str(index): context if support else "Ocean tides and salinity."
                for index, support in enumerate(mask, start=1)
            }
            for size in range(1, 5):
                for ids in combinations(range(1, 5), size):
                    valid = sum(idx <= 3 and mask[idx - 1] for idx in ids)
                    response = "The study obtained improved accuracy [" + ", ".join(map(str, ids)) + "]."
                    with self.subTest(mask=mask, ids=ids):
                        metrics = self.verifier.verify_response(response, context, doc_map)
                        self.assertEqual(metrics.total_citations, size)
                        self.assertEqual(metrics.valid_citations, valid)
                        self.assertEqual(metrics.citation_precision, round(valid / size, 4))
                        self.assertEqual(metrics.citation_recall, float(valid > 0))
                    expected_count += 1
        self.assertEqual(expected_count, 120)

    def test_span_ownership_exhaustive_abbreviation_and_link_forms(self):
        """Original text offsets and each citation's single-sentence owner."""
        for start, tag1, tag2 in product(
            ("Dr. Ada", "As Ada stated, e.g.", "Ada measured 2.5"),
            ("[1]", "[Report](https://example.org/a)"),
            ("[2]", "[Source B]", "[Next](https://example.org/b?x=1)"),
        ):
            text = f"{start} recorded a result {tag1}. Data {tag2} remains valid."
            with self.subTest(text=text):
                spans = self.verifier.split_sentences_safely(text)
                self.assertEqual(len(spans), 2)
                self.assertTrue(all(a == text[b:c].strip() for a,b,c in spans))
                claims = self.verifier.segment_claims(text)
                self.assertEqual([[c.raw_tag for c in s.citations] for s in claims], [[tag1], [tag2]])


class TestSearchResultAttribution(unittest.TestCase):
    def test_title_url_and_snippet_stay_in_same_result(self):
        markup = """
        <div class="result results_links">
            <h2 class="result__title"><a class="result__a" href="https://example.org/alpha">Alpha Paper</a></h2>
            <a class="result__url" href="https://example.org/alpha">example.org/alpha</a>
            <a class="result__snippet" href="#">Alpha experiments.</a>
        </div>
        <div class="result results_links">
            <h2 class="result__title"><a class="result__a" href="https://example.org/beta">Beta Paper</a></h2>
            <a class="result__url" href="https://example.org/beta">example.org/beta</a>
            <a class="result__snippet" href="#">Beta experiments.</a>
        </div>
        """
        docs = DuckDuckGoSource().parse_html(markup)
        self.assertEqual([(d.url, d.clean_markdown) for d in docs], [
            ("https://example.org/alpha", "# Alpha Paper\n\nAlpha experiments."),
            ("https://example.org/beta", "# Beta Paper\n\nBeta experiments."),
        ])

    def test_missing_snippet_does_not_capture_the_next_result(self):
        markup = """
        <a class="result__a">First Paper</a>
        <a class="result__url" href="https://example.org/first">first</a>
        <a class="result__a">Second <b>Paper</b></a>
        <a class="result__url" href="https://example.org/second">second</a>
        <a class="result__snippet">Second &amp; only snippet.</a>
        """
        docs = DuckDuckGoSource().parse_html(markup)
        self.assertEqual(len(docs), 2)
        self.assertEqual(docs[0].clean_markdown, "# First Paper\n\nhttps://example.org/first")
        self.assertEqual(docs[1].clean_markdown, "# Second Paper\n\nSecond & only snippet.")

    def test_legacy_url_first_template_preserves_title_and_snippet(self):
        markup = """
        <div class="result results_links">
            <a class="result__url" href="https://example.org/alpha">alpha</a>
            <h2><a class="result__a" href="https://example.org/alpha">Alpha Paper</a></h2>
            <a class="result__snippet">Alpha experiments.</a>
        </div>
        <div class="result results_links">
            <a class="result__url" href="https://example.org/beta">beta</a>
            <h2><a href="https://example.org/beta">Beta Paper</a></h2>
            <a class="result__snippet">Beta experiments.</a>
        </div>
        """
        docs = DuckDuckGoSource().parse_html(markup)
        self.assertEqual([(d.url, d.clean_markdown) for d in docs], [
            ("https://example.org/alpha", "# Alpha Paper\n\nAlpha experiments."),
            ("https://example.org/beta", "# Beta Paper\n\nBeta experiments."),
        ])

    def test_result_boundary_prevents_a_missing_title_from_leaking(self):
        markup = """
        <div class="result results_links">
            <a class="result__url" href="https://example.org/first">first</a>
        </div>
        <div class="result results_links">
            <h2><a class="result__a">Second Paper</a></h2>
            <a class="result__url" href="https://example.org/second">second</a>
            <a class="result__snippet">Second experiments.</a>
        </div>
        """
        docs = DuckDuckGoSource().parse_html(markup)
        self.assertEqual([(d.url, d.clean_markdown) for d in docs], [
            ("https://example.org/first", "# Web Search Result\n\nhttps://example.org/first"),
            ("https://example.org/second", "# Second Paper\n\nSecond experiments."),
        ])
