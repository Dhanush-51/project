"""'What would flip this?': the cheapest evidence that would change the current belief.

Pure what-if analysis: a hypothetical contradicting report is scored by the engine's own `_score`, so the answer
cannot drift from what ingest would really do. Nothing is written to the mesh.
"""

from __future__ import annotations

import copy
from datetime import datetime
from typing import Any, Dict, List, Optional

from memorymesh.core.engine import MemoryMesh
from memorymesh.core.models import ACTIVE, Evidence, Memory
from memorymesh.core.schema import pretty_attr, spec_for

PROBE = "?probe"  # throwaway source name used only on a scratch copy
MARKERS = {"plain": None, "change": "change"}


def _outcome(mesh: MemoryMesh, target: Memory, trust: float, marker: Optional[str], at: datetime) -> str:
    """What ingest would decide if a source of this trust contradicted `target` right now."""
    scratch = copy.copy(mesh)  # shares state; only the registry differs, and we never mutate shared dicts
    scratch.sources = copy.deepcopy(mesh.sources)
    scratch.sources.register(PROBE, trust)
    challenger = Memory(
        "?cf",
        target.subject,
        target.attribute,
        "?alternative",
        list(target.context),
        at,
        None,
        at,
        ACTIVE,
        [Evidence(PROBE, at, "hypothetical report")],
        [],
        None,
        marker,
        "present",
    )
    score, _, _ = scratch._score(challenger, target, at)
    if score >= mesh.p.replace_t:
        return "REPLACE"
    if score <= mesh.p.reject_t:
        return "REJECT"
    return "DISPUTE"


def _min_trust(mesh, target, marker, at, want: str) -> Optional[float]:
    """Smallest source trust (to 0.01) whose report reaches `want` (DISPUTE or REPLACE); None if unreachable."""
    order = {"REJECT": 0, "DISPUTE": 1, "REPLACE": 2}
    lo, hi = 0.01, 0.99
    if order[_outcome(mesh, target, hi, marker, at)] < order[want]:
        return None
    if order[_outcome(mesh, target, lo, marker, at)] >= order[want]:
        return lo
    while hi - lo > 0.01:
        mid = (lo + hi) / 2
        if order[_outcome(mesh, target, mid, marker, at)] >= order[want]:
            hi = mid
        else:
            lo = mid
    return round(hi, 2)


def counterfactual(mesh: MemoryMesh, mem_id: str, at: Optional[datetime] = None) -> Dict[str, Any]:
    m = mesh.memories.get(mem_id)
    at = at or mesh.now()
    base = {"memory_id": mem_id, "applicable": False}
    if m is None:
        return {**base, "reason": "unknown memory"}
    if m.status != ACTIVE or mesh.state_of(m, at) != "current":
        return {
            **base,
            "reason": f"only a current, undisputed belief can be flipped (this one is {mesh.state_of(m, at)})",
        }
    if spec_for(m.attribute).cardinality != "one":
        return {**base, "reason": "multi-valued attribute: new values are added alongside, not instead"}

    thresholds: Dict[str, Dict[str, Optional[float]]] = {}
    for outcome in ("DISPUTE", "REPLACE"):
        thresholds[outcome] = {k: _min_trust(mesh, m, mk, at, outcome) for k, mk in MARKERS.items()}
    sources = sorted(mesh.sources.sources.values(), key=lambda s: -s.trust)

    def who(outcome: str, kind: str) -> List[str]:
        t = thresholds[outcome][kind]
        return [] if t is None else [s.name for s in sources if s.trust >= t][:5]

    parts = []
    for outcome, verb in (("DISPUTE", "open a dispute"), ("REPLACE", "replace it")):
        for kind, label in (("plain", "a plain contradicting report"), ("change", "an explicit change report")):
            t = thresholds[outcome][kind]
            if t is None:
                parts.append(f"no single source can {verb} with {label}")
            else:
                names = who(outcome, kind)
                parts.append(
                    f"{label} from a source with trust ≥ {t:.2f} would {verb}"
                    + (f" ({', '.join(names)})" if names else "")
                )
    name = f"{mesh.display(m.subject)} · {pretty_attr(m.attribute)} = {m.value}"
    return {
        "memory_id": mem_id,
        "applicable": True,
        "belief": name,
        "confidence": round(mesh.conf(m, at), 3),
        "thresholds": {
            "dispute": thresholds["DISPUTE"],
            "replace": thresholds["REPLACE"],
        },
        "sources": {f"{o.lower()}_{k}": who(o, k) for o in ("DISPUTE", "REPLACE") for k in ("plain", "change")},
        "summary": f"{name} is safe against anything weaker than: " + "; ".join(parts) + ".",
        "caveat": "Threshold = minimum source trust at which a single, dated-now report with a different value "
        "would trigger the outcome. Corroboration from several sources lowers the bar further.",
    }
