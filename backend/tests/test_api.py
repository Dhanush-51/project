import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from memorymesh.api.config import Settings
from memorymesh.api.main import create_app


def make_client() -> TestClient:
    tmp = Path(tempfile.mkdtemp())
    settings = Settings(data_dir=tmp, static_dir=tmp / "none", save_debounce_s=0.05)
    return TestClient(create_app(settings))


class ApiTests(unittest.TestCase):
    def test_tell_then_ask_with_history(self):
        with make_client() as c:
            c.post(
                "/api/ingest",
                json={"text": "Server A uses Python 3.10.", "source": "wiki", "observed_at": "2024-01-10"},
            )
            r = c.post(
                "/api/ingest",
                json={
                    "text": "Server A migrated to Python 3.12.",
                    "source": "engineer-bob",
                    "observed_at": "2024-06-01",
                },
            )
            self.assertEqual([d["action"] for d in r.json()["decisions"]], ["REPLACE"])
            a = c.post("/api/ask", json={"question": "What Python version does Server A use?"}).json()
            self.assertEqual(a["facts"][0]["value"], "3.12")
            self.assertEqual(a["kind"], "fact")

    def test_talk_routes_questions_and_statements(self):
        with make_client() as c:
            self.assertEqual(
                c.post("/api/talk", json={"text": "Server A uses Python 3.10.", "observed_at": "2024-01-10"}).json()[
                    "kind"
                ],
                "tell",
            )
            self.assertEqual(c.post("/api/talk", json={"text": "What Python does Server A use?"}).json()["kind"], "ask")

    def test_preview_does_not_commit(self):
        with make_client() as c:
            c.post("/api/ingest", json={"text": "Server A uses Python 3.10.", "observed_at": "2024-01-10"})
            before = len(c.get("/api/state").json()["memories"])
            p = c.post(
                "/api/preview",
                json={
                    "text": "Server A migrated to Python 3.12.",
                    "source": "engineer-bob",
                    "observed_at": "2024-06-01",
                },
            ).json()
            self.assertEqual(p["decisions"][0]["action"], "REPLACE")
            self.assertEqual(len(c.get("/api/state").json()["memories"]), before)

    def test_demo_and_state_shape(self):
        with make_client() as c:
            self.assertEqual(c.post("/api/demo/all").status_code, 200)
            s = c.get("/api/state").json()
            for key in (
                "memories",
                "edges",
                "decisions",
                "sources",
                "review",
                "decision_counts",
                "n_decisions",
                "demo",
            ):
                self.assertIn(key, s)
            self.assertEqual(s["demo"]["index"], s["demo"]["total"])

    def test_errors_use_error_key_and_validate_input(self):
        with make_client() as c:
            r = c.get("/api/explain", params={"id": "nope"})
            self.assertEqual((r.status_code, "error" in r.json()), (404, True))
            self.assertEqual(c.post("/api/source", json={"name": "x", "trust": 3}).status_code, 422)
            self.assertEqual(c.get("/api/health").json()["status"], "ok")

    def test_context_counterfactual_and_calibration_endpoints(self):
        with make_client() as c:
            c.post("/api/demo/all")
            ctx = c.post("/api/context", json={"question": "Tell me about Server A", "max_tokens": 300}).json()
            self.assertIn("Server A", ctx["text"])
            self.assertLessEqual(ctx["approx_tokens"], 300)
            state = c.get("/api/state").json()
            cur = next(m for m in state["memories"] if m["attribute"] == "python_version" and m["state"] == "current")
            cf = c.get("/api/counterfactual", params={"id": cur["id"]}).json()
            self.assertTrue(cf["applicable"])
            self.assertEqual(c.get("/api/counterfactual", params={"id": "nope"}).status_code, 404)
            self.assertIn("counterfactual", c.get("/api/explain", params={"id": cur["id"]}).json())
            cal = c.get("/api/calibration", params={"worlds": 2}).json()
            self.assertIn("calibrated", cal)
            self.assertEqual(c.post("/api/context", json={"max_tokens": 5}).status_code, 422)

    def test_state_persists_across_restarts(self):
        tmp = Path(tempfile.mkdtemp())
        settings = Settings(data_dir=tmp, static_dir=tmp / "none", save_debounce_s=0.05)
        with TestClient(create_app(settings)) as c:
            c.post("/api/ingest", json={"text": "Server A uses Python 3.10.", "observed_at": "2024-01-10"})
        with TestClient(create_app(settings)) as c:
            self.assertEqual(len(c.get("/api/state").json()["memories"]), 1)


if __name__ == "__main__":
    unittest.main()
