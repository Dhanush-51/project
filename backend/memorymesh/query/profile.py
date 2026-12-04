"""'Tell me about X': every current fact with health indicators."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from memorymesh.core.engine import MemoryMesh
from memorymesh.core.models import ACTIVE, DISPUTED, Memory, iso
from memorymesh.query.facts import fact_dict, holds


def profile(mesh: MemoryMesh, subj: str, at: datetime, context: Optional[List[str]] = None) -> Dict[str, Any]:
    """Everything currently believed about an entity, with health indicators."""
    name = mesh.display(subj)
    groups: Dict[Tuple[str, Tuple[str, ...]], List[Memory]] = {}
    for m in mesh.memories_of(subj):
        groups.setdefault((m.attribute, tuple(sorted(m.context))), []).append(m)
    facts, n_disp, n_stale, n_rev = [], 0, 0, 0
    for (attr, ctx), ms in sorted(groups.items()):
        cur = sorted([m for m in ms if holds(m, at)], key=lambda m: -mesh.conf(m, at))
        if not cur:
            continue
        ended = sum(1 for m in ms if m.status == ACTIVE and m.valid_to is not None and m.valid_to <= at)
        for m in cur:
            f = fact_dict(mesh, m, at)
            f["history_count"] = ended
            facts.append(f)
            n_disp += m.status == DISPUTED
            n_stale += f["stale"]
            n_rev += bool(m.review)
    facts.sort(key=lambda f: (f["context"] != [], f["pretty_attribute"]))
    lines = []
    for f in facts[:10]:
        tag = f" [{', '.join(f['context'])}]" if f["context"] else ""
        flag = "⚠" if (f["state"] == "disputed" or f["stale"] or f["review"]) else ""
        lines.append(f"{f['pretty_attribute']}{tag}: {f['value']} ({f['confidence']:.2f}){flag}")
    health = [f"{n} {w}" for n, w in ((n_disp, "disputed"), (n_stale, "stale"), (n_rev, "need review")) if n]
    summary = f"{name}: {len(facts)} current fact{'s' if len(facts) != 1 else ''}" + (
        f" — {', '.join(health)}" if health else " — all healthy"
    )
    answer = summary + ("\n" if lines else "") + "; ".join(lines) + ("." if lines else "")
    caveats = [
        {"kind": k, "text": f"{n} {w}"}
        for k, n, w in (
            ("conflict", n_disp, "disputed"),
            ("stale", n_stale, "stale"),
            ("needs_review", n_rev, "need review"),
        )
        if n
    ]
    return {
        "kind": "profile",
        "question": f"profile of {name}",
        "subject": subj,
        "subject_name": name,
        "at": iso(at),
        "context": [],
        "facts": facts,
        "history": [],
        "other_contexts": [],
        "rejected": [],
        "attribute": None,
        "answer": answer,
        "summary": summary,
        "caveats": caveats,
        "confidence": None,
        "probability": None,
    }
