import unittest

from memorymesh.eval.benchmark import run as run_benchmark


class GeneratedScenarioTest(unittest.TestCase):
    def test_randomised_templates(self):
        from memorymesh.eval import benchmark, generated

        tot = [0, 0]
        for seed in range(40):
            st = benchmark.run(verbose=False, scenarios=generated.generate(seed))
            tot[0] += st["queries"]["memorymesh"][0] + st["decisions"][0]
            tot[1] += st["queries"]["memorymesh"][1] + st["decisions"][1]
        self.assertGreaterEqual(tot[0] / tot[1], 0.97)


class SimulationTest(unittest.TestCase):
    def test_beats_naive_memories_on_heldout_noisy_worlds(self):
        from memorymesh.eval.simulate import TEST, evaluate

        r = evaluate(TEST[:12])
        self.assertGreater(r["memorymesh:final"], r["overwrite:final"])
        self.assertGreater(r["memorymesh:final"], r["latest:final"])
        self.assertGreater(r["memorymesh:asof"], r["overwrite:asof"])
        self.assertGreater(r["trust_spearman"], 0.4)  # learned source trust tracks hidden reliability


class BenchmarkTest(unittest.TestCase):
    def test_benchmark_floor_and_beats_baselines(self):
        r = run_benchmark(verbose=False)
        dec_ok, dec_n = r["decisions"]
        q = r["queries"]
        self.assertGreaterEqual(dec_ok / dec_n, 0.95, r["failures"])
        mm = q["memorymesh"][0] / q["memorymesh"][1]
        self.assertGreaterEqual(mm, 0.95, r["failures"])
        for b in ("overwrite", "append"):
            self.assertGreater(mm, q[b][0] / q[b][1] + 0.3)


if __name__ == "__main__":
    unittest.main()
