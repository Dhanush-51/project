"""'What changed for X since DATE?': typed change feed."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from memorymesh.core.engine import MemoryMesh
from memorymesh.core.models import Memory, iso
from memorymesh.core.schema import pretty_attr
from memorymesh.nlp.extractor import DATE, parse_period
from memorymesh.query.facts import holds
from memorymesh.query.lookup import find_subject


def diff_query(mesh: MemoryMesh, question: str, now: datetime) -> Dict[str, Any]:
    from datetime import timedelta

    periods = [parse_period(m.group(0), now) for m in re.finditer(DATE, question, re.I)]
    periods = [p for p in periods if p]
    t0 = periods[0][0] if periods else now - timedelta(days=30)
    t1 = periods[1][0] if len(periods) > 1 else now
    if t1 < t0:
        t0, t1 = t1, t0
    subj = find_subject(mesh, question)
    return diff(mesh, t0, t1, subj)


def diff(mesh: MemoryMesh, t0: datetime, t1: datetime, subj: Optional[str] = None) -> Dict[str, Any]:
    """What is believed true at t1 vs t0: changed / new / ended facts, with when and who said so."""
    groups: Dict[Tuple[str, str, Tuple[str, ...]], List[Memory]] = {}
    for m in mesh.memories_of(subj) if subj else mesh.memories.values():
        groups.setdefault((m.subject, m.attribute, tuple(sorted(m.context))), []).append(m)
    changes, same = [], 0
    for (sj, attr, ctx), ms in groups.items():
        a = sorted([m for m in ms if holds(m, t0)], key=lambda m: -mesh.conf(m, t0))
        b = sorted([m for m in ms if holds(m, t1)], key=lambda m: -mesh.conf(m, t1))
        va, vb = [m.nvalue for m in a], [m.nvalue for m in b]
        if sorted(va) == sorted(vb):
            same += 1 if va else 0
            continue
        new, old = (b[0] if b else None), (a[0] if a else None)
        kind = "changed" if (a and b) else "new" if b else "ended"
        when = (new.valid_from if new and new.valid_from else None) or (old.valid_to if old else None)
        src = new.evidence[0].source if new else (old.evidence[-1].source if old else "")
        changes.append(
            {
                "subject": mesh.display(sj),
                "attribute": attr,
                "pretty_attribute": pretty_attr(attr),
                "context": list(ctx),
                "kind": kind,
                "from": old.value if old else None,
                "to": new.value if new else None,
                "at": iso(when),
                "source": src,
                "confidence": round(mesh.conf(new, t1), 3) if new else None,
                "id": (new or old).id,
            }
        )
    changes.sort(key=lambda c: c["at"] or "")
    scope = mesh.display(subj) if subj else "all entities"
    head = f"{scope}: {len(changes)} change{'s' if len(changes) != 1 else ''} between {t0.date()} and {t1.date()} ({same} unchanged)"
    lines = [
        f"{c['subject']} · {c['pretty_attribute']}: "
        + (
            f"{c['from']} → {c['to']}"
            if c["kind"] == "changed"
            else f"new: {c['to']}"
            if c["kind"] == "new"
            else f"ended: {c['from']}"
        )
        + (f" ({(c['at'] or '')[:10]}, {c['source']})" if c["at"] else "")
        for c in changes[:12]
    ]
    return {
        "kind": "diff",
        "question": f"changes {t0.date()} → {t1.date()}",
        "subject": subj,
        "subject_name": scope,
        "at": iso(t1),
        "from": iso(t0),
        "context": [],
        "facts": [],
        "changes": changes,
        "history": [],
        "other_contexts": [],
        "rejected": [],
        "attribute": None,
        "summary": head,
        "answer": head + (".\n" + "\n".join(lines) if lines else "."),
        "caveats": [],
        "confidence": None,
    }
