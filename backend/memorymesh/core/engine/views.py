from __future__ import annotations

from typing import Any, Dict, List

from memorymesh.core.models import DISPUTED, INVALIDATED, REJECTED, Memory, iso, parse_iso
from memorymesh.core.schema import pretty_attr


class ViewsMixin:
    """Read models for the API/UI."""

    def snapshot(self) -> Dict[str, Any]:
        now = self.now()
        mems = []
        for m in self.memories.values():
            d = m.to_dict()
            d.update(
                {
                    "display_subject": self.display(m.subject),
                    "pretty_attribute": pretty_attr(m.attribute),
                    "confidence": round(self.conf(m, now), 3),
                    "base_confidence": round(self.base_conf(m), 3),
                    "freshness": round(self.freshness(m, now), 3),
                    "state": self.state_of(m, now),
                    "stale": self.freshness(m, now) < 0.6,
                }
            )
            mems.append(d)
        edges = list(self.edges)
        for m in self.memories.values():
            for p in m.depends_on:
                edges.append({"type": "DEPENDS_ON", "src": m.id, "dst": p, "note": ""})
        return {
            "now": iso(now),
            "entities": [{"key": k, "name": v} for k, v in self.entities.items()],
            "memories": mems,
            "edges": edges,
            "decisions": [d.to_dict() for d in self.decisions[-300:]],
            "decision_counts": dict(self._counts),
            "n_decisions": len(self.decisions),
            "params": self.p.to_dict(),
            "sources": self.sources.to_dict(),
            "review": [m.id for m in self.review_queue()],
        }

    # ------------------------------------------------------------------ replay (step-by-step history)
    def _light(self, m: Memory) -> Dict[str, Any]:
        return {
            "id": m.id,
            "subject": m.subject,
            "display_subject": self.display(m.subject),
            "attribute": m.attribute,
            "pretty_attribute": pretty_attr(m.attribute),
            "value": m.value,
            "context": list(m.context),
            "status": m.status,
            "valid_from": iso(m.valid_from),
            "valid_to": iso(m.valid_to),
            "review": bool(m.review),
            "depends_on": list(m.depends_on),
        }

    def _trace_step(self, start: int) -> None:
        """Record what one operation changed (final state of every memory its decisions touched)."""
        if not self._tracing:
            return
        decs = self.decisions[start:]
        ids: List[str] = []
        for d in decs:
            for i in ([d.memory_id] if d.memory_id else []) + list(d.targets):
                if i in self.memories and i not in ids:
                    ids.append(i)
        self.trace.append(
            {
                "from": start,
                "n": len(self.decisions),
                "edges": len(self.edges),
                "at": iso(decs[-1].at if decs else self.now()),
                "label": decs[0].text if decs else "",
                "patches": [self._light(self.memories[i]) for i in ids],
            }
        )

    def replay_index(self) -> Dict[str, Any]:
        """Slider labels: one per operation, in order."""
        steps = []
        for i, t in enumerate(self.trace):
            decs = self.decisions[t["from"] : t["n"]]
            steps.append(
                {
                    "step": i,
                    "at": t["at"],
                    "label": t["label"],
                    "actions": [d.action for d in decs],
                    "source": decs[0].source if decs else "",
                }
            )
        return {"total": len(self.trace), "steps": steps}

    def replay_state(self, step: int) -> Dict[str, Any]:
        """The graph exactly as it was after operation `step` (0-based), plus that operation's decisions."""
        if not self.trace:
            return {"total": 0, "step": 0, "memories": [], "edges": [], "decisions": [], "at": None}
        step = max(0, min(step, len(self.trace) - 1))
        mems: Dict[str, Dict[str, Any]] = {}
        for t in self.trace[: step + 1]:
            for p in t["patches"]:
                mems[p["id"]] = p
        cur = self.trace[step]
        at = parse_iso(cur["at"])
        out = []
        for p in mems.values():
            vf, vt = parse_iso(p["valid_from"]), parse_iso(p["valid_to"])
            if p["status"] in (REJECTED, INVALIDATED, DISPUTED):
                state = p["status"]
            elif vf and at and vf > at:
                state = "planned"
            elif vt is not None and at and vt <= at:
                state = "historical"
            else:
                state = "current"
            out.append({**p, "state": state})
        ids = set(mems)
        edges = [e for e in self.edges[: cur["edges"]] if e["src"] in ids and e["dst"] in ids]
        for p in mems.values():
            for dep in p["depends_on"]:
                if dep in ids:
                    edges.append({"type": "DEPENDS_ON", "src": p["id"], "dst": dep, "note": ""})
        return {
            "total": len(self.trace),
            "step": step,
            "at": cur["at"],
            "label": cur["label"],
            "memories": out,
            "edges": edges,
            "decisions": [d.to_dict() for d in self.decisions[cur["from"] : cur["n"]]],
            "changed": [p["id"] for p in cur["patches"]],
        }
