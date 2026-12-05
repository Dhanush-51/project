from __future__ import annotations

import copy
from datetime import datetime
from typing import List, Optional, Set

from memorymesh.core.engine.util import utcnow
from memorymesh.core.models import ACTIVE, REJECTED, REPLACE, UNPARSED, Claim, Decision, canon, parse_iso
from memorymesh.core.schema import spec_for


class PipelineMixin:
    """Public write path: ingest, dry-run preview, and per-claim application."""

    def ingest(
        self,
        text: str = "",
        source: str = "unknown",
        observed_at=None,
        context: Optional[List[str]] = None,
        depends_on: Optional[List[str]] = None,
        claims: Optional[List[Claim]] = None,
    ) -> List[Decision]:
        at = parse_iso(observed_at) if observed_at else self.now()
        if self.clock == "real" and not observed_at:
            at = utcnow()
        self._see(at)
        start = len(self.decisions)
        unparsed: List[str] = []
        if claims is None:
            claims, unparsed = self.extractor.extract(text, at)
        for s in unparsed:
            self._log(UNPARSED, s, source, at, reasons=["no extraction rule matched; nothing stored"])
        for c in claims:
            deps = list(depends_on or [])
            if c.premise:
                pd = self._apply(c.premise, source, at, context, [], c.premise.sentence)
                pm = next((d.memory_id for d in pd if d.memory_id), None)
                if pm:
                    deps.append(pm)
            self._apply(c, source, at, context, deps, c.sentence or text)
        self._trace_step(start)
        return self.decisions[start:]

    def preview(
        self, text: str, source: str = "unknown", observed_at=None, context: Optional[List[str]] = None
    ) -> List[Decision]:
        """Dry run: what WOULD happen if this were ingested? Nothing is committed.

        Instead of copying the whole mesh, only the memories this statement can touch are cloned:
        the affected (entity, attribute) slots plus the transitive closure of their dependents."""
        at = parse_iso(observed_at) if observed_at else self.now()
        claims, _ = self.extractor.extract(text, at)
        keys, raw = set(), set()
        for c in claims:
            for cc in (c, c.premise):
                if cc:
                    keys.add((self._resolve(cc.subject), cc.attribute))
                    raw.add(canon(cc.subject))
        ids: Set[str] = set()
        for k in keys:
            ids.update(self._by_slot.get(k, ()))
        stack = list(ids)
        while stack:
            for d in self._dependents.get(stack.pop(), ()):
                if d not in ids:
                    ids.add(d)
                    stack.append(d)
        subjects = {self.memories[i].subject for i in ids} | {k[0] for k in keys}
        mini = type(self)(self.extractor, copy.deepcopy(self.sources), self.clock, self.p)
        mini.memories = {i: copy.deepcopy(self.memories[i]) for i in ids}
        mini.entities = {k: self.entities[k] for k in subjects if k in self.entities}
        mini.aliases = {a: t for a, t in self.aliases.items() if a in raw}
        mini._sim_now, mini._n_mem, mini._n_dec = self._sim_now, self._n_mem, self._n_dec
        mini._vol_changes, mini._vol_exposure = dict(self._vol_changes), dict(self._vol_exposure)
        mini._values = {a: set(v) for a, v in self._values.items() if a in {k[1] for k in keys}}
        mini._seen = {k: list(self._seen[k]) for k in keys if k in self._seen}
        for key in mini.entities:
            mini._bucket(key)
        mini._tracing = False  # a dry run must not leave a replay trace
        mini._reindex()
        return mini.ingest(text, source, observed_at, context)

    def _apply(self, c: Claim, source: str, at: datetime, context, deps: List[str], text: str) -> List[Decision]:
        subj = self.entity(c.subject)
        decs = self._apply_core(c, source, at, context, deps, text)
        if not c.negated and spec_for(c.attribute).cardinality == "one":
            cset = set(c.context) | set(context or [])
            self._observe(subj, c.attribute, at)
            decs = decs + self._rebalance(subj, c.attribute, cset, at, source)
        return decs

    def _rebalance(self, subj: str, attr: str, cset: Set[str], at: datetime, source: str) -> List[Decision]:
        """Re-examine rejected hypotheses: evidence decays, so a quarantined claim that is now better
        supported than the current belief overtakes it. Prevents entrenchment of stale beliefs."""
        slot = [
            m
            for m in self._slot(subj, attr)
            if set(m.context) == cset and m.valid_to is None and m.status in (ACTIVE, REJECTED)
        ]
        cur = [m for m in slot if m.status == ACTIVE]
        rej = [m for m in slot if m.status == REJECTED]
        if not cur or not rej:
            return []
        old = max(cur, key=lambda m: self.support(m, at))
        lead = max(rej, key=lambda m: self.support(m, at))
        gap = self.support(lead, at) - self.support(old, at)
        if gap < self.p.promote_gap:
            return []
        starts = [
            e.observed_at
            for e in lead.evidence
            if e.kind == "assert" and (old.valid_from is None or e.observed_at > old.valid_from)
        ]
        t_sw = min(starts) if starts else at
        lead.status, lead.note, lead.valid_from = ACTIVE, f"overtook {old.id} as evidence aged", t_sw
        old.valid_to, old.note = max(t_sw, old.valid_from) if old.valid_from else t_sw, f"superseded by {lead.id}"
        self._edge("SUPERSEDES", lead.id, old.id, "evidence overtook")
        self._vol_change(attr)
        self._propagate(old, f"value changed {old.value} → {lead.value}", at, source)
        return [
            self._log(
                REPLACE,
                self._label(subj, attr, lead.value),
                source,
                at,
                lead.id,
                [old.id],
                [
                    f"re-examined: '{lead.value}' is now better supported than '{old.value}' (Δlogit {gap:+.2f}) "
                    f"because the older confirmations of '{old.value}' have decayed (half-life {self.half_life(attr):.1f} d)"
                ],
                {"score": round(gap, 2)},
            )
        ]
