"""Additional offline contract regressions on replay and JSONL restart state."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from apps.live_knowledge import LiveKnowledgeService
from core.schemas import ScrapedDocumentSchema
from curation.minhash_lsh import MinHashLSH
from curation.orchestrator import ContinualDataOrchestrator
from curation.replay_buffer import ExperienceReplayBuffer, ReplaySample
from ingestion.provenance import ProvenanceLogger
from ingestion.router import QueryIntent
from retrieval import HybridRetriever
from training.m1_bigram.tokenizer import CharTokenizer


TEXT_A = ("The garden is maintained by a group of volunteers in the neighborhood. "
          "They grow vegetables during the summer and donate the ripe produce to a local charity. "
          "Each member records which plants have been watered and shares the weekly schedule. "
          "This organized approach allows the group to plan new activities without wasting resources.")
TEXT_B = ("During the nineteenth century, new methods for measuring distance changed geography. "
          "Surveyors used carefully calibrated instruments and recorded the position of each landmark. "
          "Their maps provided a common reference for the engineers who constructed roads and bridges. "
          "The surviving records continue to inspire historical studies of transport, settlement, and the local economy.")


class Round2DataRegressions(unittest.TestCase):
    def _collect(self, service, url, text):
        doc = ScrapedDocumentSchema(raw_html=text, clean_markdown=text, url=url)
        service.router.route_and_fetch = AsyncMock(
            return_value=(QueryIntent.GENERAL_WEB, [doc])
        )
        result=asyncio.run(service.collect_and_index("synthetic offline query"))
        self.assertEqual(result["indexed"],1)
        return doc

    def test_live_replay_metadata_survives_restart(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root=Path(tmpdir)
            def start():
                return LiveKnowledgeService(HybridRetriever(),root/"corpus.jsonl", root/"manifest.jsonl")
            service=start()
            doc=self._collect(service,"https://example.invalid/a",TEXT_A)
            before=service.replay_buffer.web_pool[0]
            after=start().replay_buffer.web_pool[0]
            self.assertEqual((before.doc_id,before.url,before.text),(after.doc_id,after.url,after.text))
            self.assertEqual(after.doc_id,doc.sha256_hash)
            self.assertEqual(after.url,doc.url)

    def test_live_recovery_after_torn_jsonl_record_and_following_append(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root=Path(tmpdir)
            def start():
                return LiveKnowledgeService(HybridRetriever(),root/"corpus.jsonl", root/"manifest.jsonl")
            service=start()
            self._collect(service,"https://example.invalid/a",TEXT_A)
            with (root/"corpus.jsonl").open("ab") as out:
                out.write(b'{"url":"unfinished\xff')
            restarted=start()
            self.assertEqual(len(restarted.retriever),1)
            self._collect(restarted,"https://example.invalid/b",TEXT_B)
            reloaded=start()
            self.assertEqual(len(reloaded.retriever),2)
            self.assertEqual(reloaded.replay_buffer.get_stats()["web_count"],2)

    def test_provenance_append_after_torn_record_preserves_new_valid_entry(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path=Path(tmpdir)/"manifest.jsonl"
            log=ProvenanceLogger(str(path))
            first=ScrapedDocumentSchema(raw_html="a",url="https://example.invalid/a")
            second=ScrapedDocumentSchema(raw_html="b",url="https://example.invalid/b")
            log.record_document(first,"mock")
            with path.open("ab") as out:
                out.write(b'{"url":"unfinished\xff')
            log=ProvenanceLogger(str(path))
            log.record_document(second,"mock")
            restarted=ProvenanceLogger(str(path))
            self.assertEqual(restarted.get_stats()["total_records"],2)
            self.assertTrue(restarted.is_seen_url(second.url))

    def test_replay_anchor_is_not_mutated_through_caller_alias_or_batch(self):
        buf=ExperienceReplayBuffer(guard_model_collapse=False)
        source=ReplaySample("original",tokens=[1],metadata={"nested":[2]})
        buf.add_anchor_sample(source)
        source.text="edited"
        source.tokens.append(3)
        source.metadata["nested"].append(4)
        first=buf.sample_replay_batch(1)[0]
        self.assertEqual((first.text,first.tokens,first.metadata),("original",[1],{"nested":[2]}))
        first.text="corrupt"
        first.tokens.append(5)
        first.metadata["nested"].append(6)
        second=buf.sample_replay_batch(1)[0]
        self.assertEqual((second.text,second.tokens,second.metadata),("original",[1],{"nested":[2]}))

    def test_lsh_replacing_signature_removes_old_bands_and_copies_input(self):
        idx=MinHashLSH(num_perm=4,num_bands=2)
        old=[1,2,3,4]
        new=[11,12,13,14]
        idx.index("doc",old)
        idx.index("doc",new)
        self.assertNotIn("doc",idx.query_candidates(old))
        self.assertIn("doc",idx.query_candidates(new))
        snapshot=new.copy()
        new[0]=99
        self.assertEqual(idx.signatures["doc"],snapshot)
        idx.index("doc",snapshot)
        self.assertTrue(all(bucket.count("doc")<=1 for bucket in idx.buckets.values()))

    def test_orchestrator_keeps_explicit_empty_replay_instance(self):
        buffer=ExperienceReplayBuffer(anchor_ratio=.33,seed=123)
        orch=ContinualDataOrchestrator(replay_buffer=buffer)
        self.assertIs(orch.replay,buffer)

    def test_reload_with_only_valid_rows_replaces_memory_index(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path=Path(tmpdir)/"manifest.jsonl"
            log=ProvenanceLogger(str(path))
            first=ScrapedDocumentSchema(raw_html="a",url="https://example.invalid/a")
            second=ScrapedDocumentSchema(raw_html="b",url="https://example.invalid/b")
            log.record_document(first,"mock")
            log.record_document(second,"mock")
            path.write_bytes(path.read_bytes().splitlines()[1]+b"\n")
            self.assertEqual(log.load_manifest(),1)
            self.assertFalse(log.is_seen_url(first.url))
            self.assertTrue(log.is_seen_url(second.url))
            self.assertEqual(log.get_stats()["unique_hashes"],1)

    def test_auto_tokenizer_covers_characters_beyond_first_twenty(self):
        buffer=ExperienceReplayBuffer(guard_model_collapse=False)
        buffer.add_anchor_data([f"anchor {i}" for i in range(20)]+["Ω"])
        captured=[]
        real=CharTokenizer
        def capture(chars):
            captured.append(set(chars))
            return real(chars)
        with tempfile.TemporaryDirectory() as tmpdir, patch("curation.replay_buffer.CharTokenizer",side_effect=capture):
            buffer.export_sharded_binaries(output_dir=tmpdir,target_tokens=80)
        self.assertEqual(captured,[set(" ".join([f"anchor {i}" for i in range(20)]+["Ω"]))])

    def test_unencodable_replay_split_fails_finitely(self):
        class BudgetTokenizer(CharTokenizer):
            count=0
            def encode(self,text):
                self.count+=1
                if self.count>50:
                    raise RuntimeError("No progress after 50 calls")
                return super().encode(text)
        buffer=ExperienceReplayBuffer(guard_model_collapse=False)
        buffer.add_anchor_data(["aaaa","bbbb"])
        tok=BudgetTokenizer("a ")
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaisesRegex(ValueError,"encodable"):
                buffer.export_sharded_binaries(tok,tmpdir,target_tokens=50)


if __name__=="__main__":
    unittest.main()
