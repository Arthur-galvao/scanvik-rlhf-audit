"""Offline regressions for curation, replay and provenance invariants."""
import itertools
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from core.schemas import ScrapedDocumentSchema
from curation.filters import C4QualityFilter
from curation.minhash_lsh import MinHashLSH
from curation.replay_buffer import ExperienceReplayBuffer
from ingestion.provenance import ProvenanceLogger
from training.m1_bigram.tokenizer import CharTokenizer


class DataAuditRegressions(unittest.TestCase):
    def test_replay_clear_resets_deduplication_state(self):
        buffer = ExperienceReplayBuffer(guard_model_collapse=False)
        self.assertEqual(buffer.add_web_data(["web source"]), 1)
        buffer.add_anchor_data(["anchor source"])
        buffer.clear()
        self.assertEqual(len(buffer), 0)
        self.assertEqual(buffer.add_web_data(["web source"]), 1)
        self.assertEqual(buffer.add_anchor_data(["anchor source"]), 1)

    def test_replay_export_singletons_do_not_leak_between_splits(self):
        # Bounded exhaustive check: 0..3 distinct single-char documents per pool.
        # Anchor alphabets disjoint from web; whitespace token is a delimiter.
        for n_anchor, n_web in itertools.product(range(4), repeat=2):
            if n_anchor + n_web < 2:
                continue
            with self.subTest(n_anchor=n_anchor, n_web=n_web), tempfile.TemporaryDirectory() as tmpdir:
                buffer = ExperienceReplayBuffer(guard_model_collapse=False, seed=42)
                anchors = list("ABC"[:n_anchor])
                webs = list("xyz"[:n_web])
                buffer.add_anchor_data(anchors)
                buffer.add_web_data(webs)
                tok = CharTokenizer(" ".join(anchors + webs))
                train, val = buffer.export_sharded_binaries(tok, tmpdir, target_tokens=1000)
                train_text = tok.decode(np.fromfile(train, dtype=np.uint16).tolist())
                val_text = tok.decode(np.fromfile(val, dtype=np.uint16).tolist())
                a = set(train_text) - {" "}
                b = set(val_text) - {" "}
                self.assertTrue(a and b)
                self.assertEqual(a & b, set())

    def test_replay_reports_insufficient_unique_documents(self):
        buffer = ExperienceReplayBuffer(guard_model_collapse=False)
        buffer.add_anchor_data(["single document"])
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaisesRegex(ValueError, "distinct"):
                buffer.export_sharded_binaries(output_dir=tmpdir)

    def test_replay_rejects_invalid_partition_ratio(self):
        buffer = ExperienceReplayBuffer(guard_model_collapse=False)
        buffer.add_anchor_data(["alpha", "beta"])
        with tempfile.TemporaryDirectory() as tmpdir:
            for ratio in (-0.1, 0.0, 1.0, 1.1):
                with self.subTest(ratio=ratio):
                    with self.assertRaisesRegex(ValueError, "train_val_split"):
                        buffer.export_sharded_binaries(output_dir=tmpdir, train_val_split=ratio)

    def test_replay_tokenizer_does_not_require_space_character(self):
        buffer = ExperienceReplayBuffer(guard_model_collapse=False)
        buffer.add_anchor_data(["aaa", "bbb"])
        tok = CharTokenizer("ab")
        with tempfile.TemporaryDirectory() as tmpdir:
            train, val = buffer.export_sharded_binaries(tok, tmpdir, target_tokens=50)
            self.assertEqual(set(tok.decode(np.fromfile(train, dtype=np.uint16).tolist())), {"a"})
            self.assertEqual(set(tok.decode(np.fromfile(val, dtype=np.uint16).tolist())), {"b"})

    def test_ngram_dominance_matches_exact_finite_reference(self):
        filt = C4QualityFilter()
        # All binary strings of length 0..7, n=1..5; exact direct oracle.
        for length in range(8):
            for letters in itertools.product("ab", repeat=length):
                s = "".join(letters)
                for n in range(1, 6):
                    spans = [s[i:i+n] for i in range(len(s)-n+1)]
                    expected = max((spans.count(x) for x in spans), default=0) / (len(spans) or 1)
                    self.assertEqual(filt._compute_char_ngram_repetition(s,n), expected, (s,n))

    def test_minhash_reports_actual_maximum_of_lsh_candidates(self):
        index = MinHashLSH(num_perm=4, num_bands=2, threshold=0.5)
        # Inject a deterministic candidate order, avoiding hash randomization.
        index.signatures = {"weaker":[1,2,9,9], "exact":[1,2,3,4]}
        with patch.object(index, "query_candidates", return_value=["weaker", "exact"]):
            self.assertEqual(index.is_duplicate([1,2,3,4]), (True, 1.0, "exact"))

    def test_provenance_reload_replaces_memory_index_and_skips_invalid_rows(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "manifest.jsonl"
            logger = ProvenanceLogger(str(path))
            one = ScrapedDocumentSchema(raw_html="first", url="https://example.invalid/one")
            two = ScrapedDocumentSchema(raw_html="second", url="https://example.invalid/two")
            logger.record_document(one, "mock")
            logger.record_document(two, "mock")
            second = path.read_text().splitlines()[1]
            path.write_text("null\n" + second + "\n[1,2]\n{\n")
            self.assertEqual(logger.load_manifest(), 1)
            self.assertFalse(logger.is_seen_url(one.url))
            self.assertTrue(logger.is_seen_url(two.url))
            self.assertEqual(logger.get_stats()["total_records"], 1)

    def test_provenance_failed_append_does_not_publish_in_memory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "manifest.jsonl"
            logger = ProvenanceLogger(str(path))
            doc = ScrapedDocumentSchema(raw_html="body", url="https://example.invalid/doc")
            with patch("builtins.open", side_effect=OSError("synthetic disk failure")):
                with self.assertRaises(OSError):
                    logger.record_document(doc, "mock")
            self.assertEqual(logger.get_stats()["total_records"], 0)
            self.assertFalse(logger.is_seen_url(doc.url))
            self.assertFalse(logger.is_seen_hash(doc.sha256_hash))

    def test_provenance_failed_clear_keeps_in_memory_index(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "manifest.jsonl"
            logger = ProvenanceLogger(str(path))
            doc = ScrapedDocumentSchema(raw_html="body", url="https://example.invalid/doc")
            logger.record_document(doc, "mock")
            with patch.object(Path, "write_text", side_effect=OSError("synthetic disk failure")):
                with self.assertRaises(OSError):
                    logger.clear()
            self.assertEqual(logger.get_stats()["total_records"], 1)
            self.assertTrue(logger.is_seen_url(doc.url))

if __name__ == "__main__":
    unittest.main(verbosity=2)
