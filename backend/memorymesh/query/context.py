"""LLM-ready context block: what an agent should (and should not) assert, within a token budget.

Warnings come first (disputes, stale or needs-review facts), then confident current facts, then recent history.
The text is plain Markdown so it can be pasted into any system prompt; `facts` carries the same data structured.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from memorymesh.core.calibration import probability
from memorymesh.core.engine import MemoryMesh
from memorymesh.core.models import ACTIVE, DISPUTED, INVALIDATED, parse_iso
from memorymesh.query.facts import holds
from memorymesh.query.lookup import find_subject

RULES = (
    "How to use this memory: state current, confident facts plainly. Hedge anything marked STALE. "
    "Never assert a DISPUTED value as true - say it is contested. Past values are history, not the present."
)


def _tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _best_source(mesh: MemoryMesh, m) -> str:
    asserts = [e for e in m.evidence if e.kind == "assert"]
    if not asserts:
        return "unknown"
    return max(asserts, key=lambda e: mesh.sources.trust(e.source)).source


def _entity_block(mesh: MemoryMesh, subj: str, at: datetime) -> Tuple[List[Tuple[int, str, Dict[str, Any]]], str]:
    """Lines for one entity as (priority, text, structured). Lower priority number = more important."""
    name = mesh.display(subj)
    groups: Dict[Tuple[str, Tuple[str, ...]], list] = {}
    for m in mesh.memories_of(subj):
        groups.setdefault((m.attribute, tuple(sorted(m.context))), []).append(m)
    out: List[Tuple[int, str, Dict[str, Any]]] = []
    for (attr, ctx), ms in sorted(groups.items()):
        label = attr.replace("_", " ") + (f" [{', '.join(ctx)}]" if ctx else "")
        live = [m for m in ms if holds(m, at)]
        disputed = [m for m in live if m.status == DISPUTED]
        if len(disputed) >= 1 and len(live) > 1:
            opts = "; ".join(f"{m.value} ({_best_source(mesh, m)})" for m in live)
            out.append(
                (
                    0,
                    f"- {label}: DISPUTED - {opts}. Do not assert either.",
                    {"entity": name, "attribute": attr, "state": "disputed", "values": [m.value for m in live]},
                )
            )
            continue
        for m in sorted(live, key=lambda m: -mesh.conf(m, at)):
            conf = mesh.conf(m, at)
            prob = probability(conf)
            since = f", since {m.valid_from.date()}" if m.valid_from else ""
            flags, prio = [], 2
            if mesh.freshness(m, at) < 0.6:
                last = max((e.observed_at for e in m.evidence if e.kind == "assert"), default=None)
                flags.append(f"STALE: last confirmed {last.date()}" if last else "STALE")
                prio = 1
            if m.review:
                flags.append(f"needs review: {m.review.get('reason', 'premise changed')}")
                prio = 1
            band = "high" if conf >= 0.8 else "medium" if conf >= 0.5 else "low"
            tail = f" [{'; '.join(flags)}]" if flags else ""
            out.append(
                (
                    prio,
                    f"- {label}: {m.value} ({band} confidence {conf:.2f}{since}; per {_best_source(mesh, m)}){tail}",
                    {
                        "entity": name,
                        "attribute": attr,
                        "value": m.value,
                        "confidence": round(conf, 3),
                        "probability": round(prob, 3),
                        "state": "stale" if flags and flags[0].startswith("STALE") else "current",
                        "memory_id": m.id,
                    },
                )
            )
        for m in [m for m in ms if m.status == INVALIDATED][-2:]:
            out.append(
                (
                    2,
                    f"- {label} (corrected): {m.value} was WRONG - it was never true, so do not report it as history",
                    {"entity": name, "attribute": attr, "value": m.value, "state": "corrected", "memory_id": m.id},
                )
            )
        past = sorted(
            (m for m in ms if m.status == ACTIVE and m.valid_to is not None and m.valid_to <= at),
            key=lambda m: m.valid_to,
        )[-2:]
        for m in past:
            out.append(
                (
                    3,
                    f"- {label} (past): {m.value}, until {m.valid_to.date()}",
                    {"entity": name, "attribute": attr, "value": m.value, "state": "historical", "memory_id": m.id},
                )
            )
    return out, name


def build_context(
    mesh: MemoryMesh,
    question: Optional[str] = None,
    entity: Optional[str] = None,
    max_tokens: int = 400,
    as_of: Optional[str] = None,
) -> Dict[str, Any]:
    at = parse_iso(as_of) if as_of else mesh.now()
    subjects: List[str] = []
    focus = find_subject(mesh, entity) if entity else None
    focus = focus or (find_subject(mesh, question) if question else None)
    if focus:
        subjects = [focus]
    else:  # no entity named: most contested / richest entities first

        def weight(s: str) -> Tuple[int, int]:
            ms = mesh.memories_of(s)
            return (-sum(1 for m in ms if m.status == DISPUTED or m.review), -len(ms))

        subjects = sorted(mesh.entities, key=weight)

    blocks = []
    for s in subjects:
        lines, name = _entity_block(mesh, s, at)
        if lines:
            blocks.append((name, lines))

    header = f"## Memory context (as of {at.date()})\n{RULES}\n"
    budget = max_tokens - _tokens(header) - 14  # reserve room for the 'omitted' note
    kept: Dict[str, List[str]] = {}
    facts: List[Dict[str, Any]] = []
    omitted = 0
    # global priority order across entities: warnings first, then facts, then history
    flat = sorted(
        ((p, i, name, text, data) for i, (name, ls) in enumerate(blocks) for p, text, data in ls),
        key=lambda x: (x[0], x[1]),
    )
    for p, _, name, text, data in flat:
        cost = _tokens(text) + (_tokens(name) + 2 if name not in kept else 0)
        if budget - cost < 0:
            omitted += 1
            continue
        budget -= cost
        kept.setdefault(name, []).append((p, text))
        facts.append(data)
    body = []
    for name, ls in kept.items():
        body.append(f"### {name}")
        body.extend(t for _, t in sorted(ls, key=lambda x: x[0]))
    text = header + "\n".join(body)
    if omitted:
        text += f"\n(+{omitted} lower-priority line{'s' if omitted != 1 else ''} omitted for budget)"
    if not body:
        text += "\n(no memories yet)"
    return {
        "text": text,
        "approx_tokens": _tokens(text),
        "max_tokens": max_tokens,
        "as_of": at.isoformat(timespec="seconds"),
        "entities": list(kept),
        "facts": facts,
        "omitted": omitted,
    }
