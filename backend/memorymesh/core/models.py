"""Core data structures for MemoryMesh."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property
from typing import Any, Dict, List, Optional

# Belief status (what we *believe* about a memory). "historical" / "current" /
# "planned" are *derived* from the validity interval, not stored.
ACTIVE = "active"  # believed true (within its validity interval)
DISPUTED = "disputed"  # competes with another hypothesis; neither wins yet
REJECTED = "rejected"  # quarantined: contradicted by stronger evidence
INVALIDATED = "invalidated"  # was never true (explicit correction)

# Decision actions
NEW, REINFORCE, REPLACE, MODIFY, COEXIST = "NEW", "REINFORCE", "REPLACE", "MODIFY", "COEXIST"
REJECT, DISPUTE, RETRACT, BACKFILL = "REJECT", "DISPUTE", "RETRACT", "BACKFILL"
RESOLVE, FLAG, NOOP, UNPARSED = "RESOLVE", "FLAG", "NOOP", "UNPARSED"


def iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat(timespec="seconds") if dt else None


def parse_iso(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    if isinstance(s, datetime):
        return s
    s = s.strip().replace("Z", "")
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M", "%Y/%m/%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(s, fmt)
            except ValueError:
                pass
    raise ValueError(f"unrecognised timestamp: {s!r}")


def canon(name: str) -> str:
    """Canonical key for an entity name."""
    s = name.lower().strip()
    s = re.sub(r"^(the|our|a|an)\s+", "", s)
    s = re.sub(r"'s$", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return s.strip()


_BYTES = {"b": 1, "kb": 1024, "mb": 1024**2, "gb": 1024**3, "tb": 1024**4}
_SECS = {
    "ms": 0.001,
    "s": 1,
    "sec": 1,
    "secs": 1,
    "second": 1,
    "seconds": 1,
    "min": 60,
    "mins": 60,
    "minute": 60,
    "minutes": 60,
    "h": 3600,
    "hr": 3600,
    "hrs": 3600,
    "hour": 3600,
    "hours": 3600,
}
_QTY = re.compile(r"^(\d+(?:\.\d+)?)\s*([a-z]+)$")
_STATUS = {"online": "up", "healthy": "up", "running": "up", "offline": "down", "unhealthy": "down", "stopped": "down"}


def norm_value(v: str, attr: Optional[str] = None) -> str:
    """Canonical comparison form: case/article/space-insensitive, units converted
    ("32768 MB" == "32 GB", "90 s" == "1.5 min"), status synonyms merged ("online" == "up")."""
    s = v.lower().strip().rstrip(".,;")
    s = re.sub(r"^(the|a|an|our)\s+", "", s)
    s = re.sub(r"^v(?=\d)", "", s)
    s = re.sub(r"(?<=\d)\s+(?=[a-z]{1,3}$)", "", s)  # "32 GB" == "32GB"
    s = re.sub(r"\s+", " ", s)
    m = _QTY.match(s)
    if m:
        num, unit = float(m.group(1)), m.group(2)
        if unit in _BYTES:
            return f"{num * _BYTES[unit] / 1024**3:.6g}gb"
        if unit in _SECS:
            return f"{num * _SECS[unit]:.6g}s"
    if attr == "status":
        return _STATUS.get(s, s)
    return s


def logit(p: float) -> float:
    p = min(0.98, max(0.02, p))
    return math.log(p / (1 - p))


@dataclass
class Evidence:
    source: str
    observed_at: datetime
    text: str
    certainty: float = 1.0
    kind: str = "assert"  # assert | retract

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "observed_at": iso(self.observed_at),
            "text": self.text,
            "certainty": self.certainty,
            "kind": self.kind,
        }

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> Evidence:
        return Evidence(
            d["source"], parse_iso(d["observed_at"]), d["text"], d.get("certainty", 1.0), d.get("kind", "assert")
        )


@dataclass
class Memory:
    id: str
    subject: str  # canonical entity key
    attribute: str
    value: str
    context: List[str] = field(default_factory=list)
    valid_from: Optional[datetime] = None
    valid_to: Optional[datetime] = None
    recorded_at: Optional[datetime] = None  # transaction time
    status: str = ACTIVE
    evidence: List[Evidence] = field(default_factory=list)
    depends_on: List[str] = field(default_factory=list)
    review: Optional[Dict[str, Any]] = None  # set when a premise changed
    marker: Optional[str] = None  # change | correction | now
    tense: str = "present"
    note: str = ""  # why it holds this status

    @cached_property
    def nvalue(self) -> str:
        return norm_value(self.value, self.attribute)

    @property
    def text(self) -> str:
        return f"{self.subject} {self.attribute.replace('_', ' ')} {self.value}"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "subject": self.subject,
            "attribute": self.attribute,
            "value": self.value,
            "context": self.context,
            "valid_from": iso(self.valid_from),
            "valid_to": iso(self.valid_to),
            "recorded_at": iso(self.recorded_at),
            "status": self.status,
            "evidence": [e.to_dict() for e in self.evidence],
            "depends_on": self.depends_on,
            "review": self.review,
            "marker": self.marker,
            "tense": self.tense,
            "note": self.note,
        }

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> Memory:
        return Memory(
            d["id"],
            d["subject"],
            d["attribute"],
            d["value"],
            d.get("context", []),
            parse_iso(d.get("valid_from")),
            parse_iso(d.get("valid_to")),
            parse_iso(d.get("recorded_at")),
            d.get("status", ACTIVE),
            [Evidence.from_dict(e) for e in d.get("evidence", [])],
            d.get("depends_on", []),
            d.get("review"),
            d.get("marker"),
            d.get("tense", "present"),
            d.get("note", ""),
        )


@dataclass
class Decision:
    id: str
    action: str
    text: str  # the input sentence / claim summary
    source: str
    at: datetime
    memory_id: Optional[str] = None
    targets: List[str] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)
    scores: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "action": self.action,
            "text": self.text,
            "source": self.source,
            "at": iso(self.at),
            "memory_id": self.memory_id,
            "targets": self.targets,
            "reasons": self.reasons,
            "scores": self.scores,
        }

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> Decision:
        return Decision(
            d["id"],
            d["action"],
            d["text"],
            d["source"],
            parse_iso(d["at"]),
            d.get("memory_id"),
            d.get("targets", []),
            d.get("reasons", []),
            d.get("scores", {}),
        )


@dataclass
class Claim:
    """What the extractor pulls out of a sentence, before it meets memory."""

    subject: str
    attribute: str
    value: str
    negated: bool = False
    tense: str = "present"  # present | past | future
    valid_from: Optional[datetime] = None
    valid_to: Optional[datetime] = None
    explicit_from: bool = False
    implicit_end: bool = False  # "previously ..." with no date
    marker: Optional[str] = None  # change | correction | now
    prior_value: Optional[str] = None
    context: List[str] = field(default_factory=list)
    certainty: float = 1.0
    premise: Optional[Claim] = None  # "... because <premise>"
    sentence: str = ""

    def summary(self) -> str:
        neg = "NOT " if self.negated else ""
        return f"{self.subject} · {self.attribute} = {neg}{self.value}"
