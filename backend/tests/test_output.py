import unittest

from memorymesh import ask
from memorymesh.core.calibration import Calibrator, probability
from memorymesh.query import build_context, counterfactual
from tests.support import mesh


def seeded():
    m = mesh()
    m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
    m.ingest("Server A migrated to Python 3.12.", "engineer", "2024-06-01")
    m.ingest("Server A has 16 GB of memory.", "wiki", "2024-07-01")
    m.ingest("Server A's memory is 32 GB.", "engineer", "2024-07-01")  # simultaneous -> DISPUTE
    return m


def current(m, attr):
    return next(x for x in m.memories.values() if x.attribute == attr and m.state_of(x) == "current")


class CalibrationTests(unittest.TestCase):
    def test_fit_is_monotone_and_bounded(self):
        pairs = [(c / 100, int((c / 100) > 0.6)) for c in range(0, 100) for _ in range(3)]
        cal = Calibrator.fit(pairs, min_mass=5)
        xs = [i / 20 for i in range(21)]
        ys = [cal(x) for x in xs]
        self.assertEqual(ys, sorted(ys))
        self.assertTrue(all(0.05 <= y <= 0.95 for y in ys))
        self.assertLess(cal(0.2), 0.3)
        self.assertGreater(cal(0.95), 0.7)

    def test_answers_carry_probability(self):
        m = seeded()
        r = ask(m, "What Python version does Server A use?")
        self.assertIn("probability", r)
        self.assertTrue(0.0 < r["probability"] < 1.0)
        self.assertTrue(all("probability" in f for f in r["facts"]))
        self.assertTrue(0.0 < probability(0.5) < 1.0)

    def test_shipped_map_improves_heldout_calibration(self):
        from memorymesh.eval.calibration import calibration
        from memorymesh.eval.simulate import TEST

        r = calibration(TEST[:8])
        self.assertLess(r["calibrated"]["ece"], r["raw"]["ece"])
        self.assertLess(r["calibrated"]["brier"], r["raw"]["brier"])


class ContextTests(unittest.TestCase):
    def test_context_flags_dispute_and_history(self):
        c = build_context(seeded(), "Tell me about Server A", max_tokens=400)
        self.assertIn("DISPUTED", c["text"])
        self.assertIn("Do not assert either", c["text"])
        self.assertIn("3.12", c["text"])
        self.assertIn("(past): 3.10", c["text"])
        self.assertLessEqual(c["approx_tokens"], 400)

    def test_budget_is_respected_and_warnings_survive(self):
        c = build_context(seeded(), "Tell me about Server A", max_tokens=110)
        self.assertLessEqual(c["approx_tokens"], 110)
        self.assertGreater(c["omitted"], 0)
        self.assertIn("DISPUTED", c["text"])  # highest priority line is kept over history

    def test_empty_memory(self):
        self.assertIn("no memories yet", build_context(mesh())["text"])


class CounterfactualTests(unittest.TestCase):
    def test_thresholds_are_consistent_with_real_ingest(self):
        m = seeded()
        cf = counterfactual(m, current(m, "python_version").id)
        self.assertTrue(cf["applicable"])
        t = cf["thresholds"]
        # a stronger source never needs less evidence than a weaker one, and an explicit change is cheaper than a plain report
        self.assertLessEqual(t["dispute"]["plain"], t["replace"]["plain"] or 1.0)
        if t["replace"]["change"] is not None and t["replace"]["plain"] is not None:
            self.assertLessEqual(t["replace"]["change"], t["replace"]["plain"])
        # cross-check against the real engine: a source just above the REPLACE-by-change bar really replaces
        if t["replace"]["change"] is not None:
            m.sources.register("probe-hi", min(0.99, t["replace"]["change"] + 0.03))
            d = m.preview("Server A migrated to Python 3.13.", "probe-hi", m.now().isoformat())
            self.assertEqual(d[0].action, "REPLACE")
        if t["replace"]["change"] and t["replace"]["change"] > 0.1:
            m.sources.register("probe-lo", max(0.01, t["replace"]["change"] - 0.05))
            d = m.preview("Server A migrated to Python 3.13.", "probe-lo", m.now().isoformat())
            self.assertNotEqual(d[0].action, "REPLACE")

    def test_not_applicable_for_disputed_or_unknown(self):
        m = seeded()
        disputed = next(x for x in m.memories.values() if x.status == "disputed")
        self.assertFalse(counterfactual(m, disputed.id)["applicable"])
        self.assertFalse(counterfactual(m, "nope")["applicable"])

    def test_does_not_mutate_the_mesh(self):
        m = seeded()
        before = (len(m.memories), len(m.decisions), sorted(m.sources.sources))
        counterfactual(m, current(m, "python_version").id)
        self.assertEqual(before, (len(m.memories), len(m.decisions), sorted(m.sources.sources)))


if __name__ == "__main__":
    unittest.main()
