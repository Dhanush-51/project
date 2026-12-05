from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Set

from memorymesh.core.models import ACTIVE, DISPUTED, FLAG, INVALIDATED, RESOLVE, RETRACT, Evidence, Memory, iso


class ReviewMixin:
    """Truth-maintenance: dependency propagation and the human review queue."""

    def _propagate(self, changed: Memory, why: str, at: datetime, source: str, seen: Optional[Set[str]] = None):
        seen = seen if seen is not None else {changed.id}
        for did in list(self._dependents.get(changed.id, ())):
            d = self.memories[did]
            if d.id not in seen and d.status in (ACTIVE, DISPUTED):
                seen.add(d.id)
                d.review = {"premise": changed.id, "reason": why, "since": iso(at)}
                self._log(
                    FLAG,
                    self._label(d.subject, d.attribute, d.value),
                    source,
                    at,
                    d.id,
                    [changed.id],
                    [
                        f"depends on {changed.id} ({self._label(changed.subject, changed.attribute, changed.value)}), "
                        f"which no longer holds: {why}",
                        "confidence ×0.7 until a human/source re-confirms it",
                    ],
                )
                self._propagate(d, f"upstream premise {changed.id} changed", at, source, seen)

    def resolve_review(self, mem_id: str, keep: bool, source: str = "reviewer") -> Memory:
        start = len(self.decisions)
        m = self._resolve_review_core(mem_id, keep, source)
        self._trace_step(start)
        return m

    def _resolve_review_core(self, mem_id: str, keep: bool, source: str = "reviewer") -> Memory:
        m = self.memories[mem_id]
        at = self.now()
        if keep:
            m.review = None
            m.evidence.append(Evidence(source, at, "re-confirmed after premise change", 1.0))
            self._log(
                RESOLVE,
                self._label(m.subject, m.attribute, m.value),
                source,
                at,
                m.id,
                [],
                ["review cleared: dependent fact re-confirmed"],
            )
        else:
            m.status, m.valid_to, m.review = INVALIDATED, at, None
            m.note = "invalidated in review after premise change"
            self._log(
                RETRACT,
                self._label(m.subject, m.attribute, m.value),
                source,
                at,
                m.id,
                [],
                ["dependent fact invalidated in review"],
            )
            self._propagate(m, "invalidated in review", at, source)
        return m

    def review_queue(self) -> List[Memory]:
        return [m for m in self.memories.values() if m.review and m.status in (ACTIVE, DISPUTED)]
