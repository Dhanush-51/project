"""Small pure helpers shared by the engine mixins."""

from __future__ import annotations

import re
from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def overlap(af, at, bf, bt) -> bool:
    return (at is None or bf is None or at > bf) and (bt is None or af is None or bt > af)


def compat(old: str, new: str) -> str:
    """Relation of two normalised values: equal | refines (new more specific) | generalizes | other."""
    if old == new:
        return "equal"
    to, tn = [t for t in re.split(r"[.\s,/-]+", old) if t], [t for t in re.split(r"[.\s,/-]+", new) if t]
    if not to or not tn:
        return "other"
    if len(to) < len(tn) and tn[: len(to)] == to:
        return "refines"
    if len(tn) < len(to) and to[: len(tn)] == tn:
        return "generalizes"
    if all(t.isalpha() for t in to + tn):
        if set(to) < set(tn):
            return "refines"
        if set(tn) < set(to):
            return "generalizes"
    return "other"
