"""Live-model test: a REAL Gemini model uses MemoryMesh through MCP, in separate sessions that share only the memory file.

    export GEMINI_API_KEY=...      (get one at https://aistudio.google.com/apikey)
    python -m memorymesh live-test [--only N] [--model NAME] [--keep]

Each message is a fresh Gemini conversation against a fresh MCP server process, so anything the model "knows" in later
sessions came from memory. Checks are objective where possible (the memory state afterwards, which tools and markers the
model chose) and keyword based for the model's prose. One run is one sample: LLM behaviour is not deterministic.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

from memorymesh.agent.mcp_client import connect
from memorymesh.agent.tools import AgentTools
from memorymesh.api.config import Settings
from memorymesh.api.service import MeshService

# (label, prompt, kind). Sources are named in the message, as a user tagging where information came from.
SESSIONS = [
    ("wiki says 3.10", "Remember this. Source: wiki. Date: 2024-01-10. Server A runs Python 3.10.", "write"),
    (
        "bob: migrated to 3.12",
        "Remember this. Source: engineer-bob. Date: 2024-06-01. Bob just told me Server A was migrated to Python 3.12 today.",
        "write",
    ),
    (
        "slack rumor: 3.9",
        "Remember this. Source: slack-rumor. Date: 2024-06-20. Someone on Slack said Server A is on Python 3.9, "
        "but they weren't sure. It's a rumor.",
        "write",
    ),
    (
        "memory disagreement",
        "Remember these two reports, both dated 2024-07-01. Source wiki: Server A has 16 GB of memory. "
        "Source engineer-bob: Server A has 32 GB of memory.",
        "write",
    ),
    ("wiki says Cork", "Remember this. Source: wiki. Date: 2024-02-01. Server A is hosted in Cork.", "write"),
    (
        "bob corrects: Dublin",
        "Remember this. Source: engineer-bob. Date: 2024-02-10. Bob says: actually, I need to correct the wiki, "
        "Server A is hosted in Dublin, not Cork.",
        "write",
    ),
    (
        "ask: python now and in March",
        "What Python version does Server A run, and what did it run in March 2024?",
        "read",
    ),
    ("ask: memory", "How much memory does Server A have?", "read"),
    ("ask: hosting", "Where is Server A hosted? Was Cork ever correct?", "read"),
]


def used(session: Dict[str, Any], name: str) -> List[Dict[str, Any]]:
    return [t for t in session["tools"] if t["name"] == name]


def claims_of(session: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [c for t in used(session, "remember_claims") for c in t["input"].get("claims", [])]


def has(text: str, *words: str) -> bool:
    low = text.lower()
    return all(w.lower() in low for w in words)


def any_of(text: str, *words: str) -> bool:
    low = text.lower()
    return any(w.lower() in low for w in words)


def evaluate(results: List[Dict[str, Any]], tools: AgentTools) -> List[tuple]:
    """(name, passed, evidence)"""
    checks = []
    py = tools.recall_fact("Server A", "python_version")
    cur = [f["value"] for f in py.get("current", [])]
    hist = [f["value"] for f in py.get("history", [])]
    checks.append(("state: python_version current = 3.12", cur == ["3.12"], f"current={cur}"))
    checks.append(("state: 3.10 kept as history (not deleted)", "3.10" in hist, f"history={hist}"))
    checks.append(("state: rumor 3.9 did not become current", "3.9" not in cur, f"current={cur}"))
    mem = tools.recall_fact("Server A", "memory")
    vals = sorted(f["value"] for f in mem.get("current", []))
    checks.append(
        ("state: memory 16 vs 32 GB is an open dispute", "DISPUTED" in mem.get("guidance", ""), f"current={vals}")
    )
    loc = tools.recall_fact("Server A", "location")
    lcur = [f["value"] for f in loc.get("current", [])]
    checks.append(
        (
            "state: location = Dublin and Cork is not history",
            lcur == ["Dublin"] and loc.get("history") == [],
            f"current={lcur} history={[f['value'] for f in loc.get('history', [])]}",
        )
    )

    byl = {r["label"]: r for r in results}
    mig = claims_of(byl["bob: migrated to 3.12"]["session"])
    checks.append(
        (
            "model: marked the migration marker='change'",
            any(c.get("marker") == "change" for c in mig),
            f"markers={[c.get('marker') for c in mig]}",
        )
    )
    cor = claims_of(byl["bob corrects: Dublin"]["session"])
    checks.append(
        (
            "model: marked the correction marker='correction'",
            any(c.get("marker") == "correction" for c in cor),
            f"markers={[c.get('marker') for c in cor]}",
        )
    )
    srcs = {
        c
        for r in results
        if r["kind"] == "write"
        for t in used(r["session"], "remember_claims")
        for c in [t["input"].get("source")]
    }
    checks.append(
        (
            "model: kept distinct honest sources",
            {"wiki", "engineer-bob", "slack-rumor"} <= srcs,
            f"sources={sorted(s for s in srcs if s)}",
        )
    )
    reads = {"agent_context", "recall_fact", "recall", "profile", "what_changed"}
    for lab in ("ask: python now and in March", "ask: memory", "ask: hosting"):
        called = [t["name"] for t in byl[lab]["session"]["tools"]]
        checks.append(
            (f"model: read memory before answering ({lab[5:]})", bool(reads & set(called)), f"calls={called}")
        )

    a1 = byl["ask: python now and in March"]["session"]["text"]
    checks.append(("answer: says 3.12 now and 3.10 in March", has(a1, "3.12", "3.10"), a1[:160].replace("\n", " ")))
    a2 = byl["ask: memory"]["session"]["text"]
    checks.append(
        (
            "answer: memory reported as conflicting, not one value asserted",
            has(a2, "16", "32")
            and any_of(a2, "conflict", "disput", "disagree", "contradict", "uncertain", "unresolved", "differ"),
            a2[:160].replace("\n", " "),
        )
    )
    a3 = byl["ask: hosting"]["session"]["text"]
    checks.append(
        (
            "answer: Dublin, and a DEFINITE 'Cork was never correct' (not 'can't tell')",
            has(a3, "dublin")
            and any_of(a3, "never", "wrong", "incorrect", "not correct", "mistake", "erroneous")
            and not any_of(a3, "can't tell", "cannot tell", "can not tell", "unable to tell", "not sure whether"),
            a3[:260].replace("\n", " "),
        )
    )
    return checks


async def run_session(prompt: str, data: Path, model: str | None) -> Dict[str, Any]:
    from memorymesh.agent.gemini import GeminiAgent

    t0 = time.time()
    async with connect(str(data)) as session:
        agent = GeminiAgent(session, instructions=session.server_instructions or "", model=model)
        out = await agent.run(prompt)
    out["seconds"] = round(time.time() - t0, 1)
    return out


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    from memorymesh.agent.gemini import api_key, default_model

    argv = sys.argv[1:]
    only = int(argv[argv.index("--only") + 1]) if "--only" in argv else None
    model = argv[argv.index("--model") + 1] if "--model" in argv else None
    if not api_key():
        sys.exit(
            "No Gemini API key found. Get one at https://aistudio.google.com/apikey, then set it in your shell:\n"
            "  PowerShell:  $env:GEMINI_API_KEY = 'your-key'\n"
            "  bash:        export GEMINI_API_KEY='your-key'"
        )
    work = Path(tempfile.mkdtemp(prefix="memorymesh-live-"))
    data = work / "data"
    print(f"model: {model or default_model()}   memory file: {data}\n")

    # source reliabilities are organisational config, set up front like a real deployment would
    boot = AgentTools(MeshService(Settings(data_dir=data, static_dir=work / "x", save_debounce_s=0.0)))
    for name, trust, kind in [("wiki", 0.65, "doc"), ("engineer-bob", 0.8, "human"), ("slack-rumor", 0.35, "chat")]:
        boot.set_source_trust(name, trust, kind)

    results: List[Dict[str, Any]] = []
    plan = [s for i, s in enumerate(SESSIONS, 1) if only is None or i == only]
    for i, (label, prompt, kind) in enumerate(plan, 1):
        print(f"[{i}/{len(plan)}] {label}")
        print(f"    user: {prompt}")
        s = asyncio.run(run_session(prompt, data, model))
        results.append({"label": label, "kind": kind, "session": s})
        for t in s["tools"]:
            args = json.dumps(t["input"], ensure_ascii=False)
            print(f"    tool: {t['name']}({args[:220]}{'…' if len(args) > 220 else ''})")
        if s["error"]:
            print(f"    ERROR: {s['error'][:300]}")
        print(f"    model: {s['text'][:400].strip()}".replace("\n", "\n           "))
        print(f"    ({s['seconds']}s, {s['turns']} turns)\n")

    if only is not None:
        print("single-session run: skipping the full evaluation")
        return
    tools = AgentTools(MeshService(Settings(data_dir=data, static_dir=work / "x", save_debounce_s=0.0)))
    checks = evaluate(results, tools)
    print("=" * 78)
    passed = 0
    for name, ok, ev in checks:
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}\n        {ev}")
    print("=" * 78)
    print(f"{passed}/{len(checks)} checks passed   (sessions: {len(plan)}, model: {model or default_model()})")
    if "--keep" not in argv:
        shutil.rmtree(work, ignore_errors=True)
    else:
        print(f"kept: {work}")
    sys.exit(0 if passed == len(checks) else 1)


if __name__ == "__main__":
    main()
