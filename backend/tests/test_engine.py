import os
import tempfile
import unittest
from datetime import datetime

from memorymesh import MemoryMesh, ask, explain
from tests.support import actions, mesh


class EngineTests(unittest.TestCase):
    def test_headline_example(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
        self.assertEqual(actions(m.ingest("Server A migrated to Python 3.12.", "engineer", "2024-06-01")), ["REPLACE"])
        cur = ask(m, "What Python version does Server A use?")
        self.assertEqual(cur["facts"][0]["value"], "3.12")
        old = ask(m, "What Python version did Server A use?", as_of="2024-03-01")
        self.assertEqual(old["facts"][0]["value"], "3.10")
        self.assertIn("3.10", cur["answer"])  # history is part of the answer

    def test_history_is_never_deleted(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
        m.ingest("Server A migrated to Python 3.12.", "engineer", "2024-06-01")
        vals = {x.value: x for x in m.memories.values()}
        self.assertEqual(vals["3.10"].valid_to, datetime(2024, 6, 1))
        self.assertEqual(m.state_of(vals["3.10"]), "historical")
        self.assertEqual(m.state_of(vals["3.12"]), "current")

    def test_rejected_rumor_is_kept_for_audit(self):
        m = mesh()
        m.ingest("Server A uses Python 3.12.", "engineer", "2024-06-01")
        self.assertEqual(actions(m.ingest("Server A uses Python 3.9.", "rumor", "2024-06-20")), ["REJECT"])
        self.assertEqual(ask(m, "What Python version does Server A use?")["facts"][0]["value"], "3.12")
        self.assertTrue(any(x.status == "rejected" for x in m.memories.values()))

    def test_dispute_then_resolution(self):
        m = mesh()
        m.ingest("Server A has 16 GB of memory.", "wiki", "2024-07-01")
        self.assertEqual(actions(m.ingest("Server A's memory is 32 GB.", "engineer", "2024-07-01")), ["DISPUTE"])
        res = ask(m, "How much memory does Server A have?")
        self.assertIn("CONFLICT", res["answer"])
        self.assertEqual(
            actions(m.ingest("Server A has 32 GB of memory.", "monitoring", "2024-07-02")), ["REINFORCE", "RESOLVE"]
        )
        self.assertEqual(ask(m, "How much memory does Server A have?")["facts"][0]["value"], "32 GB")

    def test_dependency_flag_and_review(self):
        m = mesh()
        m.ingest("The deploy script uses Python 3.10 because Server A uses Python 3.10.", "wiki", "2024-01-11")
        decs = m.ingest("Server A migrated to Python 3.12.", "engineer", "2024-06-01")
        self.assertIn("FLAG", actions(decs))
        dep = ask(m, "What Python version does the deploy script use?")
        self.assertIsNotNone(dep["facts"][0]["review"])
        self.assertIn("needs review", dep["answer"])
        flagged = m.review_queue()[0]
        before = m.conf(flagged)
        m.resolve_review(flagged.id, keep=True)
        self.assertGreater(m.conf(flagged), before)
        self.assertEqual(m.review_queue(), [])

    def test_trust_learning_penalises_wrong_source(self):
        m = mesh()
        before = m.sources.trust("wiki")
        m.ingest("Server A is hosted in Frankfurt.", "wiki", "2024-01-10")
        m.ingest("Correction: Server A is hosted in Dublin.", "engineer", "2024-08-05")
        self.assertLess(m.sources.trust("wiki"), before)
        self.assertTrue(any(x.status == "invalidated" for x in m.memories.values()))

    def test_rumor_promoted_by_corroboration(self):
        m = mesh()
        m.ingest("Server A is hosted in Frankfurt.", "engineer", "2024-01-10")
        self.assertEqual(actions(m.ingest("Server A is hosted in Paris.", "rumor", "2024-03-01")), ["REJECT"])
        self.assertEqual(actions(m.ingest("Server A is hosted in Paris.", "monitoring", "2024-03-05")), ["REPLACE"])

    def test_same_source_repeat_adds_no_weight(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
        mem = next(iter(m.memories.values()))
        c0 = m.base_conf(mem)
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-11")
        self.assertAlmostEqual(m.base_conf(mem), c0)
        m.ingest("Server A uses Python 3.10.", "monitoring", "2024-01-12")
        self.assertGreater(m.base_conf(mem), c0)

    def test_staleness(self):
        m = mesh()
        m.ingest("The api gateway is up.", "monitoring", "2024-01-01")
        m.advance(30)
        res = ask(m, "Is the api gateway up?")
        self.assertTrue(res["facts"][0]["stale"])
        self.assertIn("outdated", res["answer"])

    def test_context_fallback(self):
        m = mesh()
        m.ingest("Server A uses Python 3.12.", "engineer", "2024-06-01")
        res = ask(m, "What Python does Server A use in staging?")
        self.assertEqual(res["facts"][0]["value"], "3.12")
        self.assertIn("falling back", res["answer"])

    def test_aliases_merge_entities(self):
        m = mesh()
        m.ingest("srv-a uses Python 3.10.", "wiki", "2024-01-10")
        m.add_alias("srv-a", "Server A")
        self.assertEqual(actions(m.ingest("Server A migrated to Python 3.12.", "engineer", "2024-06-01")), ["REPLACE"])

    def test_persistence_roundtrip(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
        m.ingest("Server A migrated to Python 3.12.", "engineer", "2024-06-01")
        path = os.path.join(tempfile.mkdtemp(), "mesh.json")
        m.save(path)
        m2 = MemoryMesh.load(path)
        self.assertEqual(ask(m2, "What Python version does Server A use?")["facts"][0]["value"], "3.12")
        self.assertEqual(len(m2.decisions), len(m.decisions))
        self.assertEqual(actions(m2.ingest("Server A uses Python 3.9.", "rumor", "2024-06-20")), ["REJECT"])

    def test_explain_has_provenance(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
        e = explain(m, "m1")
        self.assertTrue(any("wiki" in line for line in e["narrative"]))
        self.assertEqual(e["decisions"][0]["action"], "NEW")

    def test_structured_claims_api(self):
        from memorymesh.core.models import Claim

        m = mesh()
        d = m.ingest(
            source="monitoring",
            observed_at="2024-05-01",
            claims=[Claim("Server A", "python_version", "3.12", valid_from=datetime(2024, 5, 1))],
        )
        self.assertEqual(actions(d), ["NEW"])
