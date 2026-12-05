"""Gemini integration, tested WITHOUT a key: a scripted fake model stands in for the network call; the MCP server,
tool schemas, agent loop and memory are all real."""

import asyncio
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from google.genai import errors, types

from memorymesh.agent.gemini import GeminiAgent
from memorymesh.agent.mcp_client import call, connect
from memorymesh.nlp.gemini_extractor import GeminiExtractor


def fc(name, **args):
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(
                    role="model", parts=[types.Part(function_call=types.FunctionCall(name=name, args=args))]
                )
            )
        ]
    )


def say(text):
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[types.Part(text=text)]))]
    )


class FakeGemini:
    """Quacks like genai.Client for the one call the agent makes."""

    def __init__(self, script):
        self.script, self.calls = list(script), []
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content=self._gen))

    async def _gen(self, model, contents, config):
        self.calls.append({"model": model, "n_contents": len(contents), "contents": list(contents), "config": config})
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


class GeminiAgentTests(unittest.TestCase):
    def test_tool_loop_writes_memory_through_real_mcp_and_returns_text(self):
        data = tempfile.mkdtemp()
        claim = {"subject": "Server A", "attribute": "python_version", "value": "3.10"}
        fake = FakeGemini(
            [
                fc("remember_claims", claims=[claim], source="wiki", observed_at="2024-01-10"),
                say("Stored: Server A runs Python 3.10."),
            ]
        )

        async def go():
            async with connect(data) as session:
                agent = GeminiAgent(session, instructions=session.server_instructions, model="gemini-test", client=fake)
                out = await agent.run("Remember: wiki says Server A runs Python 3.10.")
                state = await call(session, "recall_fact", dict(entity="Server A", attribute="python_version"))
                return out, state

        out, state = asyncio.run(go())
        self.assertEqual(out["text"], "Stored: Server A runs Python 3.10.")
        self.assertEqual([t["name"] for t in out["tools"]], ["remember_claims"])
        self.assertEqual(out["turns"], 2)
        self.assertIsNone(out["error"])
        self.assertEqual(state["current"][0]["value"], "3.10")  # the model's tool call really changed the memory
        # the model was shown every tool, with the usage guidance intact (system prompt + parameter descriptions)
        first = fake.calls[0]
        self.assertEqual(first["model"], "gemini-test")
        self.assertIn("long-term memory", first["config"].system_instruction)
        decls = {d.name: d for d in first["config"].tools[0].function_declarations}
        self.assertEqual(len(decls), 17)
        props = decls["remember_claims"].parameters.properties["claims"].items.properties
        self.assertIn("WRONG", props["marker"].description)
        self.assertTrue(all(p.description for p in props.values()))
        ns_desc = decls["recall_fact"].parameters.properties["namespace"].description
        self.assertIn("Isolated memory", ns_desc)  # the namespace guidance reaches the model on every tool
        # the function result went back to the model on the second turn
        self.assertEqual(fake.calls[1]["n_contents"], 3)

    def test_tool_errors_are_returned_to_the_model_not_raised(self):
        fake = FakeGemini([fc("remember_claims", claims=[{"subject": "x"}], source="wiki"), say("sorry, retrying")])

        async def go():
            async with connect(tempfile.mkdtemp()) as session:
                return await GeminiAgent(session, client=fake).run("bad call")

        out = asyncio.run(go())
        self.assertEqual(out["text"], "sorry, retrying")
        sent_back = fake.calls[1]["contents"][-1].parts[0].function_response.response["result"]
        self.assertIn("error", sent_back)  # the validation failure reached the model so it can fix the call

    def test_retries_transient_api_errors_then_succeeds(self):
        boom = errors.APIError(503, {"error": {"message": "overloaded", "status": "UNAVAILABLE"}})
        fake = FakeGemini([boom, boom, say("ok")])

        async def go():
            async with connect(tempfile.mkdtemp()) as session:
                with mock.patch("memorymesh.agent.gemini.asyncio.sleep", new=mock.AsyncMock()) as nap:
                    out = await GeminiAgent(session, client=fake).run("hi")
                return out, nap.await_count

        out, naps = asyncio.run(go())
        self.assertEqual((out["text"], naps), ("ok", 2))

    def test_gives_up_after_max_turns(self):
        fake = FakeGemini([fc("list_sources")] * 3)

        async def go():
            async with connect(tempfile.mkdtemp()) as session:
                return await GeminiAgent(session, client=fake, max_turns=3).run("loop forever")

        out = asyncio.run(go())
        self.assertIn("3 turns", out["error"])
        self.assertEqual(len(out["tools"]), 3)


class GeminiExtractorTests(unittest.TestCase):
    REF = datetime(2024, 6, 1)

    def fake_client(self, payload=None, exc=None):
        def gen(model, contents, config):
            if exc:
                raise exc
            return SimpleNamespace(parsed=payload, text="[]")

        return SimpleNamespace(models=SimpleNamespace(generate_content=gen))

    def test_converts_structured_output_to_claims_with_the_same_defaults_as_rules(self):
        items = [
            {"subject": "Server A", "attribute": "Python Version", "value": "3.12", "marker": "change"},
            {"subject": "Server A", "attribute": "python_version", "value": "3.8", "tense": "past"},
            {
                "subject": "Server A",
                "attribute": "location",
                "value": "Dublin",
                "marker": "correction",
                "context": ["prod"],
            },
        ]
        ex = GeminiExtractor(client=self.fake_client(items))
        claims, unparsed = ex.extract("whatever", self.REF)
        self.assertEqual(unparsed, [])
        a, b, c = claims
        self.assertEqual((a.attribute, a.marker, a.valid_from), ("python_version", "change", self.REF))
        self.assertEqual((b.tense, b.valid_to, b.implicit_end), ("past", self.REF, True))
        self.assertEqual((c.marker, c.context), ("correction", ["prod"]))

    def test_claims_flow_into_the_engine(self):
        from memorymesh import MemoryMesh

        items = [{"subject": "Server A", "attribute": "python_version", "value": "3.10"}]
        m = MemoryMesh(extractor=GeminiExtractor(client=self.fake_client(items)))
        m.sources.register("wiki", 0.65)
        self.assertEqual([d.action for d in m.ingest("Server A uses 3.10", "wiki", "2024-01-10")], ["NEW"])

    def test_failures_become_unparsed_not_crashes(self):
        ex = GeminiExtractor(client=self.fake_client(exc=RuntimeError("quota")))
        claims, unparsed = ex.extract("some text", self.REF)
        self.assertEqual(claims, [])
        self.assertIn("gemini extraction failed", unparsed[0])
        empty = GeminiExtractor(client=self.fake_client([])).extract("hello there", self.REF)
        self.assertEqual(empty, ([], ["hello there"]))


class ToolSchemaTests(unittest.TestCase):
    def test_nullable_free_tool_schemas(self):
        """Gemini's schema converter drops descriptions on nullable fields, so no tool parameter may be nullable."""
        from memorymesh.agent.server import build_server
        from memorymesh.api.config import Settings
        from memorymesh.api.service import MeshService

        tmp = Path(tempfile.mkdtemp())
        server = build_server(MeshService(Settings(data_dir=tmp, static_dir=tmp / "x", save_debounce_s=0.0)))

        def nullable(schema):
            if isinstance(schema, dict):
                if "anyOf" in schema and any(s.get("type") == "null" for s in schema["anyOf"]):
                    return True
                return any(nullable(v) for v in schema.values())
            if isinstance(schema, list):
                return any(nullable(v) for v in schema)
            return False

        tools = asyncio.run(server.list_tools())
        bad = [t.name for t in tools if nullable(t.inputSchema)]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
