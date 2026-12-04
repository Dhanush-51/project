"""What an AI agent actually does with MemoryMesh, over a real MCP connection.   python -m memorymesh agent-demo

Spawns the MCP server as a subprocess and plays the tool calls an LLM agent would make: it extracts structured claims
from conflicting messages, MemoryMesh revises its beliefs, and the agent then reads back a briefing it could put in a
prompt. The script stands in for the LLM (no API key needed); the protocol and the server are the real ones.

    --ui     write to the default data dir, so `python -m memorymesh serve` shows this agent's memory in the browser
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BACKEND = Path(__file__).resolve().parents[2]

C = {
    "b": "\033[1m",
    "d": "\033[90m",
    "g": "\033[32m",
    "y": "\033[33m",
    "r": "\033[31m",
    "c": "\033[36m",
    "0": "\033[0m",
}
COLOR = {
    "NEW": "g",
    "REINFORCE": "g",
    "REPLACE": "c",
    "MODIFY": "c",
    "COEXIST": "c",
    "REJECT": "r",
    "DISPUTE": "y",
    "BACKFILL": "d",
    "FLAG": "y",
}


def paint(code: str, text: str) -> str:
    return f"{C[code]}{text}{C['0']}" if sys.stdout.isatty() else text


def unwrap(result) -> Dict[str, Any]:
    sc = getattr(result, "structuredContent", None)
    if sc:
        return sc["result"] if set(sc) == {"result"} and isinstance(sc["result"], dict) else sc
    return json.loads(result.content[0].text)


async def call(session: ClientSession, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    res = await session.call_tool(name, args)
    if res.isError:
        raise RuntimeError(f"{name}: {res.content[0].text}")
    return unwrap(res)


def claim(subject, attribute, value, **kw) -> Dict[str, Any]:
    return {"subject": subject, "attribute": attribute, "value": value, **kw}


STORY = [
    (
        "The wiki says Server A runs Python 3.10",
        "remember_claims",
        dict(
            claims=[claim("Server A", "python_version", "3.10")],
            source="wiki",
            observed_at="2024-01-10",
            quote="Server A uses Python 3.10.",
        ),
    ),
    (
        "…and the deploy script depends on that",
        "remember_claims",
        dict(
            claims=[
                claim(
                    "deploy script",
                    "python_version",
                    "3.10",
                    because={"subject": "Server A", "attribute": "python_version", "value": "3.10"},
                )
            ],
            source="wiki",
            observed_at="2024-01-11",
            quote="The deploy script uses 3.10 because Server A does.",
        ),
    ),
    (
        "An engineer reports the world changed: migration to 3.12",
        "remember_claims",
        dict(
            claims=[claim("Server A", "python_version", "3.12", marker="change", valid_from="2024-06-01")],
            source="engineer-bob",
            observed_at="2024-06-01",
            quote="Server A migrated to Python 3.12.",
        ),
    ),
    (
        "A Slack rumor contradicts it",
        "remember_claims",
        dict(
            claims=[claim("Server A", "python_version", "3.9")],
            source="slack-rumor",
            observed_at="2024-06-20",
            quote="I heard Server A is on 3.9.",
        ),
    ),
    (
        "Two sources disagree on the same day (memory)",
        "remember_claims",
        dict(claims=[claim("Server A", "memory", "16 GB")], source="wiki", observed_at="2024-07-01"),
    ),
    (
        "",
        "remember_claims",
        dict(claims=[claim("Server A", "memory", "32 GB")], source="engineer-bob", observed_at="2024-07-01"),
    ),
    (
        "A scoped fact: staging differs from production",
        "remember_claims",
        dict(
            claims=[claim("Server A", "python_version", "3.13", context=["staging"])],
            source="engineer-bob",
            observed_at="2024-06-22",
        ),
    ),
    (
        "A correction: the earlier location was simply wrong",
        "remember_claims",
        dict(claims=[claim("Server A", "location", "Cork")], source="wiki", observed_at="2024-02-01"),
    ),
    (
        "",
        "remember_claims",
        dict(
            claims=[claim("Server A", "location", "Dublin", marker="correction")],
            source="engineer-bob",
            observed_at="2024-02-10",
            quote="Actually Server A is in Dublin, not Cork.",
        ),
    ),
]


def show_decisions(res: Dict[str, Any]) -> None:
    for d in res.get("decisions", []):
        tag = paint(COLOR.get(d["action"], "0"), d["action"].ljust(9))
        print(f"      {tag} {d['about']}")
        print(paint("d", f"                {d['meaning']}"))
    for a in res.get("needs_attention", []):
        print(paint("y", f"      ⚠ needs attention: {a}"))


async def run(use_ui: bool) -> None:
    if use_ui:
        from memorymesh.api.config import Settings

        existing = Settings().state_file
        if existing.exists():  # never overwrite or mix into someone's real memory
            sys.exit(
                f"--ui writes into {existing}, which already exists. "
                "Delete it, or point MEMORYMESH_DATA at an empty folder (for both this demo and `serve`)."
            )
    data = None if use_ui else tempfile.mkdtemp(prefix="memorymesh-agent-")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    if data:
        env["MEMORYMESH_DATA"] = data
    params = StdioServerParameters(command=sys.executable, args=["-m", "memorymesh", "mcp"], env=env, cwd=str(BACKEND))
    async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
        init = await session.initialize()
        tools = (await session.list_tools()).tools
        print(paint("b", f"Connected to MCP server '{init.serverInfo.name}' — {len(tools)} tools:"))
        print(paint("d", "  " + ", ".join(t.name for t in tools)))
        print(paint("d", f"  state: {data or 'default data dir (visible in the web UI)'}\n"))

        for name, trust, kind in [
            ("wiki", 0.65, "doc"),
            ("engineer-bob", 0.8, "human"),
            ("monitoring", 0.95, "system"),
            ("slack-rumor", 0.35, "chat"),
        ]:
            await call(session, "set_source_trust", dict(name=name, trust=trust, kind=kind))

        print(paint("b", "━━ The agent writes: extracts claims from conflicting messages ━━"))
        for title, tool, args in STORY:
            if title:
                print(paint("b", f"\n  {title}"))
            first = args["claims"][0]
            print(
                paint(
                    "d",
                    f"    → {tool}({first['subject']} · {first['attribute']} = {first['value']}"
                    f"{' ' + str(first.get('marker')) if first.get('marker') else ''}, source={args['source']})",
                )
            )
            show_decisions(await call(session, tool, args))

        print(paint("b", "\n━━ The agent reads: a briefing it can paste into its prompt ━━"))
        ctx = await call(session, "agent_context", dict(question="What do we know about Server A?", max_tokens=350))
        print(paint("d", f"    → agent_context(...)  [{ctx['approx_tokens']} tokens]\n"))
        print("\n".join("    " + line for line in ctx["text"].splitlines()))

        print(paint("b", "\n━━ Temporal reasoning ━━"))
        now = await call(session, "recall_fact", dict(entity="Server A", attribute="python_version"))
        print(paint("d", "    → recall_fact(Server A, python_version)"))
        for f in now["current"]:
            print(
                f"      current   {f['value']:<6} confidence {f['confidence']:.2f} ({f['confidence_label']}), since {str(f['valid_from'])[:10]}"
            )
        for f in now["history"]:
            print(f"      history   {f['value']:<6} valid {str(f['valid_from'])[:10]} → {str(f['valid_to'])[:10]}")
        for f in now["rejected_claims"]:
            print(paint("r", f"      rejected  {f['value']:<6} {f['why']}"))
        print(paint("d", f"      guidance: {now['guidance']}"))
        then = await call(
            session, "recall_fact", dict(entity="Server A", attribute="python_version", as_of="2024-03-01")
        )
        print(paint("d", "    → recall_fact(..., as_of='2024-03-01')"))
        print(f"      in March 2024 it was {then['current'][0]['value']}")

        print(paint("b", "\n━━ Provenance & what would change its mind ━━"))
        mem_id = now["current"][0]["memory_id"]
        why = await call(session, "explain_memory", dict(memory_id=mem_id))
        print(paint("d", f"    → explain_memory({mem_id})"))
        for line in why["narrative"][:4]:
            print("      " + line)
        print(paint("d", "      " + str(why["what_would_flip_it"])[:230]))

        print(paint("b", "\n━━ Open issues the agent should raise ━━"))
        q = await call(session, "review_queue", {})
        for it in q["needs_review"]:
            print(paint("y", f"      review   {it['entity']} · {it['attribute']} = {it['value']}  ({it['reason']})"))
        for it in q["open_disputes"]:
            print(paint("y", f"      dispute  {it['entity']} · {it['attribute']} = {it['value']}"))
        if use_ui:
            print(
                paint(
                    "g", "\nDone. Start `python -m memorymesh serve` and open http://127.0.0.1:8765 to see this memory."
                )
            )


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    asyncio.run(run("--ui" in sys.argv))


if __name__ == "__main__":
    main()
