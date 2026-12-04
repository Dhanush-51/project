"""Live-model test: a REAL LLM uses MemoryMesh through MCP, in separate sessions that only share the memory file.

    python -m memorymesh live-test [--only N] [--model NAME] [--keep]

It drives the Claude Code CLI headlessly (your existing login; no API key handled here) with only the MemoryMesh MCP
server attached, one fresh session per message, so anything the model "knows" in later sessions came from memory.
Checks are objective where possible (the memory state afterwards, which tools and markers the model chose) and keyword
based for the model's prose. One run is one sample: LLM behaviour is not deterministic.
"""

from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from memorymesh.agent.tools import AgentTools
from memorymesh.api.config import Settings
from memorymesh.api.service import MeshService

BACKEND = Path(__file__).resolve().parents[2]
PREFIX = "mcp__memorymesh__"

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


def find_claude() -> Optional[str]:
    if os.environ.get("CLAUDE_BIN"):
        return os.environ["CLAUDE_BIN"]
    found = shutil.which("claude")
    if found:
        return found
    home = Path.home()
    cands = sorted(
        glob.glob(
            str(home / ".vscode" / "extensions" / "anthropic.claude-code-*" / "resources" / "native-binary" / "claude*")
        ),
        key=lambda p: (
            [int(x) if x.isdigit() else 0 for x in Path(p).parent.parent.parent.name.split("-")[2].split(".")]
            if len(Path(p).parent.parent.parent.name.split("-")) > 2
            else [0]
        ),
    )
    return cands[-1] if cands else None


def run_session(claude: str, prompt: str, mcp_config: Path, model: Optional[str], cwd: Path) -> Dict[str, Any]:
    cmd = [
        claude,
        "-p",
        prompt,
        "--mcp-config",
        str(mcp_config),
        "--strict-mcp-config",
        "--allowedTools",
        "mcp__memorymesh",
        "--tools",
        "",
        "--no-session-persistence",
        "--output-format",
        "stream-json",
        "--verbose",
    ]
    if model:
        cmd += ["--model", model]
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", timeout=240)
    out: Dict[str, Any] = {"tools": [], "text": "", "error": None, "seconds": round(time.time() - t0, 1), "cost": None}
    for line in proc.stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "assistant":
            for b in e["message"]["content"]:
                if b.get("type") == "tool_use":
                    out["tools"].append({"name": b["name"].replace(PREFIX, ""), "input": b["input"]})
        elif e.get("type") == "result":
            out["text"] = str(e.get("result") or "")
            out["cost"] = e.get("total_cost_usd")
            if e.get("is_error"):
                out["error"] = out["text"]
    if not out["text"] and not out["error"]:
        out["error"] = (proc.stderr or proc.stdout or "no output")[-400:]
    return out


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


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    argv = sys.argv[1:]
    only = int(argv[argv.index("--only") + 1]) if "--only" in argv else None
    model = argv[argv.index("--model") + 1] if "--model" in argv else None
    claude = find_claude()
    if not claude:
        sys.exit("Claude Code CLI not found. Install it, or set CLAUDE_BIN to its path.")
    work = Path(tempfile.mkdtemp(prefix="memorymesh-live-"))
    data = work / "data"
    cfg = work / "mcp.json"
    cfg.write_text(
        json.dumps(
            {
                "mcpServers": {
                    "memorymesh": {
                        "command": sys.executable,
                        "args": ["-m", "memorymesh", "mcp"],
                        "env": {"PYTHONPATH": str(BACKEND), "MEMORYMESH_DATA": str(data), "PYTHONIOENCODING": "utf-8"},
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    sandbox = work / "cwd"
    sandbox.mkdir()
    print(f"Claude CLI: {claude}\nmodel: {model or 'default'}   memory file: {data}\n")

    # source reliabilities are organisational config, set up front like a real deployment would
    boot = AgentTools(MeshService(Settings(data_dir=data, static_dir=work / "x", save_debounce_s=0.0)))
    for name, trust, kind in [("wiki", 0.65, "doc"), ("engineer-bob", 0.8, "human"), ("slack-rumor", 0.35, "chat")]:
        boot.set_source_trust(name, trust, kind)

    results: List[Dict[str, Any]] = []
    plan = [s for i, s in enumerate(SESSIONS, 1) if only is None or i == only]
    total_cost = 0.0
    for i, (label, prompt, kind) in enumerate(plan, 1):
        print(f"[{i}/{len(plan)}] {label}")
        print(f"    user: {prompt}")
        s = run_session(claude, prompt, cfg, model, sandbox)
        results.append({"label": label, "kind": kind, "session": s})
        total_cost += s["cost"] or 0
        for t in s["tools"]:
            args = json.dumps(t["input"], ensure_ascii=False)
            print(f"    tool: {t['name']}({args[:220]}{'…' if len(args) > 220 else ''})")
        if s["error"]:
            print(f"    ERROR: {s['error'][:300]}")
        print(f"    model: {s['text'][:400].strip()}".replace("\n", "\n           "))
        print(f"    ({s['seconds']}s)\n")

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
    print(f"{passed}/{len(checks)} checks passed   (sessions: {len(plan)}, cost ≈ ${total_cost:.2f})")
    if "--keep" not in argv:
        shutil.rmtree(work, ignore_errors=True)
    else:
        print(f"kept: {work}")
    sys.exit(0 if passed == len(checks) else 1)


if __name__ == "__main__":
    main()
