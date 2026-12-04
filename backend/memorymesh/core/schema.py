"""Attribute registry: cardinality, volatility (half-life) and retrieval keywords."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, Tuple


@dataclass(frozen=True)
class AttrSpec:
    cardinality: str = "one"  # "one": a new value competes; "many": values coexist
    half_life_days: float = 365.0  # how fast an unconfirmed belief goes stale
    keywords: Tuple[str, ...] = ()


SPECS: Dict[str, AttrSpec] = {
    "location": AttrSpec(
        "one", 730, ("where", "live", "based", "located", "location", "city", "reside", "hosted", "office")
    ),
    "employer": AttrSpec("one", 1095, ("work", "employer", "company", "job", "employed", "employee")),
    "role": AttrSpec("one", 730, ("role", "title", "position", "job", "do")),
    "owner": AttrSpec("one", 365, ("owner", "own", "manage", "manager", "responsible", "maintainer", "maintain")),
    "status": AttrSpec("one", 2, ("status", "state", "up", "down", "online", "offline", "healthy", "running")),
    "port": AttrSpec("one", 365, ("port", "listen")),
    "email": AttrSpec("one", 730, ("email", "mail", "contact")),
    "ip_address": AttrSpec("one", 180, ("ip", "address")),
    "platform": AttrSpec("one", 365, ("platform", "run", "hosted", "orchestrator", "migrate", "stack")),
    "uses": AttrSpec("many", 365, ("use", "uses", "using", "run", "runs", "tool", "tools", "depend")),
    "version": AttrSpec("one", 365, ("version",)),
}
DEFAULT = AttrSpec("one", 365.0)


@lru_cache(maxsize=8192)
def spec_for(attr: str) -> AttrSpec:
    if attr.startswith("opinion:"):
        return AttrSpec("one", 180, ("like", "likes", "dislike", "prefer", "opinion", "feel", "think"))
    if attr.endswith("_version"):
        fam = tuple(attr[: -len("_version")].split("_"))
        return AttrSpec("one", 365, ("version",) + fam)
    return SPECS.get(attr, DEFAULT)


def pretty_attr(attr: str) -> str:
    if attr.startswith("opinion:"):
        return "opinion of " + attr.split(":", 1)[1]
    if attr.endswith("_version"):
        return attr[:-8].replace("_", " ").title().replace("Python", "Python") + " version"
    return attr.replace("_", " ")
