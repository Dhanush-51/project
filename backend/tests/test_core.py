import os
import tempfile
import unittest
from datetime import datetime, timedelta

from memorymesh import MemoryMesh, ask
from tests.support import actions, mesh


class CoreTests(unittest.TestCase):
    def test_preview_equals_real_ingest(self):
        """The scoped dry-run must predict exactly what a real ingest does (actions and scores)."""
        import random

        from memorymesh.demo.chaos import _sentence

        rng = random.Random(3)
        m = mesh()
        t = datetime(2024, 1, 1)
        for i in range(120):
            t += timedelta(days=rng.choice([0, 1, 3, 9]))
            text, src = _sentence(rng), rng.choice(["wiki", "engineer", "rumor", "monitoring"])
            predicted = [(d.action, d.scores) for d in m.preview(text, src, t.isoformat())]
            before = len(m.memories)
            actual = [(d.action, d.scores) for d in m.ingest(text, src, t.isoformat())]
            self.assertEqual(predicted, actual, text)
            if i == 0:
                self.assertGreater(len(m.memories), before - 1)

    def test_indexes_survive_alias_merge_and_reload(self):
        m = mesh()
        m.ingest("srv-a uses Python 3.10.", "wiki", "2024-01-10")
        m.add_alias("srv-a", "Server A")
        self.assertEqual(len(m.memories_of("server a")), 1)
        path = os.path.join(tempfile.mkdtemp(), "m.json")
        m.save(path)
        m2 = MemoryMesh.load(path)
        self.assertEqual(len(m2.memories_of("server a")), 1)
        self.assertEqual(m2.half_life("python_version"), m.half_life("python_version"))
        self.assertFalse(os.path.exists(path + ".tmp"))  # atomic write left no temp file

    def test_evidence_compaction_keeps_confidence(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-01")
        mem = next(iter(m.memories.values()))
        base = m.base_conf(mem)
        for day in range(2, 28):
            m.ingest("Server A uses Python 3.10.", "wiki", f"2024-02-{day:02d}")
        self.assertLessEqual(len(mem.evidence), 6)
        self.assertAlmostEqual(m.base_conf(mem), base)
        self.assertGreater(max(e.observed_at for e in mem.evidence), datetime(2024, 2, 20))

    def test_unit_and_synonym_normalisation(self):
        m = mesh()
        m.ingest("Server A has 32 GB of memory.", "wiki", "2024-01-01")
        self.assertEqual(
            actions(m.ingest("Server A has 32768 MB of memory.", "monitoring", "2024-01-02")), ["REINFORCE"]
        )
        m.ingest("Server B is up.", "monitoring", "2024-01-01")
        self.assertEqual(actions(m.ingest("Server B is online.", "engineer", "2024-01-02")), ["REINFORCE"])

    def test_volatility_is_learned_from_changes(self):
        m = mesh()
        prior = m.half_life("location")
        cities = ["Paris", "Berlin", "Tokyo", "Austin", "Dublin", "Lima"]
        for i, c in enumerate(cities * 3):
            m.ingest(f"Host A moved to {c}.", "engineer", f"2024-01-{i + 1:02d}")
        self.assertLess(m.half_life("location"), prior / 10)

    def test_fresh_change_not_blocked_by_old_rejected_memory(self):
        """Regression: a rejected hypothesis must be re-judged by the NEW claim's time and wording."""
        m = mesh()
        m.ingest("Host A is hosted in Cairo.", "engineer", "2024-01-01")
        self.assertEqual(actions(m.ingest("Host A is hosted in Dublin.", "rumor", "2024-01-02")), ["REJECT"])
        d = m.ingest("Host A moved to Dublin.", "monitoring", "2024-03-01")
        self.assertEqual(actions(d), ["REPLACE"])
        self.assertEqual(ask(m, "Where is Host A?")["facts"][0]["value"], "Dublin")

    def test_structured_answers(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
        m.ingest("Server A migrated to Python 3.12.", "engineer", "2024-06-01")
        m.ingest("Server A is hosted in Dublin.", "wiki", "2024-02-01")
        r = ask(m, "What Python version does Server A use?")
        self.assertEqual((r["kind"], r["confidence_label"] in ("high", "medium", "low")), ("fact", True))
        self.assertTrue(r["summary"].startswith("Server A"))
        self.assertIn("history", {c["kind"] for c in r["caveats"]})
        p = ask(m, "Tell me about Server A")
        self.assertEqual(p["kind"], "profile")
        self.assertEqual({f["pretty_attribute"] for f in p["facts"]}, {"Python version", "location"})
        d = ask(m, "What changed for Server A since 2024-03-01?")
        self.assertEqual(d["kind"], "diff")
        self.assertEqual([(c["kind"], c["from"], c["to"]) for c in d["changes"]], [("changed", "3.10", "3.12")])


class RevisionTokenTests(unittest.TestCase):
    def test_every_save_gets_a_new_revision_even_within_one_timestamp_tick(self):
        from memorymesh.core.engine.persistence import peek_rev

        path = os.path.join(tempfile.mkdtemp(), "m.json")
        m = mesh()
        revs = []
        for _ in range(5):  # back-to-back saves: file mtimes can be identical, revisions cannot
            m.save(path)
            revs.append(peek_rev(path))
        self.assertEqual(len(set(revs)), 5)
        self.assertIsNotNone(MemoryMesh.load(path))  # the extra key does not break loading

    def test_legacy_or_missing_files_have_no_revision(self):
        from memorymesh.core.engine.persistence import peek_rev

        path = os.path.join(tempfile.mkdtemp(), "old.json")
        self.assertIsNone(peek_rev(path))
        with open(path, "w", encoding="utf-8") as f:
            f.write('{"memories":[]}')
        self.assertIsNone(peek_rev(path))
