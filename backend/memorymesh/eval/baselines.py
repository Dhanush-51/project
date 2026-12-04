"""Deliberately simple baseline memories (same extractor; only the memory logic differs)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional

from memorymesh.core.models import canon, norm_value
from memorymesh.nlp.extractor import RuleExtractor


# --------------------------------------------------------------------------- baselines
class Naive:
    """Overwrite KV ('overwrite') or append-only latest-by-valid-time ('append')."""

    def __init__(self, mode: str):
        self.mode, self.ex = mode, RuleExtractor()
        self.kv: Dict[tuple, str] = {}
        self.log: Dict[tuple, List[tuple]] = defaultdict(list)

    def ingest(self, text: str, at: datetime) -> None:
        claims, _ = self.ex.extract(text, at)
        for c in claims:
            if c.negated:
                continue
            key = (canon(c.subject), c.attribute)
            self.kv[key] = norm_value(c.value)
            self.log[key].append((c.valid_from or at, c.valid_to, norm_value(c.value), c.context))

    def answer(self, subj: str, attr: str, many: bool, at: Optional[datetime]):
        key = (canon(subj), attr)
        if self.mode == "overwrite":
            return self.kv.get(key, "none")
        rows = [r for r in self.log.get(key, []) if not r[3]]  # ignores contexts
        if at:
            rows = [r for r in rows if r[0] <= at and (r[1] is None or r[1] > at)]
        if not rows:
            return "none"
        if many:
            return {r[2] for r in rows}
        return max(rows, key=lambda r: r[0])[2]


# --------------------------------------------------------------------------- runner
