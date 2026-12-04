from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Tuple

from memorymesh.core.models import Memory


class ScoringMixin:
    """The conflict score: recency + change-language + trust gap."""

    def _score(self, n: Memory, e: Memory, at: datetime) -> Tuple[float, Dict[str, float], List[str]]:
        reasons = []
        if n.tense == "past":
            time_t = 0.0
            reasons.append("new claim is about the past; it cannot outrank a current belief on recency")
        elif e.valid_from is None or n.valid_from is None:
            time_t = self.p.newer
            reasons.append("existing belief has no known start; treating new claim as newer")
        else:
            dt = n.valid_from - e.valid_from
            if dt > self.tol:
                time_t = self.p.newer
                reasons.append(f"new claim is newer by {dt.days} d")
            elif dt < -self.tol:
                time_t = self.p.older
                reasons.append(f"new claim is OLDER than the existing belief by {abs(dt.days)} d")
            else:
                time_t = 0.0
                reasons.append("both claims are simultaneous; recency cannot decide")
        mark_t = self.p.marker_bonus(n.marker)
        if mark_t:
            reasons.append(f"explicit '{n.marker}' language (+{mark_t})")
        cn, ce = self.conf(n, at), self.conf(e, at)
        sn, se = self.support(n, at), self.support(e, at)
        trust_t = sn - se
        reasons.append(f"evidence strength: new {cn:.2f} vs existing {ce:.2f} (Δsupport {trust_t:+.2f} nats)")
        s = time_t + mark_t + trust_t
        return (
            s,
            {"time": round(time_t, 2), "marker": mark_t, "trust": round(trust_t, 2), "score": round(s, 2)},
            reasons,
        )
