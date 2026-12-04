"""Source provenance: each source has a Beta-distributed reliability that learns from outcomes."""

from __future__ import annotations

from typing import Any, Dict

PRIOR_STRENGTH = 4.0


class Source:
    def __init__(self, name: str, prior: float = 0.6, kind: str = "unknown"):
        self.name, self.kind, self.prior = name, kind, prior
        self.alpha = prior * PRIOR_STRENGTH
        self.beta = (1 - prior) * PRIOR_STRENGTH
        self.confirmed = 0.0
        self.contradicted = 0.0

    @property
    def trust(self) -> float:
        return self.alpha / (self.alpha + self.beta)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "prior": self.prior,
            "alpha": self.alpha,
            "beta": self.beta,
            "trust": round(self.trust, 3),
            "confirmed": self.confirmed,
            "contradicted": self.contradicted,
        }

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> Source:
        s = Source(d["name"], d.get("prior", 0.6), d.get("kind", "unknown"))
        s.alpha, s.beta = d["alpha"], d["beta"]
        s.confirmed, s.contradicted = d.get("confirmed", 0), d.get("contradicted", 0)
        return s


class SourceRegistry:
    def __init__(self, default_prior: float = 0.6):
        self.default_prior = default_prior
        self.sources: Dict[str, Source] = {}

    def register(self, name: str, trust: float, kind: str = "unknown") -> Source:
        s = Source(name, trust, kind)
        self.sources[name] = s
        return s

    def get(self, name: str) -> Source:
        if name not in self.sources:
            self.sources[name] = Source(name, self.default_prior)
        return self.sources[name]

    def trust(self, name: str) -> float:
        return self.get(name).trust

    def reward(self, name: str, amount: float = 1.0) -> None:
        s = self.get(name)
        s.alpha += amount
        s.confirmed += amount

    def penalize(self, name: str, amount: float = 1.0) -> None:
        s = self.get(name)
        s.beta += amount
        s.contradicted += amount

    def to_dict(self):
        return [s.to_dict() for s in self.sources.values()]

    @staticmethod
    def from_list(items) -> SourceRegistry:
        r = SourceRegistry()
        for d in items:
            r.sources[d["name"]] = Source.from_dict(d)
        return r
