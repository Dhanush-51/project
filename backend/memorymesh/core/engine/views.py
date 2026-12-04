from __future__ import annotations

from typing import Any, Dict

from memorymesh.core.models import iso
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
