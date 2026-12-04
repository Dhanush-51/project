"""Provenance explanation for one memory."""

from __future__ import annotations

from typing import Any, Dict

from memorymesh.core.engine import MemoryMesh
from memorymesh.core.schema import pretty_attr
from memorymesh.query.counterfactual import counterfactual


def explain(mesh: MemoryMesh, mem_id: str) -> Dict[str, Any]:
    m = mesh.memories[mem_id]
    now = mesh.now()
    decs = [d.to_dict() for d in mesh.decisions if d.memory_id == mem_id or mem_id in d.targets]
    rel = [e for e in mesh.edges if e["src"] == mem_id or e["dst"] == mem_id]
    lines = [
        f"{mesh.display(m.subject)} · {pretty_attr(m.attribute)} = {m.value} "
        f"[{mesh.state_of(m, now)}, confidence {mesh.conf(m, now):.2f}]"
    ]
    for e in m.evidence:
        lines.append(
            f"{'+' if e.kind == 'assert' else '−'} {e.source} (trust {mesh.sources.trust(e.source):.2f}) "
            f"on {e.observed_at.date()}: “{e.text}”"
        )
    if m.note:
        lines.append(f"note: {m.note}")
    for p in m.depends_on:
        pm = mesh.memories.get(p)
        if pm:
            lines.append(
                f"depends on {p}: {mesh.display(pm.subject)} {pretty_attr(pm.attribute)} = {pm.value} "
                f"[{mesh.state_of(pm, now)}]"
            )
    if m.review:
        lines.append(f"⚠ needs review: {m.review['reason']}")
    for d in decs:
        lines.append(f"decision {d['id']} {d['action']}: " + " | ".join(d["reasons"]))
    return {
        "memory": m.to_dict(),
        "confidence": round(mesh.conf(m, now), 3),
        "state": mesh.state_of(m, now),
        "decisions": decs,
        "relations": rel,
        "narrative": lines,
        "counterfactual": counterfactual(mesh, mem_id),
    }
