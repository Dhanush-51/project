"""Side by side: what a naive memory would believe after the SAME stream of statements, versus MemoryMesh.

Two common designs are reconstructed from the decision log (so no shadow state is stored and nothing can drift):
- **overwrite**: a key-value memory where the last message delivered wins, whatever its source, scope or age;
- **latest**: an append-only log answered by the newest timestamp (it keeps history but cannot weigh sources,
  handle disputes or scopes).
Rows where they disagree with MemoryMesh are the ones to look at; `why` says which MemoryMesh decision explains it.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from memorymesh.core.engine import MemoryMesh
from memorymesh.core.models import (
    ACTIVE,
    BACKFILL,
    COEXIST,
    DISPUTE,
    DISPUTED,
    MODIFY,
    NEW,
    REINFORCE,
    REJECT,
    REPLACE,
    Decision,
    iso,
    norm_value,
    parse_iso,
)
from memorymesh.core.schema import pretty_attr
from memorymesh.query.facts import holds

ARRIVALS = {NEW, REINFORCE, REPLACE, MODIFY, COEXIST, REJECT, DISPUTE, BACKFILL}
Slot = Tuple[str, str]


def naive_views(mesh: MemoryMesh):
    """({slot: (value, decision)} overwrite memory, {slot: [(valid_from, value, decision)]} timestamp log)."""
    kv: Dict[Slot, Tuple[str, Decision]] = {}
    log: Dict[Slot, List[Tuple[datetime, str, Decision]]] = {}
    for d in mesh.decisions:
        m = mesh.memories.get(d.memory_id) if d.memory_id else None
        if m is None or d.action not in ARRIVALS:
            continue
        slot = (m.subject, m.attribute)
        kv[slot] = (m.value, d)  # last delivered wins; scope is ignored
        if not m.context:
            log.setdefault(slot, []).append((m.valid_from or d.at, m.value, d))
    return kv, log


def _why(mesh: MemoryMesh, naive_value: str, d: Optional[Decision], mm_text: str, at: datetime, kind: str) -> str:
    if d is None:
        return f"it has no value, but MemoryMesh knows {mm_text}"
    first = d.reasons[0] if d.reasons else ""
    if d.action == REJECT:
        return f"the last message ({d.source}) said {naive_value}; MemoryMesh rejected it: {first}"
    if d.action == DISPUTE:
        return f"{naive_value} is one side of an unresolved dispute; a single-value memory just picked the latest side"
    if d.action == BACKFILL:
        return f"{naive_value} was older history that arrived late; it is not the current value"
    if d.action == COEXIST:
        return f"{naive_value} applies only in a specific scope; the general value is {mm_text}"
    if kind == "latest":
        return f"newest timestamp is {naive_value} ({d.source}); there is no way to weigh sources or detect conflicts"
    return f"at {at.date()} MemoryMesh believes {mm_text}; a single-value memory only keeps what was said last"


def compare(mesh: MemoryMesh, as_of: Optional[str] = None) -> Dict[str, Any]:
    at = parse_iso(as_of) if as_of else mesh.now()
    kv, log = naive_views(mesh)
    slots = sorted({(m.subject, m.attribute) for m in mesh.memories.values()})
    rows: List[Dict[str, Any]] = []
    history_preserved = 0
    for subj, attr in slots:
        ms = mesh._slot(subj, attr)
        if any(m.status == ACTIVE and m.valid_to is not None and m.valid_to <= at for m in ms):
            history_preserved += 1
        cur = sorted((m for m in ms if not m.context and holds(m, at)), key=lambda m: -mesh.conf(m, at))
        if len(cur) > 1 and any(m.status == DISPUTED for m in cur):
            mm_text = " vs ".join(m.value for m in cur) + " (disputed)"
            mm = {"value": mm_text, "state": "disputed", "confidence": round(mesh.conf(cur[0], at), 3)}
            mm_norm = None
        elif cur:
            mm = {
                "value": cur[0].value,
                "state": mesh.state_of(cur[0], at),
                "confidence": round(mesh.conf(cur[0], at), 3),
            }
            mm_norm = norm_value(cur[0].value, attr)
        else:
            scoped = [m for m in ms if m.context and holds(m, at)]
            mm = {"value": None, "state": "none", "confidence": None, "note": "no general value valid at that time"}
            if scoped:
                mm["note"] = f"only scoped values ({', '.join(sorted({c for m in scoped for c in m.context}))})"
            mm_norm = None
            mm_text = "nothing valid at that time"
        mm_text = mm["value"] or mm_text

        ov_val, ov_dec = kv.get((subj, attr), (None, None))
        cands = [r for r in log.get((subj, attr), []) if r[0] <= at]
        ap_val, ap_dec = max(cands, key=lambda r: r[0])[1:] if cands else (None, None)
        ov_diff = ov_val is not None and (mm_norm is None or norm_value(ov_val, attr) != mm_norm)
        ap_diff = ap_val is not None and (mm_norm is None or norm_value(ap_val, attr) != mm_norm)
        why = []
        if ov_diff:
            why.append("Overwrite: " + _why(mesh, ov_val, ov_dec, mm_text, at, "overwrite"))
        if ap_diff:
            why.append("Latest: " + _why(mesh, ap_val, ap_dec, mm_text, at, "latest"))
        rows.append(
            {
                "entity": mesh.display(subj),
                "attribute": attr,
                "pretty_attribute": pretty_attr(attr),
                "memorymesh": mm,
                "overwrite": {"value": ov_val},
                "latest": {"value": ap_val},
                "differs": {"overwrite": bool(ov_diff), "latest": bool(ap_diff)},
                "why": why,
            }
        )
    rows.sort(key=lambda r: (not (r["differs"]["overwrite"] or r["differs"]["latest"]), r["entity"], r["attribute"]))
    n_ov = sum(r["differs"]["overwrite"] for r in rows)
    n_ap = sum(r["differs"]["latest"] for r in rows)
    return {
        "as_of": iso(at),
        "rows": rows,
        "summary": {
            "slots": len(rows),
            "overwrite_differs": n_ov,
            "latest_differs": n_ap,
            "either_differs": sum(1 for r in rows if r["differs"]["overwrite"] or r["differs"]["latest"]),
            "history_preserved": history_preserved,
        },
        "note": "'Differs' means the naive memory believes something other than MemoryMesh; the stream has no ground "
        "truth, so read the reason before deciding which is right. An overwrite memory cannot answer as-of questions.",
    }
