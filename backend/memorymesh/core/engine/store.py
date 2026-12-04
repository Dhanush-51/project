from __future__ import annotations

from datetime import datetime, timedelta
from typing import List

from memorymesh.core.engine.util import utcnow
from memorymesh.core.models import ACTIVE, Claim, Decision, Memory, canon
from memorymesh.core.schema import pretty_attr


class StoreMixin:
    """Indexes, clock, entity/alias bookkeeping and primitive graph writes."""

    @property
    def tol(self) -> timedelta:
        return timedelta(hours=self.p.tol_hours)

    def _index(self, m: Memory) -> None:
        self._by_slot.setdefault((m.subject, m.attribute), []).append(m.id)
        self._by_subject.setdefault(m.subject, []).append(m.id)
        for d in m.depends_on:
            self._dependents.setdefault(d, []).append(m.id)

    def _reindex(self) -> None:
        self._by_slot, self._by_subject, self._dependents = {}, {}, {}
        for m in self.memories.values():
            self._index(m)

    def _slot(self, subj: str, attr: str) -> List[Memory]:
        return [self.memories[i] for i in self._by_slot.get((subj, attr), ())]

    def memories_of(self, subj: str) -> List[Memory]:
        return [self.memories[i] for i in self._by_subject.get(subj, ())]

    def now(self) -> datetime:
        if self.clock == "real":
            return utcnow()
        return self._sim_now or utcnow()

    def advance(self, days: float) -> datetime:
        self._sim_now = self.now() + timedelta(days=days)
        return self._sim_now

    def _see(self, at: datetime) -> None:
        if self._sim_now is None or at > self._sim_now:
            self._sim_now = at

    def entity(self, name: str) -> str:
        key = canon(name)
        key = self.aliases.get(key, key)
        if key not in self.entities:
            disp = name.strip()
            self.entities[key] = disp[:1].upper() + disp[1:] if disp.islower() else disp
        return key

    def add_alias(self, alias: str, target: str) -> None:
        a, t = canon(alias), self.entity(target)
        if a == t:
            return
        self.aliases[a] = t
        if a in self.entities:
            for m in self.memories.values():
                if m.subject == a:
                    m.subject = t
            del self.entities[a]
            self._reindex()

    def display(self, key: str) -> str:
        return self.entities.get(key, key)

    def _log(self, action, text, source, at, memory_id=None, targets=None, reasons=None, scores=None) -> Decision:
        self._n_dec += 1
        self._counts[action] = self._counts.get(action, 0) + 1
        d = Decision(f"d{self._n_dec}", action, text, source, at, memory_id, targets or [], reasons or [], scores or {})
        self.decisions.append(d)
        return d

    def _edge(self, kind: str, src: str, dst: str, note: str = "") -> None:
        self.edges.append({"type": kind, "src": src, "dst": dst, "note": note})

    def _make(self, subj, attr, value, ctx, vfrom, vto, at, ev, claim: Claim, deps, status=ACTIVE, note="") -> Memory:
        self._n_mem += 1
        m = Memory(
            f"m{self._n_mem}",
            subj,
            attr,
            value,
            list(ctx),
            vfrom,
            vto,
            at,
            status,
            [ev],
            list(dict.fromkeys(deps)),
            None,
            claim.marker,
            claim.tense,
            note,
        )
        self.memories[m.id] = m
        self._index(m)
        return m

    def _label(self, subj, attr, value) -> str:
        return f"{self.display(subj)} · {pretty_attr(attr)} = {value}"

    def _resolve(self, name: str) -> str:
        key = canon(name)
        return self.aliases.get(key, key)
