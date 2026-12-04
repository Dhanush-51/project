import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path

from memorymesh.agent.tools import AgentTools, ClaimIn
from memorymesh.api.config import Settings
from memorymesh.api.service import MeshService

BACKEND = Path(__file__).resolve().parents[1]


def tools(tmp=None):
    tmp = Path(tmp or tempfile.mkdtemp())
    return AgentTools(MeshService(Settings(data_dir=tmp, static_dir=tmp / "x", save_debounce_s=0.0))), tmp


def c(subject, attribute, value, **kw):
    return ClaimIn(subject=subject, attribute=attribute, value=value, **kw)


def actions(res):
    return [d["action"] for d in res["decisions"]]


class AgentToolTests(unittest.TestCase):
    def test_structured_claims_follow_the_same_revision_rules_as_text(self):
        t, _ = tools()
        t.set_source_trust("wiki", 0.65)
        t.set_source_trust("engineer", 0.8)
        t.set_source_trust("rumor", 0.35)
        self.assertEqual(
            actions(t.remember_claims([c("Server A", "python_version", "3.10")], "wiki", "2024-01-10")), ["NEW"]
        )
        r = t.remember_claims(
            [c("Server A", "python_version", "3.12", marker="change", valid_from="2024-06-01")],
            "engineer",
            "2024-06-01",
        )
        self.assertEqual(actions(r), ["REPLACE"])
        self.assertIn("kept as history", r["decisions"][0]["meaning"])
        r = t.remember_claims([c("Server A", "python_version", "3.9")], "rumor", "2024-06-20")
        self.assertEqual(actions(r), ["REJECT"])
        self.assertIn("needs_attention", r)

    def test_same_day_conflict_is_a_dispute_not_a_silent_overwrite(self):
        t, _ = tools()
        t.set_source_trust("wiki", 0.65)
        t.set_source_trust("engineer", 0.8)
        t.remember_claims([c("Server A", "memory", "16 GB")], "wiki", "2024-07-01")
        r = t.remember_claims([c("Server A", "memory", "32 GB")], "engineer", "2024-07-01")
        self.assertEqual(actions(r), ["DISPUTE"])
        out = t.recall_fact("Server A", "memory")
        self.assertIn("DISPUTED", out["guidance"])
        self.assertEqual(len(out["current"]), 2)

    def test_recall_fact_gives_current_history_and_time_travel(self):
        t, _ = tools()
        t.remember_claims([c("Server A", "python_version", "3.10")], "wiki", "2024-01-10")
        t.remember_claims([c("Server A", "python_version", "3.12", marker="change")], "engineer", "2024-06-01")
        now = t.recall_fact("Server A", "python_version")
        self.assertEqual(now["current"][0]["value"], "3.12")
        self.assertEqual([h["value"] for h in now["history"]], ["3.10"])
        then = t.recall_fact("Server A", "python_version", as_of="2024-03-01")
        self.assertEqual(then["current"][0]["value"], "3.10")
        self.assertFalse(t.recall_fact("Server A", "owner")["found"])

    def test_scoped_claims_coexist_and_stay_out_of_the_unscoped_answer(self):
        t, _ = tools()
        t.remember_claims([c("Server A", "python_version", "3.12")], "engineer", "2024-06-01")
        r = t.remember_claims([c("Server A", "python_version", "3.13", context=["staging"])], "engineer", "2024-06-05")
        self.assertEqual(actions(r), ["COEXIST"])
        out = t.recall_fact("Server A", "python_version")
        self.assertEqual([f["value"] for f in out["current"]], ["3.12"])
        self.assertEqual([f["value"] for f in out["other_contexts"]], ["3.13"])
        self.assertEqual(
            t.recall_fact("Server A", "python_version", context=["staging"])["current"][0]["value"], "3.13"
        )

    def test_correction_invalidates_instead_of_archiving(self):
        t, _ = tools()
        t.remember_claims([c("Server A", "location", "Cork")], "wiki", "2024-02-01")
        t.remember_claims([c("Server A", "location", "Dublin", marker="correction")], "engineer", "2024-02-10")
        out = t.recall_fact("Server A", "location")
        self.assertEqual(out["current"][0]["value"], "Dublin")
        self.assertEqual(out["history"], [])  # Cork was never true, so it is not 'history'
        self.assertEqual([x["value"] for x in out["corrected_values"]], ["Cork"])
        self.assertIn("NEVER TRUE", out["corrected_values"][0]["meaning"])
        self.assertIn("Cork was WRONG", t.agent_context("Where is Server A hosted?")["text"])
        self.assertNotIn("probability", out["current"][0])  # agents get one number: confidence + label
        self.assertIn(out["current"][0]["confidence_label"], ("high", "medium", "low"))

    def test_dependency_flags_review_and_resolve_clears_it(self):
        t, _ = tools()
        because = {"subject": "Server A", "attribute": "python_version", "value": "3.10"}
        t.remember_claims([c("Server A", "python_version", "3.10")], "wiki", "2024-01-10")
        t.remember_claims([c("deploy script", "python_version", "3.10", because=because)], "wiki", "2024-01-11")
        t.remember_claims([c("Server A", "python_version", "3.12", marker="change")], "engineer", "2024-06-01")
        q = t.review_queue()
        self.assertEqual(len(q["needs_review"]), 1)
        self.assertTrue(t.resolve_review(q["needs_review"][0]["memory_id"], keep=False)["ok"])
        self.assertEqual(t.review_queue()["needs_review"], [])

    def test_agent_context_what_changed_explain_and_errors(self):
        t, _ = tools()
        t.remember_claims([c("Server A", "python_version", "3.10")], "wiki", "2024-01-10")
        t.remember_claims([c("Server A", "python_version", "3.12", marker="change")], "engineer", "2024-06-01")
        ctx = t.agent_context("Tell me about Server A", max_tokens=300)
        self.assertIn("3.12", ctx["text"])
        self.assertLessEqual(ctx["approx_tokens"], 300)
        ch = t.what_changed("2024-03-01", "Server A")
        self.assertEqual([(x["from"], x["to"]) for x in ch["changes"]], [("3.10", "3.12")])
        mid = t.recall_fact("Server A", "python_version")["current"][0]["memory_id"]
        self.assertIn("what_would_flip_it", t.explain_memory(mid))
        self.assertIn("error", t.explain_memory("nope"))
        self.assertIn("error", t.remember_text("What does Server A use?", "user"))
        self.assertIn("error", t.what_changed("2024-03-01", "Nobody"))

    def test_state_is_shared_with_other_processes_via_the_data_file(self):
        t1, tmp = tools()
        t1.remember_claims([c("Server A", "python_version", "3.10")], "wiki", "2024-01-10")
        t2, _ = tools(tmp)  # a second process opening the same data dir sees it...
        self.assertEqual(t2.recall_fact("Server A", "python_version")["current"][0]["value"], "3.10")
        t2.remember_claims([c("Server A", "python_version", "3.12", marker="change")], "engineer", "2024-06-01")
        # ...and the first notices the other's write without a restart (mtime sync)
        self.assertEqual(t1.recall_fact("Server A", "python_version")["current"][0]["value"], "3.12")


class McpProtocolTest(unittest.TestCase):
    def test_real_stdio_round_trip(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        from memorymesh.agent.demo import call

        async def go():
            params = StdioServerParameters(
                command=sys.executable,
                args=["-m", "memorymesh", "mcp"],
                env={**os.environ, "MEMORYMESH_DATA": tempfile.mkdtemp()},
                cwd=str(BACKEND),
            )
            async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
                init = await s.initialize()
                self.assertIn("long-term memory", init.instructions)
                names = {x.name for x in (await s.list_tools()).tools}
                self.assertTrue({"remember_claims", "recall_fact", "agent_context", "what_changed"} <= names)
                claim = {"subject": "Server A", "attribute": "python_version", "value": "3.10"}
                res = await call(s, "remember_claims", dict(claims=[claim], source="wiki", observed_at="2024-01-10"))
                self.assertEqual(res["decisions"][0]["action"], "NEW")
                bad = await s.call_tool("remember_claims", {"claims": [{"subject": "x"}], "source": "wiki"})
                self.assertTrue(bad.isError)  # schema validation reaches the client as a tool error
                got = await call(s, "recall_fact", dict(entity="Server A", attribute="python_version"))
                self.assertEqual(got["current"][0]["value"], "3.10")

        asyncio.run(go())


if __name__ == "__main__":
    unittest.main()
