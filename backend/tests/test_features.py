"""Entity matching, aliases, side-by-side comparison, replay, semantic lookup and namespaces."""

import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from memorymesh import MemoryMesh, ask
from memorymesh.agent.mcp_client import call, connect
from memorymesh.api.config import Settings
from memorymesh.api.main import create_app
from memorymesh.core.entities import best_match, similarity
from memorymesh.query import compare, find_entities
from memorymesh.query.semantic import GeminiEmbedder, confident_entity, set_embedder
from tests.support import actions, mesh


class EntitySimilarityTests(unittest.TestCase):
    def test_abbreviations_and_separators_match(self):
        self.assertEqual(similarity("srv-a", "Server A")[0], 1.0)
        self.assertEqual(similarity("ServerA", "server a")[0], 1.0)
        self.assertEqual(similarity("db-1", "database 1")[0], 1.0)

    def test_identifiers_never_merge(self):
        for a, b in [("Server A", "Server B"), ("node10", "node11"), ("Host A1", "Host A2"), ("v2", "v3")]:
            self.assertEqual(similarity(a, b)[0], 0.0, (a, b))

    def test_typos_merge_but_different_words_do_not(self):
        self.assertGreaterEqual(similarity("Dublin Gatway", "Dublin Gateway")[0], 0.88)
        self.assertLess(similarity("Alice", "Alicia")[0], 0.88)  # a suggestion, not an automatic merge
        self.assertLess(similarity("Payments", "Payroll")[0], 0.88)

    def test_ties_are_ambiguous_and_never_guessed(self):
        self.assertIsNone(best_match("Gatewy", [("a", "Gateway"), ("b", "Gateway")]))


class FuzzyEntityEngineTests(unittest.TestCase):
    def test_variant_names_merge_automatically_and_are_reported(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-01")
        m.ingest("srv-a is hosted in Dublin.", "wiki", "2024-01-02")
        self.assertEqual(list(m.entities.values()), ["Server A"])
        self.assertEqual(len(m.memories_of("server a")), 2)
        self.assertEqual(m.entity_merges[-1]["alias"], "srv-a")
        self.assertEqual(ask(m, "Where is srv-a hosted?")["facts"][0]["value"], "Dublin")

    def test_distinct_servers_stay_distinct(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-01")
        m.ingest("Server B uses Python 3.9.", "wiki", "2024-01-01")
        self.assertEqual(sorted(m.entities.values()), ["Server A", "Server B"])
        self.assertEqual(m.entity_merges, [])

    def test_preview_matches_ingest_with_fuzzy_names(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-01")
        predicted = actions(m.preview("srv-a migrated to Python 3.12.", "engineer", "2024-06-01"))
        self.assertEqual(predicted, actions(m.ingest("srv-a migrated to Python 3.12.", "engineer", "2024-06-01")))
        self.assertEqual(predicted, ["REPLACE"])

    def test_manual_alias_merges_existing_memories_and_flags_conflicts(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
        m.ingest("The Dublin box uses Python 3.12.", "wiki", "2024-01-10")
        out = m.add_alias("The Dublin box", "Server A")
        self.assertEqual(out["moved"], 1)
        self.assertEqual(out["conflicts"], 1)  # two different live values after the merge: a dispute, not a silent pick
        self.assertEqual(sum(1 for x in m.memories.values() if x.status == "disputed"), 2)
        self.assertEqual(list(m.entities.values()), ["Server A"])

    def test_fuzzy_can_be_switched_off(self):
        from memorymesh.core.params import Params

        m = MemoryMesh(params=Params(fuzzy_entities=False))
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-01")
        m.ingest("srv-a is hosted in Dublin.", "wiki", "2024-01-02")
        self.assertEqual(len(m.entities), 2)

    def test_suggestions_and_persistence(self):
        m = mesh()
        m.ingest("Alice lives in Berlin.", "wiki", "2024-01-01")
        m.ingest("Alicia lives in Rome.", "wiki", "2024-01-01")
        self.assertTrue(any({s["a"], s["b"]} == {"Alice", "Alicia"} for s in m.suggest_aliases()))
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-01")
        m.ingest("srv-a is hosted in Dublin.", "wiki", "2024-01-02")
        path = str(Path(tempfile.mkdtemp()) / "m.json")
        m.save(path)
        m2 = MemoryMesh.load(path)
        self.assertEqual(m2.entity_merges, m.entity_merges)
        m2.ingest("srv-a has 32 GB of memory.", "wiki", "2024-01-03")
        self.assertEqual(len(m2.entities), 3)  # alias + id buckets survived the reload


class CompareTests(unittest.TestCase):
    def seeded(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
        m.ingest("Server A migrated to Python 3.12.", "engineer", "2024-06-01")
        m.ingest("Server A uses Python 3.9.", "rumor", "2024-06-20")  # rejected by MemoryMesh
        m.ingest("In staging, Server A uses Python 3.13.", "engineer", "2024-06-22")
        return m

    def test_naive_memories_are_misled_where_memorymesh_is_not(self):
        r = compare(self.seeded())
        row = next(x for x in r["rows"] if x["attribute"] == "python_version")
        self.assertEqual(row["memorymesh"]["value"], "3.12")
        self.assertEqual(row["overwrite"]["value"], "3.13")  # the last message wins, scope ignored
        self.assertTrue(row["differs"]["overwrite"])
        self.assertEqual(row["latest"]["value"], "3.9")  # newest timestamp is the rumor
        self.assertTrue(any("rejected" in w for w in row["why"]))
        self.assertEqual(r["summary"]["history_preserved"], 1)

    def test_as_of_time_travel_only_memorymesh_can_answer(self):
        r = compare(self.seeded(), as_of="2024-03-01")
        row = next(x for x in r["rows"] if x["attribute"] == "python_version")
        self.assertEqual(row["memorymesh"]["value"], "3.10")
        self.assertTrue(row["differs"]["overwrite"])  # an overwrite memory has no past

    def test_matching_slots_do_not_differ(self):
        m = mesh()
        m.ingest("Alice lives in Berlin.", "wiki", "2024-01-01")
        r = compare(m)
        self.assertEqual(r["summary"]["either_differs"], 0)


class ReplayTests(unittest.TestCase):
    def test_every_operation_is_replayable_and_ends_at_the_live_state(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
        m.ingest("Server A migrated to Python 3.12.", "engineer", "2024-06-01")
        m.ingest("Server A uses Python 3.9.", "rumor", "2024-06-20")
        idx = m.replay_index()
        self.assertEqual(idx["total"], 3)
        s0, s1, s2 = (m.replay_state(i) for i in range(3))
        self.assertEqual([x["state"] for x in s0["memories"]], ["current"])
        states1 = {x["value"]: x["state"] for x in s1["memories"]}
        self.assertEqual(states1, {"3.10": "historical", "3.12": "current"})
        self.assertEqual([d["action"] for d in s1["decisions"]], ["REPLACE"])
        self.assertIn("score", s1["decisions"][0]["scores"])
        states2 = {x["value"]: x["state"] for x in s2["memories"]}
        self.assertEqual(states2["3.9"], "rejected")
        self.assertEqual(s2["memories"].__len__(), len(m.memories))
        live = {x.id: x.status for x in m.memories.values()}
        self.assertEqual({x["id"]: x["status"] for x in s2["memories"]}, live)

    def test_dry_runs_leave_no_trace_and_old_files_replay_empty(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
        m.preview("Server A migrated to Python 3.12.", "engineer", "2024-06-01")
        self.assertEqual(m.replay_index()["total"], 1)
        m.trace = []
        self.assertEqual(m.replay_state(0)["total"], 0)

    def test_review_resolution_is_a_step_and_trace_persists(self):
        m = mesh()
        m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
        m.ingest("The deploy script uses Python 3.10 because Server A uses Python 3.10.", "wiki", "2024-01-11")
        m.ingest("Server A migrated to Python 3.12.", "engineer", "2024-06-01")
        dep = next(x for x in m.memories.values() if x.review)
        m.resolve_review(dep.id, keep=True)
        n = m.replay_index()["total"]
        self.assertEqual(n, 4)
        path = str(Path(tempfile.mkdtemp()) / "m.json")
        m.save(path)
        self.assertEqual(MemoryMesh.load(path).replay_index()["total"], n)


class SemanticLookupTests(unittest.TestCase):
    def world(self):
        m = mesh()
        for text in [
            "Server A is hosted in Dublin.",
            "Server A uses Python 3.12.",
            "Server B is hosted in Tokyo.",
            "Server B uses Python 3.9.",
            "Alice works at Acme.",
        ]:
            m.ingest(text, "wiki", "2024-01-01")
        return m

    def test_descriptions_resolve_and_are_flagged_as_interpreted(self):
        m = self.world()
        r = ask(m, "What Python does that box in Dublin use?")
        self.assertEqual(r["subject_name"], "Server A")
        self.assertEqual(r["facts"][0]["value"], "3.12")
        self.assertEqual(r["caveats"][0]["kind"], "interpreted")
        self.assertEqual(find_entities(m, "who works at Acme")[0]["name"], "Alice")

    def test_unknown_things_are_not_forced_onto_an_entity(self):
        m = self.world()
        self.assertIsNone(confident_entity(m, "the printer in Oslo"))
        self.assertIsNone(confident_entity(m, "the server in Cairo"))  # a named place that exists nowhere
        self.assertEqual(ask(m, "the server in Cairo")["kind"], "search")

    def test_ambiguous_descriptions_are_not_guessed(self):
        self.assertIsNone(confident_entity(self.world(), "which server"))

    def test_asking_for_an_attribute_the_entity_lacks_says_so(self):
        m = self.world()
        r = ask(m, "Where does Server A work?")
        self.assertIn("no employer recorded", r["summary"].lower())
        self.assertEqual(r["caveats"][0]["kind"], "unknown_attribute")

    def test_gemini_embedder_plugs_in_through_the_same_interface(self):
        calls = []

        def embed_content(model, contents):
            calls.append(list(contents))
            vecs = [SimpleNamespace(values=[1.0, 0.0] if "dublin" in c.lower() else [0.0, 1.0]) for c in contents]
            return SimpleNamespace(embeddings=vecs)

        emb = GeminiEmbedder(client=SimpleNamespace(models=SimpleNamespace(embed_content=embed_content)), model="m")
        set_embedder(emb)
        try:
            hits = find_entities(self.world(), "dublin")
            self.assertEqual(hits[0]["name"], "Server A")
            self.assertTrue(calls)
        finally:
            set_embedder(None)

    def test_evaluation_floor(self):
        from memorymesh.eval.semantic_eval import DEV, DEV_NEGATIVE, FRESH2, FRESH2_NEGATIVE, evaluate

        for qs, neg in ((DEV, DEV_NEGATIVE), (FRESH2, FRESH2_NEGATIVE)):
            r = evaluate(qs, neg)
            self.assertEqual(r["precision"], 1.0)  # never answer about the wrong entity
            self.assertEqual(r["false_positives"], 0)
            self.assertGreaterEqual(r["recall"], 0.7)


def client_for(tmp):
    return TestClient(create_app(Settings(data_dir=tmp, static_dir=tmp / "x", save_debounce_s=0.05)))


class NamespaceApiTests(unittest.TestCase):
    def test_namespaces_are_isolated_persistent_and_listed(self):
        tmp = Path(tempfile.mkdtemp())
        with client_for(tmp) as c:
            self.assertTrue(c.post("/api/namespaces", json={"name": "user:alice"}).json()["created"])
            c.post(
                "/api/ingest",
                params={"ns": "user:alice"},
                json={"text": "Server A uses Python 3.10.", "observed_at": "2024-01-10"},
            )
            c.post(
                "/api/ingest",
                params={"ns": "user:bob"},
                json={"text": "Server A uses Python 3.9.", "observed_at": "2024-01-10"},
            )
            ask = lambda ns: c.post(
                "/api/ask", params={"ns": ns}, json={"question": "What Python does Server A use?"}
            ).json()  # noqa: E731
            self.assertEqual(ask("user:alice")["facts"][0]["value"], "3.10")
            self.assertEqual(ask("user:bob")["facts"][0]["value"], "3.9")
            self.assertEqual(ask("default")["facts"], [])  # nothing leaked into the default memory
            self.assertEqual(c.get("/api/state", params={"ns": "user:alice"}).json()["namespace"], "user:alice")
        with client_for(tmp) as c:  # restart: spaces are found on disk
            names = {n["name"]: n["memories"] for n in c.get("/api/namespaces").json()["namespaces"]}
            self.assertEqual((names["user:alice"], names["user:bob"]), (1, 1))
            self.assertFalse(c.post("/api/namespaces", json={"name": "user:alice"}).json()["created"])

    def test_invalid_names_are_rejected_and_paths_cannot_escape(self):
        with client_for(Path(tempfile.mkdtemp())) as c:
            for bad in ["../evil", "a/b", "", ".hidden", "x" * 80]:
                r = c.post("/api/namespaces", json={"name": bad}) if bad else None
                if r is not None:
                    self.assertEqual(r.status_code, 422, bad)
            bad = c.get("/api/state", params={"ns": "../evil"})
            self.assertEqual(bad.status_code, 422)
            self.assertIn("error", bad.json())  # one error shape everywhere

    def test_new_endpoints_respond(self):
        with client_for(Path(tempfile.mkdtemp())) as c:
            c.post("/api/demo/all")
            self.assertGreater(c.get("/api/replay").json()["total"], 5)
            step = c.get("/api/replay/3").json()
            self.assertEqual(step["step"], 3)
            self.assertIn("memories", step)
            self.assertGreater(c.get("/api/compare").json()["summary"]["slots"], 0)
            self.assertEqual(c.get("/api/compare", params={"as_of": "2024-03-01"}).status_code, 200)
            self.assertIn("matches", c.post("/api/find", json={"query": "the box in Dublin"}).json())
            al = c.get("/api/aliases").json()
            self.assertIn("entities", al)
            r = c.post("/api/aliases", json={"alias": "the dublin box", "target": "Server A"}).json()
            self.assertTrue(r["ok"])
            self.assertEqual(c.post("/api/aliases", json={"alias": "", "target": "x"}).status_code, 422)


class NamespaceMcpTests(unittest.TestCase):
    def test_agent_keeps_users_apart_and_reports_entity_merges(self):
        data = tempfile.mkdtemp()
        claim = lambda v: {"subject": "Server A", "attribute": "python_version", "value": v}  # noqa: E731

        async def go():
            async with connect(data) as s:
                await call(
                    s,
                    "remember_claims",
                    dict(claims=[claim("3.10")], source="wiki", observed_at="2024-01-10", namespace="user:alice"),
                )
                await call(
                    s,
                    "remember_claims",
                    dict(claims=[claim("3.9")], source="wiki", observed_at="2024-01-10", namespace="user:bob"),
                )
                a = await call(
                    s, "recall_fact", dict(entity="Server A", attribute="python_version", namespace="user:alice")
                )
                b = await call(
                    s, "recall_fact", dict(entity="Server A", attribute="python_version", namespace="user:bob")
                )
                none = await call(s, "recall_fact", dict(entity="Server A", attribute="python_version"))
                merged = await call(
                    s,
                    "remember_claims",
                    dict(
                        claims=[{"subject": "srv-a", "attribute": "location", "value": "Dublin"}],
                        source="wiki",
                        namespace="user:alice",
                    ),
                )
                ents = await call(s, "list_entities", dict(namespace="user:alice"))
                found = await call(s, "find_entity", dict(description="the box in Dublin", namespace="user:alice"))
                nss = await call(s, "list_namespaces", {})
                return a, b, none, merged, ents, found, nss

        a, b, none, merged, ents, found, nss = asyncio.run(go())
        self.assertEqual(a["current"][0]["value"], "3.10")
        self.assertEqual(b["current"][0]["value"], "3.9")
        self.assertFalse(none["found"])
        self.assertEqual(merged["entity_merges"][0]["alias"], "srv-a")
        self.assertEqual([e["name"] for e in ents["entities"]], ["Server A"])
        self.assertEqual(found["matches"][0]["entity"], "Server A")
        self.assertTrue(
            {"default", "user:alice", "user:bob"} <= {n["name"] for n in nss["namespaces"]} - {"x"} | {"default"}
        )


if __name__ == "__main__":
    unittest.main()
