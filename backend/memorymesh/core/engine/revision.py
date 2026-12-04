from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional, Set

from memorymesh.core.engine.util import compat, overlap
from memorymesh.core.models import (
    ACTIVE,
    BACKFILL,
    COEXIST,
    DISPUTE,
    DISPUTED,
    INVALIDATED,
    MODIFY,
    NEW,
    NOOP,
    REINFORCE,
    REJECT,
    REJECTED,
    REPLACE,
    RESOLVE,
    RETRACT,
    Claim,
    Decision,
    Evidence,
    Memory,
    iso,
    norm_value,
)
from memorymesh.core.schema import spec_for


class RevisionMixin:
    """Belief revision core: NEW / REINFORCE / REPLACE / MODIFY / COEXIST / REJECT / DISPUTE ..."""

    def _apply_core(self, c: Claim, source: str, at: datetime, context, deps: List[str], text: str) -> List[Decision]:
        subj = self.entity(c.subject)
        ctx = sorted(set(c.context) | set(context or []))
        attr, nv = c.attribute, norm_value(c.value, c.attribute)
        spec = spec_for(attr)
        vfrom, vto = c.valid_from, c.valid_to
        label = self._label(subj, attr, c.value)
        certainty = c.certainty * (self.p.future_certainty if c.tense == "future" else 1.0)
        ev = Evidence(source, at, text, certainty)
        self._values.setdefault(attr, set()).add(nv)
        group = self._slot(subj, attr)
        cset = set(ctx)
        slot = [m for m in group if set(m.context) == cset]
        live = [m for m in slot if m.status in (ACTIVE, DISPUTED)]
        other_scope = [m for m in group if set(m.context) != cset and m.status in (ACTIVE, DISPUTED)]
        ctx_txt = f" [{', '.join(ctx)}]" if ctx else ""
        label += ctx_txt

        def cand(status=ACTIVE, f=vfrom, t=vto) -> Memory:
            return Memory("candidate", subj, attr, c.value, ctx, f, t, at, status, [ev], deps, None, c.marker, c.tense)

        if c.negated:
            ref_t = vfrom or at
            targets = [m for m in live if m.nvalue == nv and (m.valid_to is None or m.valid_to > ref_t)]
            if not targets:
                return [
                    self._log(
                        NOOP,
                        label,
                        source,
                        at,
                        None,
                        [],
                        [
                            "negation of a value that is not currently believed — consistent with memory, nothing to retract"
                        ],
                    )
                ]
            strongest = max(targets, key=lambda m: self.support(m, at))
            s, sc, why = self._score(cand(), strongest, at)
            if s <= self.p.reject_t:
                self.sources.penalize(source, 0.5)
                return [
                    self._log(
                        REJECT,
                        "NOT " + label,
                        source,
                        at,
                        None,
                        [t.id for t in targets],
                        why + ["retraction is far weaker than the belief it attacks — ignored"],
                        sc,
                    )
                ]
            for t in targets:
                t.valid_to = max(ref_t, t.valid_from) if t.valid_from else ref_t
                t.evidence.append(Evidence(source, at, text, certainty, "retract"))
                if c.marker == "correction":
                    t.status, t.note = INVALIDATED, "explicitly corrected: was never true"
                    for e in t.evidence:
                        if e.kind == "assert":
                            self.sources.penalize(e.source, 1.0)
                    self.sources.reward(source, 0.5)
                    self._propagate(t, "invalidated by correction", at, source)
                else:
                    self._propagate(t, "no longer true", at, source)
            return [
                self._log(
                    RETRACT,
                    label,
                    source,
                    at,
                    targets[0].id,
                    [t.id for t in targets],
                    why + [f"belief {', '.join(t.id for t in targets)} now ends at {iso(targets[0].valid_to)[:10]}"],
                    sc,
                )
            ]

        same_live = [
            m
            for m in slot
            if m.nvalue == nv and m.status in (ACTIVE, DISPUTED) and overlap(m.valid_from, m.valid_to, vfrom, vto)
        ]
        if same_live:
            return self._reinforce(same_live[0], ev, c, at, source, label, text)
        same_rej = [m for m in slot if m.nvalue == nv and m.status == REJECTED]
        if same_rej:
            return self._reinforce_rejected(same_rej[0], live, ev, at, source, label, c)

        if not (c.marker == "change" or c.prior_value):
            for e in live:
                if overlap(e.valid_from, e.valid_to, vfrom, vto):
                    rel = compat(e.nvalue, nv)
                    if rel == "generalizes":
                        d = self._reinforce(e, ev, c, at, source, label, text)
                        d[0].reasons.insert(
                            0, f"'{c.value}' is less specific than the stored '{e.value}' — compatible, nothing lost"
                        )
                        return d
                    if rel == "refines":
                        n = self._make(subj, attr, c.value, ctx, vfrom, vto, at, ev, c, deps)
                        n.evidence = [ev] + [x for x in e.evidence if x.kind == "assert"]
                        if vfrom and (e.valid_from is None or vfrom >= e.valid_from):
                            e.valid_to = vfrom
                        e.note = f"refined by {n.id}"
                        self._edge("REFINES", n.id, e.id, "more specific")
                        return [
                            self._log(
                                MODIFY,
                                label,
                                source,
                                at,
                                n.id,
                                [e.id],
                                [
                                    f"'{c.value}' refines the stored '{e.value}' (same fact, more detail)",
                                    f"{e.id} kept as the less-specific ancestor; {n.id} inherits its evidence",
                                ],
                            )
                        ]

        if spec.cardinality == "many":
            n = self._make(subj, attr, c.value, ctx, vfrom, vto, at, ev, c, deps)
            others = [m for m in live if m.nvalue != nv]
            return [
                self._log(
                    COEXIST if others else NEW,
                    label,
                    source,
                    at,
                    n.id,
                    [m.id for m in others],
                    [f"'{attr}' can hold several values at once" if others else "first value for this attribute"],
                )
            ]

        # a "previously ..." claim with no dates belongs *before* what we currently believe
        clip_note = None
        if c.implicit_end:
            starts = [m.valid_from for m in live if m.valid_from]
            if starts and (vto is None or vto > min(starts)):
                vto = min(starts)
                clip_note = f"undated 'previously' claim placed before the current belief (ends {vto.date()})"
        conflicts = [m for m in live if m.nvalue != nv and overlap(m.valid_from, m.valid_to, vfrom, vto)]
        # an undated "previously ..." belief has an unknown start, so it cannot contradict a *dated* past period
        if c.explicit_from and vto is not None:
            conflicts = [m for m in conflicts if not (m.valid_from is None and m.valid_to is not None)]
        # late-arriving older information: an open-ended claim that starts before every conflicting
        # belief began is consistent with a change in between -> it is history, not a contradiction.
        if (
            conflicts
            and vto is None
            and vfrom is not None
            and c.tense != "future"
            and c.marker != "correction"
            and all(m.valid_from and vfrom < m.valid_from - self.tol for m in conflicts)
        ):
            vto = min(m.valid_from for m in conflicts)
            clip_note = (
                f"late-arriving older information (valid from {vfrom.date()}): consistent with the "
                f"newer belief only if it ended by {vto.date()} — stored as history"
            )
            conflicts = []
        if not conflicts:
            n = self._make(subj, attr, c.value, ctx, vfrom, vto, at, ev, c, deps)
            dated = [m for m in live if m.valid_from]
            if dated and vto is not None and all(vto <= m.valid_from for m in dated):
                return [
                    self._log(
                        BACKFILL,
                        label,
                        source,
                        at,
                        n.id,
                        [m.id for m in dated],
                        [
                            clip_note
                            or "dated claim about an earlier period — stored as history, current belief untouched"
                        ],
                    )
                ]
            if not live and other_scope:
                return [
                    self._log(
                        COEXIST,
                        label,
                        source,
                        at,
                        n.id,
                        [m.id for m in other_scope],
                        [
                            f"different context ({ctx or 'general'}) from existing "
                            f"{sorted({tuple(m.context) for m in other_scope})} — both can be true"
                        ],
                    )
                ]
            ended = [m for m in slot if m.status == ACTIVE and m.valid_to is not None]
            why = (
                ["first belief for this attribute"]
                if not slot
                else ["previous value had already ended; this opens a new validity interval"]
            )
            if ended and not live:
                self._edge("SUPERSEDES", n.id, ended[-1].id, "succession after end of validity")
            return [self._log(NEW, label, source, at, n.id, [], why)]

        strongest = max(conflicts, key=lambda m: self.support(m, at))
        n = cand()
        s, sc, why = self._score(n, strongest, at)
        if clip_note:
            why.insert(0, clip_note)
        tids = [m.id for m in conflicts]
        if s >= self.p.replace_t:
            n = self._make(subj, attr, c.value, ctx, vfrom, vto, at, ev, c, deps)
            for e in conflicts:
                end = vfrom or at
                if c.marker == "correction":
                    e.status, e.note = INVALIDATED, f"corrected by {n.id}: was never true"
                    e.valid_to = e.valid_from or end
                    for x in e.evidence:
                        if x.kind == "assert":
                            self.sources.penalize(x.source, 1.0)
                    self.sources.reward(source, 0.5)
                else:
                    e.valid_to = max(end, e.valid_from) if e.valid_from else end
                    e.note = f"superseded by {n.id}"
                    if e.status == DISPUTED:
                        e.status = ACTIVE
                self._edge("SUPERSEDES", n.id, e.id, c.marker or "newer evidence")
                self._propagate(e, f"value changed {e.value} → {c.value}", at, source)
            if c.marker != "correction":
                self._vol_change(attr)
            kind = "corrected (old value was wrong)" if c.marker == "correction" else "old value kept as history"
            return [self._log(REPLACE, label, source, at, n.id, tids, why + [kind], sc)]
        if s <= self.p.reject_t:
            n = self._make(
                subj,
                attr,
                c.value,
                ctx,
                vfrom,
                vto,
                at,
                ev,
                c,
                deps,
                REJECTED,
                "quarantined: contradicted by stronger evidence",
            )
            self.sources.penalize(source, 0.5)
            self._edge("CONTRADICTS", n.id, strongest.id, "rejected")
            return [
                self._log(
                    REJECT,
                    label,
                    source,
                    at,
                    n.id,
                    tids,
                    why + ["kept for audit; will be promoted if independent sources corroborate it"],
                    sc,
                )
            ]
        n = self._make(subj, attr, c.value, ctx, vfrom, vto, at, ev, c, deps, DISPUTED, "unresolved contradiction")
        for e in conflicts:
            e.status = DISPUTED
            self._edge("CONTRADICTS", n.id, e.id, "unresolved")
        return [
            self._log(
                DISPUTE,
                label,
                source,
                at,
                n.id,
                tids,
                why + ["evidence is balanced — both hypotheses stay visible until new evidence arrives"],
                sc,
            )
        ]

    def _reinforce(self, x: Memory, ev: Evidence, c: Claim, at, source, label, text) -> List[Decision]:
        prior = {e.source for e in x.evidence if e.kind == "assert"}
        before = self.conf(x, at)
        x.evidence.append(ev)
        reasons = []
        if c.explicit_from and c.valid_from and (x.valid_from is None or c.valid_from < x.valid_from):
            x.valid_from = c.valid_from
            reasons.append(f"validity start moved earlier to {c.valid_from.date()}")
        if source not in prior:
            self.sources.reward(source, 0.5)
            for p in prior:
                self.sources.reward(p, 0.25)
            reasons.append(f"independent confirmation from '{source}'")
        else:
            reasons.append(f"repeat from the same source '{source}' — freshness renewed, no extra weight")
        after = self.conf(x, at)
        reasons.append(f"confidence {before:.2f} → {after:.2f}")
        self._compact(x)
        decs = [self._log(REINFORCE, label, source, at, x.id, [x.id], reasons)]
        if x.status == DISPUTED:
            decs.extend(self._adjudicate(x, at, source))
        return decs

    @staticmethod
    def _compact(m: Memory, keep: int = 3) -> None:
        """Bound evidence growth. Repeats from one source add no weight, so for each source keep the first,
        the most certain and the latest few assertions — confidence and freshness are unchanged."""
        by: Dict[str, List[int]] = {}
        for i, e in enumerate(m.evidence):
            if e.kind == "assert":
                by.setdefault(e.source, []).append(i)
        drop: Set[int] = set()
        for idx in by.values():
            if len(idx) > keep + 2:
                best = max(idx, key=lambda i: m.evidence[i].certainty)
                drop.update(i for i in idx[1 : len(idx) - keep] if i != best)
        if drop:
            m.evidence = [e for i, e in enumerate(m.evidence) if i not in drop]

    def _adjudicate(self, x: Memory, at, source) -> List[Decision]:
        group = [
            m for m in self._slot(x.subject, x.attribute) if set(m.context) == set(x.context) and m.status == DISPUTED
        ]
        if len(group) < 2:
            for m in group:
                m.status = ACTIVE
            return []
        group.sort(key=lambda m: -self.support(m, at))
        win, rest = group[0], group[1:]
        gap = self.support(win, at) - self.support(rest[0], at)
        if gap < self.p.dispute_gap:
            return []
        win.status = ACTIVE
        self.sources.reward(win.evidence[-1].source, 0.5)
        reasons = [f"{win.id} now leads by Δlogit {gap:.2f} after new evidence"]
        for m in rest:
            if m.valid_from and win.valid_from and m.valid_from < win.valid_from:
                m.status, m.valid_to = ACTIVE, win.valid_from
                reasons.append(f"{m.id} ('{m.value}') becomes history")
            else:
                m.status, m.note = REJECTED, f"lost dispute to {win.id}"
                for e in m.evidence:
                    self.sources.penalize(e.source, 0.5)
                reasons.append(f"{m.id} ('{m.value}') rejected")
            self._propagate(m, f"lost dispute to {win.id}", at, source)
        return [
            self._log(
                RESOLVE,
                self._label(win.subject, win.attribute, win.value),
                source,
                at,
                win.id,
                [m.id for m in rest],
                reasons,
            )
        ]

    def _reinforce_rejected(
        self, r: Memory, live: List[Memory], ev, at, source, label, c: Optional[Claim] = None
    ) -> List[Decision]:
        """A new claim matches a quarantined hypothesis. Pool the evidence, but judge the claim by ITS OWN
        time and wording (a fresh 'moved to X' must not be penalised for the stale rejected memory's date)."""
        prior = {e.source for e in r.evidence}
        r.evidence.append(ev)
        self._compact(r)
        if source not in prior:
            self.sources.reward(source, 0.25)
        f = (c.valid_from if c and c.valid_from else None) or at
        cur = [m for m in live if m.nvalue != r.nvalue and overlap(m.valid_from, m.valid_to, f, None)]
        if not cur:
            r.status, r.note, r.valid_from = ACTIVE, "revived by new evidence", min(f, r.valid_from or f)
            return [
                self._log(
                    REINFORCE,
                    label,
                    source,
                    at,
                    r.id,
                    [r.id],
                    ["previously rejected claim is now unopposed — restored"],
                )
            ]
        strongest = max(cur, key=lambda m: self.support(m, at))
        cand = Memory(
            "candidate",
            r.subject,
            r.attribute,
            r.value,
            r.context,
            f,
            None,
            at,
            r.status,
            r.evidence,
            r.depends_on,
            None,
            c.marker if c else None,
            c.tense if c else r.tense,
        )
        s, sc, why = self._score(cand, strongest, at)
        if s >= self.p.replace_t:
            r.status, r.note, r.valid_from, r.marker = ACTIVE, "promoted after corroboration", f, cand.marker
            self._vol_change(r.attribute)
            for e in cur:
                e.valid_to = max(f, e.valid_from) if e.valid_from else f
                e.note = f"superseded by {r.id}"
                self._edge("SUPERSEDES", r.id, e.id, "promoted after corroboration")
                self._propagate(e, f"value changed {e.value} → {r.value}", at, source)
            return [
                self._log(
                    REPLACE,
                    label,
                    source,
                    at,
                    r.id,
                    [e.id for e in cur],
                    ["corroboration rescued the previously rejected claim"] + why,
                    sc,
                )
            ]
        return [
            self._log(
                REINFORCE,
                label,
                source,
                at,
                r.id,
                [r.id],
                ["rejected claim gained support but is still outweighed"] + why,
                sc,
            )
        ]
