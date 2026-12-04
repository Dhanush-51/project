import unittest

from memorymesh import ask
from tests.support import actions, mesh


class DynamicTests(unittest.TestCase):
    def test_preview_commits_nothing(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
        n_mem, n_dec, now = len(m.memories), len(m.decisions), m.now()
        d = m.preview("Server A migrated to Python 3.12.", "engineer", "2024-06-01")
        self.assertEqual(actions(d), ["REPLACE"])
        self.assertIn("score", d[0].scores)
        self.assertEqual((len(m.memories), len(m.decisions), m.now()), (n_mem, n_dec, now))
        self.assertEqual(ask(m, "What Python version does Server A use?")["facts"][0]["value"], "3.10")

    def test_chaos_is_seeded_and_survivable(self):
        from memorymesh.demo.chaos import generate

        runs = []
        for _ in range(2):
            m = mesh()
            runs.append([a for o in generate(m, 40, seed=7) for a in [d["action"] for d in o["decisions"]]])
            for mem in m.memories.values():  # invariants hold under random input
                if mem.valid_from and mem.valid_to:
                    self.assertLessEqual(mem.valid_from, mem.valid_to)
        self.assertEqual(runs[0], runs[1])
        self.assertTrue({"REPLACE", "REJECT"} <= set(runs[0]))

    def test_question_detection(self):
        from memorymesh.query.intent import is_question

        self.assertTrue(is_question("Where does Alice live?"))
        self.assertTrue(is_question("what python does server a use"))
        self.assertFalse(is_question("Server A migrated to Python 3.12."))
