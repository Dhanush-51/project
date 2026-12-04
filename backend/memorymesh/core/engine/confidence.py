from __future__ import annotations

from datetime import datetime
from typing import Dict, Optional

from memorymesh.core.models import DISPUTED, INVALIDATED, REJECTED, Memory, logit
from memorymesh.core.schema import spec_for


class ConfidenceMixin:
    """Evidence -> confidence: noisy-OR, age decay, learned per-attribute volatility, derived state."""

    def base_conf(self, m: Memory) -> float:
        best: Dict[str, float] = {}
        for e in m.evidence:
            if e.kind == "assert":
                best[e.source] = max(best.get(e.source, 0.0), self.sources.trust(e.source) * e.certainty)
        p = 1.0
        for w in best.values():
            p *= 1 - w
        return 1 - p

    def freshness(self, m: Memory, at: datetime) -> float:
        obs = [e.observed_at for e in m.evidence if e.kind == "assert"]
        if not obs:
            return 1.0
        age = max(0.0, (at - max(obs)).total_seconds() / 86400)
        return max(0.15, 0.5 ** (age / self.half_life(m.attribute)))

    def volatility(self, attr: str) -> float:
        """Estimated change rate λ (per day): Bayesian blend of the schema prior and observed changes."""
        import math

        lam0 = math.log(2) / spec_for(attr).half_life_days
        k = self.p.vol_prior_days
        return (self._vol_changes.get(attr, 0.0) + k * lam0) / (self._vol_exposure.get(attr, 0.0) + k)

    def half_life(self, attr: str) -> float:
        """Days until an unconfirmed belief about `attr` is as likely stale as not (= ln2 / λ)."""
        import math

        if self.p.half_life_days:
            return self.p.half_life_days
        if self.p.learn_volatility and spec_for(attr).cardinality == "one":
            return min(3650.0, max(0.5, math.log(2) / self.volatility(attr)))
        return spec_for(attr).half_life_days

    def _observe(self, subj: str, attr: str, at: datetime) -> None:
        rec = self._seen.get((subj, attr))
        if rec is None:
            self._seen[(subj, attr)] = [at, at]
            return
        grow = 0.0
        if at > rec[1]:
            grow, rec[1] = (at - rec[1]).total_seconds() / 86400, at
        elif at < rec[0]:
            grow, rec[0] = (rec[0] - at).total_seconds() / 86400, at
        if grow:
            self._vol_exposure[attr] = self._vol_exposure.get(attr, 0.0) + grow

    def _vol_change(self, attr: str) -> None:
        self._vol_changes[attr] = self._vol_changes.get(attr, 0.0) + 1.0

    def decayed_conf(self, m: Memory, at: datetime) -> float:
        """Noisy-OR where every piece of evidence is discounted by its own age."""
        hl = self.half_life(m.attribute)
        best: Dict[str, float] = {}
        for e in m.evidence:
            if e.kind == "assert":
                age = max(0.0, (at - e.observed_at).total_seconds() / 86400)
                w = self.sources.trust(e.source) * e.certainty * 0.5 ** (age / hl)
                if w > best.get(e.source, 0.0):
                    best[e.source] = w
        p = 1.0
        for w in best.values():
            p *= 1 - w
        return max(1 - p, 0.15 * self.base_conf(m))

    def support(self, m: Memory, at: datetime) -> float:
        """Evidence in nats for this hypothesis: sum over independent sources of
        LLR = ln( r·(K-1) / (1-r) ), discounted by exp(-λ·age).
        r = source trust × statement certainty; K-1 = number of other plausible values, so two sources
        agreeing on one *specific* value are far stronger than either alone (wrong reports scatter)."""
        if not self.p.llr_support:
            return logit(self.conf(m, at))
        import math

        hl = self.half_life(m.attribute)
        k = min(self.p.max_alternatives, max(2, len(self._values.get(m.attribute, ())))) - 1
        best: Dict[str, float] = {}
        for e in m.evidence:
            if e.kind != "assert":
                continue
            r = min(0.98, max(0.02, self.sources.trust(e.source) * e.certainty))
            age = max(0.0, (at - e.observed_at).total_seconds() / 86400)
            w = max(0.0, math.log(r * k / (1 - r))) * 0.5 ** (age / hl)
            if w > best.get(e.source, 0.0):
                best[e.source] = w
        s = sum(best.values())
        return s * self.p.review_penalty if m.review else s

    def conf(self, m: Memory, at: Optional[datetime] = None) -> float:
        at = at or self.now()
        c = self.decayed_conf(m, at) if self.p.evidence_decay else self.base_conf(m) * self.freshness(m, at)
        return c * self.p.review_penalty if m.review else c

    def state_of(self, m: Memory, at: Optional[datetime] = None) -> str:
        at = at or self.now()
        if m.status in (REJECTED, INVALIDATED, DISPUTED):
            return m.status
        if m.valid_from and m.valid_from > at:
            return "planned"
        if m.valid_to is not None and m.valid_to <= at:
            return "historical"
        return "current"
