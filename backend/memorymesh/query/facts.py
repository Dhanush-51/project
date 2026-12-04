"""Serialising memories into answer facts."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict

from memorymesh.core.calibration import probability
from memorymesh.core.engine import MemoryMesh
from memorymesh.core.models import ACTIVE, DISPUTED, Memory, iso
from memorymesh.core.schema import pretty_attr


def fact_dict(mesh: MemoryMesh, m: Memory, at: datetime) -> Dict[str, Any]:
    return {
        "id": m.id,
        "value": m.value,
        "attribute": m.attribute,
        "pretty_attribute": pretty_attr(m.attribute),
        "confidence": round(mesh.conf(m, at), 3),
        "probability": round(probability(mesh.conf(m, at)), 3),
        "state": mesh.state_of(m, at),
        "status": m.status,
        "valid_from": iso(m.valid_from),
        "valid_to": iso(m.valid_to),
        "context": m.context,
        "stale": mesh.freshness(m, at) < 0.6,
        "review": m.review,
        "note": m.note,
        "sources": [
            {
                "name": e.source,
                "trust": round(mesh.sources.trust(e.source), 2),
                "observed_at": iso(e.observed_at),
                "text": e.text,
            }
            for e in m.evidence
            if e.kind == "assert"
        ],
    }


def band(c: float) -> str:
    return "high" if c >= 0.8 else "medium" if c >= 0.5 else "low"


def holds(m: Memory, t: datetime) -> bool:
    return (
        m.status in (ACTIVE, DISPUTED)
        and (m.valid_from is None or m.valid_from <= t)
        and (m.valid_to is None or m.valid_to > t)
    )
