"""Tunable decision parameters (hand-set defaults; see `memorymesh.tune` for data-driven tuning)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, Dict, Optional


@dataclass
class Params:
    replace_t: float = 1.0  # score >= this  -> new claim supersedes the old belief
    reject_t: float = -0.6  # score <= this  -> new claim is quarantined
    newer: float = 1.1  # recency bonus for a strictly newer claim
    older: float = -2.0  # penalty for a claim older than the belief it contradicts
    marker_change: float = 2.0  # "migrated", "moved", "no longer" ...
    marker_correction: float = 2.5
    marker_now: float = 0.7
    dispute_gap: float = 1.0  # Δlogit needed to settle a dispute
    review_penalty: float = 0.7  # confidence multiplier while a premise is in doubt
    future_certainty: float = 0.7
    tol_hours: float = 1.0  # claims closer than this count as simultaneous
    half_life_days: float = 0.0  # >0 overrides every attribute's half-life (experiments)
    evidence_decay: bool = True  # discount each piece of evidence by its own age: weight × exp(-λ·age)
    learn_volatility: bool = True  # estimate λ (change rate) per attribute from observed changes
    vol_prior_days: float = 365.0  # pseudo-exposure given to the schema's prior half-life
    llr_support: bool = False  # EXPERIMENTAL: compare by log-likelihood-ratio support. Measured worse than noisy-OR on
    # the held-out simulation and breaks a scenario, so it is off by default
    max_alternatives: int = 12  # cap on the 'other plausible values' count used by the LLR model
    promote_gap: float = 0.4  # Δlogit by which a rejected hypothesis must lead to overtake the belief
    fuzzy_entities: bool = True  # merge typo-level / abbreviation variants of an entity name automatically
    fuzzy_threshold: float = 0.88  # similarity needed for an automatic merge (identifiers must match exactly)

    def marker_bonus(self, marker: Optional[str]) -> float:
        return {"change": self.marker_change, "correction": self.marker_correction, "now": self.marker_now}.get(
            marker or "", 0.0
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(d: Optional[Dict[str, Any]]) -> Params:
        names = {f.name for f in fields(Params)}
        return Params(**{k: v for k, v in (d or {}).items() if k in names})
