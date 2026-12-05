from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, List, Tuple

from memorymesh.core.engine.util import overlap, utcnow
from memorymesh.core.entities import SUGGEST_THRESHOLD, best_match, identifiers, similarity, tokens
from memorymesh.core.models import ACTIVE, DISPUTE, DISPUTED, Claim, Decision, Memory, canon
from memorymesh.core.schema import pretty_attr, spec_for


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

    def _candidates(self, name: str) -> List[Tuple[str, str]]:
        """Existing entities that share this name's identifier tokens (the cheap prefilter for fuzzy matching)."""
        return [
            (k, self.entities[k]) for k in self._id_buckets.get(identifiers(tokens(name)), ()) if k in self.entities
        ]

    def _fuzzy_target(self, name: str):
        if not self.p.fuzzy_entities:
            return None
        return best_match(name, self._candidates(name), self.p.fuzzy_threshold)

    def _bucket(self, key: str) -> None:
        sig = identifiers(tokens(self.entities[key]))
        bucket = self._id_buckets.setdefault(sig, [])
        if key not in bucket:
            bucket.append(key)

    def entity(self, name: str, fuzzy: bool = True) -> str:
        key = canon(name)
        key = self.aliases.get(key, key)
        if key not in self.entities:
            hit = self._fuzzy_target(name) if fuzzy else None
            if hit:  # "srv-a" -> "Server A": remember the alias so every later mention resolves instantly
                target, disp, score, why = hit
                self.aliases[canon(name)] = target
                self.entity_merges.append(
                    {"alias": name.strip(), "target": disp, "score": score, "reason": why, "auto": True}
                )
                return target
            disp = name.strip()
            self.entities[key] = disp[:1].upper() + disp[1:] if disp.islower() else disp
            self._bucket(key)
        return key

    def add_alias(self, alias: str, target: str) -> Dict[str, int]:
        """Declare that `alias` is another name for `target`. Memories already filed under `alias` move over; if that
        leaves two live values for a single-valued attribute they are marked DISPUTED, never silently merged."""
        a, t = canon(alias), self.entity(target, fuzzy=False)  # an explicit canonical name is taken literally
        out = {"moved": 0, "conflicts": 0}
        if a == t:
            return out
        self.aliases[a] = t
        if a in self.entities:
            for m in self.memories.values():
                if m.subject == a:
                    m.subject = t
                    out["moved"] += 1
            del self.entities[a]
            self._id_buckets = {}
            for k in self.entities:
                self._bucket(k)
            self._reindex()
            out["conflicts"] = self._reconcile_entity(t)
        return out

    def _reconcile_entity(self, subj: str) -> int:
        """After a merge: single-valued slots holding overlapping, different live values become a dispute."""
        n = 0
        slots = {m.attribute for m in self.memories_of(subj)}
        for attr in slots:
            if spec_for(attr).cardinality != "one":
                continue
            live = [m for m in self._slot(subj, attr) if m.status == ACTIVE and not m.context]
            for i, x in enumerate(live):
                for y in live[i + 1 :]:
                    if x.nvalue != y.nvalue and overlap(x.valid_from, x.valid_to, y.valid_from, y.valid_to):
                        for m in (x, y):
                            m.status, m.note = DISPUTED, "entities were merged and their values conflict"
                        self._log(
                            DISPUTE,
                            self._label(subj, attr, f"{x.value} vs {y.value}"),
                            "entity-merge",
                            self.now(),
                            x.id,
                            [y.id],
                            ["two entities were merged and held different values; resolve with new evidence"],
                        )
                        n += 1
        return n

    def suggest_aliases(self, limit: int = 20) -> List[Dict]:
        """Pairs of entities that look related but fall below the automatic-merge bar."""
        out = []
        for sig, keys in self._id_buckets.items():
            live = [k for k in keys if k in self.entities]
            for i, ka in enumerate(live):
                for kb in live[i + 1 :]:
                    s, why = similarity(self.entities[ka], self.entities[kb])
                    if SUGGEST_THRESHOLD <= s < 1.0:
                        out.append({"a": self.entities[ka], "b": self.entities[kb], "score": s, "reason": why})
        out.sort(key=lambda x: -x["score"])
        return out[:limit]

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
        """Read-only entity lookup: alias, else a confident fuzzy match, else the name itself."""
        key = canon(name)
        key = self.aliases.get(key, key)
        if key not in self.entities:
            hit = self._fuzzy_target(name)
            if hit:
                return hit[0]
        return key
