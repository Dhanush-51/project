"""Agent-facing operations over a shared MemoryMesh. Pure Python, transport-agnostic (the MCP server wraps these).

Everything returned is small, JSON-able and phrased for an LLM: each decision carries a plain-English `meaning`, every
fact carries ONE confidence number (evidence strength) with a label, and anything an agent must not assert is flagged.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from memorymesh.api.service import DEFAULT_NS, MeshService
from memorymesh.core.models import ACTIVE, DISPUTED, Claim, canon, iso, parse_iso
from memorymesh.core.schema import SPECS, pretty_attr, spec_for
from memorymesh.query import ask, build_context, counterfactual, diff, explain, find_entities
from memorymesh.query.facts import fact_dict, holds
from memorymesh.query.intent import is_question

MEANING = {
    "NEW": "stored as a new belief",
    "REINFORCE": "already believed; confidence raised by this extra evidence",
    "REPLACE": "now the CURRENT value; the previous value is kept as history (not deleted)",
    "MODIFY": "refines the existing value (more specific); both agree",
    "COEXIST": "kept ALONGSIDE the existing value because the context differs",
    "REJECT": "QUARANTINED: contradicted by stronger evidence. Do not treat as true (kept for audit)",
    "DISPUTE": "conflicts with an equally strong belief and is UNRESOLVED: treat both values as uncertain",
    "RESOLVE": "an earlier dispute or review item has been settled",
    "RETRACT": "an earlier belief was withdrawn",
    "BACKFILL": "recorded as PAST history; the current value is unchanged",
    "FLAG": "a dependent fact needs review because something it relies on changed",
    "NOOP": "nothing to do",
    "UNPARSED": "could not be understood; nothing stored",
}


class Because(BaseModel):
    subject: str
    attribute: str
    value: str


class ClaimIn(BaseModel):
    subject: str = Field(description="The entity, e.g. 'Server A' or 'Alice'. Reuse the same name every time.")
    attribute: str = Field(
        description="snake_case slot such as python_version, location, memory, owner, status, employer. "
        "Call list_attributes first and reuse existing names; invent a new snake_case name only if none fits."
    )
    value: str = Field(description="The value, e.g. '3.12' or 'Dublin'.")
    negated: bool = Field(False, description="True for 'X is NOT value' / 'X no longer uses value'.")
    tense: Literal["present", "past", "future"] = Field(
        "present", description="'past' for history ('previously used 3.8'); 'future' for planned changes."
    )
    # No field below is nullable: some LLM schema converters (Gemini's) drop the description of nullable fields,
    # and the descriptions here are the usage guidance. "" / "none" / [] mean "not given"; null is coerced.
    valid_from: str = Field(
        "", description="ISO date when it became true IN THE WORLD (not when you heard it). Empty if unknown."
    )
    valid_to: str = Field("", description="ISO date it stopped being true, for historical statements. Empty if none.")
    marker: Literal["none", "change", "correction", "now"] = Field(
        "none",
        description="'change' = the world changed (migrated, moved, upgraded, replaced): the old value becomes "
        "history. 'correction' = the earlier value was WRONG ('actually…', 'I mis-stated'): it is invalidated. "
        "'now' = 'currently…'. 'none' for a plain statement.",
    )
    context: List[str] = Field(
        default_factory=list, description="Scope tags such as ['staging'] or ['production']: different scopes coexist."
    )
    certainty: float = Field(1.0, ge=0.0, le=1.0, description="Lower it for hedged statements ('probably', 'I think').")
    because: List[Because] = Field(
        default_factory=list,
        description="At most one fact this one depends on. If that fact changes, this one is flagged for review.",
    )

    @field_validator("valid_from", "valid_to", mode="before")
    @classmethod
    def _none_to_empty(cls, v):
        return "" if v is None else v

    @field_validator("marker", mode="before")
    @classmethod
    def _none_marker(cls, v):
        return "none" if v in (None, "") else v

    @field_validator("because", "context", mode="before")
    @classmethod
    def _listify(cls, v):
        return [] if v is None else [v] if isinstance(v, (dict, Because)) else v


def _claim(c: ClaimIn, quote: str, at: datetime) -> Claim:
    attr = canon(c.attribute).replace(" ", "_") if not c.attribute.startswith("opinion:") else c.attribute
    sentence = quote or f"{c.subject} {pretty_attr(attr)} {'not ' if c.negated else ''}{c.value}"
    premise = None
    if c.because:
        b = c.because[0]
        premise = Claim(b.subject, canon(b.attribute).replace(" ", "_"), b.value, sentence=sentence)
    vfrom, vto = parse_iso(c.valid_from or None), parse_iso(c.valid_to or None)
    implicit_end = False
    # same defaults as the text extractor: an undated claim is anchored to when it was observed
    if c.tense == "present" and vfrom is None:
        vfrom = at
    elif c.tense == "past" and vfrom is None and vto is None:
        vto, implicit_end = at, True
    elif c.tense == "future" and vfrom is None:
        vfrom = at + timedelta(days=1)
    return Claim(
        subject=c.subject,
        attribute=attr,
        value=c.value,
        negated=c.negated,
        tense=c.tense,
        valid_from=vfrom,
        valid_to=vto,
        explicit_from=bool(c.valid_from),
        implicit_end=implicit_end,
        marker=None if c.marker == "none" else c.marker,
        context=list(c.context),
        certainty=c.certainty,
        premise=premise,
        sentence=sentence,
    )


def _decision(d) -> Dict[str, Any]:
    out = {"action": d.action, "meaning": MEANING.get(d.action, ""), "about": d.text, "why": d.reasons[:3]}
    if d.memory_id:
        out["memory_id"] = d.memory_id
    if d.scores:
        out["scores"] = d.scores
    return out


def _label(c: float) -> str:
    return "high" if c >= 0.8 else "medium" if c >= 0.5 else "low"


def _fact(mesh, m, at) -> Dict[str, Any]:
    f = fact_dict(mesh, m, at)
    return {
        "memory_id": m.id,
        "value": m.value,
        "state": f["state"],
        "confidence": f["confidence"],
        "confidence_label": _label(f["confidence"]),
        "valid_from": f["valid_from"],
        "valid_to": f["valid_to"],
        "context": f["context"],
        "stale": f["stale"],
        "needs_review": bool(f["review"]),
        "sources": [{"name": s["name"], "trust": s["trust"], "observed_at": s["observed_at"]} for s in f["sources"]],
    }


_NAMESPACE: ContextVar[str] = ContextVar("memorymesh_namespace", default="")


class AgentTools:
    def __init__(self, service: MeshService, default_namespace: str = ""):
        self.svc = service
        self.default_ns = default_namespace or os.environ.get("MEMORYMESH_NAMESPACE") or DEFAULT_NS

    def _ns(self) -> str:
        return _NAMESPACE.get() or self.default_ns

    @contextmanager
    def namespace(self, name: str = ""):
        """Run the enclosed tool calls against one namespace (an isolated memory); empty = the server's default."""
        token = _NAMESPACE.set(name or "")
        try:
            yield
        finally:
            _NAMESPACE.reset(token)

    # ---------------------------------------------------------------- write
    def remember_claims(
        self,
        claims: List[ClaimIn],
        source: str,
        observed_at: Optional[str] = None,
        context: Optional[List[str]] = None,
        quote: str = "",
    ) -> Dict[str, Any]:
        if not claims:
            return {"error": "no claims given"}
        with self.svc.locked(self._ns()) as mesh:
            at = parse_iso(observed_at) if observed_at else mesh.now()
            merges_before = len(mesh.entity_merges)
            decisions = []
            for c in claims:
                decisions += mesh.ingest(
                    "", source or "unknown", observed_at or None, context or None, claims=[_claim(c, quote, at)]
                )
            self.svc.save_soon(self._ns())
            out = self._write_result(mesh, decisions)
            if len(mesh.entity_merges) > merges_before:
                out["entity_merges"] = mesh.entity_merges[merges_before:]
            return out

    def remember_text(
        self, text: str, source: str, observed_at: Optional[str] = None, context: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        if is_question(text):
            return {"error": "that looks like a question; use recall or ask instead"}
        with self.svc.locked(self._ns()) as mesh:
            decisions = mesh.ingest(text, source or "unknown", observed_at or None, context or None)
            self.svc.save_soon(self._ns())
            return self._write_result(mesh, decisions)

    def _write_result(self, mesh, decisions) -> Dict[str, Any]:
        out: Dict[str, Any] = {"decisions": [_decision(d) for d in decisions]}
        attention = [d for d in decisions if d.action in ("DISPUTE", "FLAG", "REJECT", "UNPARSED")]
        if attention:
            out["needs_attention"] = [f"{d.action}: {d.text}" for d in attention]
        return out

    # ---------------------------------------------------------------- read
    def recall_fact(
        self, entity: str, attribute: str, as_of: Optional[str] = None, context: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Exact slot lookup: everything known about one attribute of one entity, including history."""
        with self.svc.locked(self._ns()) as mesh:
            at = parse_iso(as_of) if as_of else mesh.now()
            subj = mesh._resolve(entity)
            attr = canon(attribute).replace(" ", "_")
            ms = mesh._slot(subj, attr)
            if not ms:
                known = sorted({m.attribute for m in mesh.memories_of(subj)})
                return {
                    "found": False,
                    "message": f"nothing stored for {entity} · {attribute}",
                    "known_attributes_for_entity": known,
                }
            others: List[Any] = []
            if context:
                scoped = [m for m in ms if set(context) <= set(m.context)]
                ms = scoped or ms
            else:  # no scope asked for: answer for the unscoped belief, list scoped ones separately
                others = [m for m in ms if m.context and holds(m, at)]
                ms = [m for m in ms if not m.context] or ms
            current = [m for m in ms if holds(m, at)]
            current.sort(key=lambda m: -mesh.conf(m, at))
            history = sorted(
                (
                    m
                    for m in ms
                    if m not in current and m.status == ACTIVE and m.valid_to is not None and m.valid_to <= at
                ),
                key=lambda m: m.valid_from or m.recorded_at,
            )
            rejected = [m for m in ms if m.status == "rejected"]
            corrected = [m for m in ms if m.status == "invalidated"]
            disputed = len([m for m in current if m.status == DISPUTED]) > 0 and len(current) > 1
            guidance = (
                "DISPUTED: two values compete and neither is established. Do not assert either; say it is contested."
                if disputed
                else "Safe to state the top value, hedged by its confidence."
                if current
                else "No value is valid at that time; only history exists."
            )
            return {
                "found": True,
                "entity": mesh.display(subj),
                "attribute": attr,
                "as_of": iso(at),
                "current": [_fact(mesh, m, at) for m in current],
                "history": [_fact(mesh, m, at) for m in history],
                "rejected_claims": [{"value": m.value, "why": m.note} for m in rejected][-3:],
                "corrected_values": [
                    {
                        "value": m.value,
                        "meaning": "WAS NEVER TRUE: an explicit correction showed it was wrong",
                        "why": m.note,
                    }
                    for m in corrected
                ][-3:],
                "other_contexts": [{**_fact(mesh, m, at)} for m in others],
                "guidance": guidance,
            }

    def recall(self, question: str, as_of: Optional[str] = None, context: Optional[List[str]] = None) -> Dict[str, Any]:
        """Natural-language lookup (entity + attribute are inferred from the question)."""
        with self.svc.locked(self._ns()) as mesh:
            r = ask(mesh, question, context or None, as_of or None)
            out: Dict[str, Any] = {
                "kind": r["kind"],
                "answer": r.get("summary") or r["answer"],
                "caveats": [c["text"] for c in r.get("caveats", []) if c.get("kind") != "none"],
            }
            if r.get("confidence") is not None:
                out["confidence"] = r["confidence"]
                out["confidence_label"] = _label(r["confidence"])
            if r["kind"] == "diff":
                out["changes"] = [
                    {k: c[k] for k in ("kind", "subject", "pretty_attribute", "from", "to", "at", "source")}
                    for c in r.get("changes", [])
                ]
            else:
                out["facts"] = [
                    {
                        "memory_id": f["id"],
                        "attribute": f["pretty_attribute"],
                        "value": f["value"],
                        "state": f["state"],
                        "confidence": f["confidence"],
                        "confidence_label": _label(f["confidence"]),
                        "context": f["context"],
                        "stale": f["stale"],
                        "needs_review": bool(f["review"]),
                    }
                    for f in r.get("facts", [])
                ]
                hist = [h for h in r.get("history", []) if h.get("state") == "historical"]
                if hist:
                    out["history"] = [
                        {"value": h["value"], "valid_from": h.get("valid_from"), "valid_to": h.get("valid_to")}
                        for h in hist
                    ]
            return out

    def profile(self, entity: str, as_of: Optional[str] = None) -> Dict[str, Any]:
        return self.recall(f"Tell me about {entity}", as_of)

    def what_changed(self, since: str, entity: Optional[str] = None, until: Optional[str] = None) -> Dict[str, Any]:
        with self.svc.locked(self._ns()) as mesh:
            t0 = parse_iso(since)
            t1 = parse_iso(until) if until else mesh.now()
            subj = mesh._resolve(entity) if entity else None
            if subj and subj not in mesh.entities:
                return {"error": f"unknown entity {entity!r}", "known_entities": list(mesh.entities.values())}
            r = diff(mesh, t0, t1, subj)
            return {
                "summary": r["summary"],
                "changes": [
                    {k: c[k] for k in ("kind", "subject", "pretty_attribute", "from", "to", "at", "source")}
                    for c in r["changes"]
                ],
            }

    def agent_context(
        self, question: Optional[str] = None, entity: Optional[str] = None, max_tokens: int = 400
    ) -> Dict[str, Any]:
        with self.svc.locked(self._ns()) as mesh:
            r = build_context(mesh, question, entity, max_tokens)
            return {"text": r["text"], "approx_tokens": r["approx_tokens"], "omitted": r["omitted"]}

    def explain_memory(self, memory_id: str) -> Dict[str, Any]:
        with self.svc.locked(self._ns()) as mesh:
            if memory_id not in mesh.memories:
                return {"error": f"unknown memory_id {memory_id!r}"}
            r = explain(mesh, memory_id)
            cf = r["counterfactual"]
            return {
                "narrative": r["narrative"],
                "state": r["state"],
                "confidence": r["confidence"],
                "confidence_label": _label(r["confidence"]),
                "what_would_flip_it": cf.get("summary") or cf.get("reason"),
            }

    def what_would_flip(self, memory_id: str) -> Dict[str, Any]:
        with self.svc.locked(self._ns()) as mesh:
            return counterfactual(mesh, memory_id)

    # ---------------------------------------------------------------- review
    def review_queue(self) -> Dict[str, Any]:
        with self.svc.locked(self._ns()) as mesh:
            items = [
                {
                    "memory_id": m.id,
                    "entity": mesh.display(m.subject),
                    "attribute": m.attribute,
                    "value": m.value,
                    "reason": (m.review or {}).get("reason"),
                }
                for m in mesh.review_queue()
            ]
            disputes = [
                {"memory_id": m.id, "entity": mesh.display(m.subject), "attribute": m.attribute, "value": m.value}
                for m in mesh.memories.values()
                if m.status == DISPUTED
            ]
            return {"needs_review": items, "open_disputes": disputes}

    def resolve_review(self, memory_id: str, keep: bool) -> Dict[str, Any]:
        with self.svc.locked(self._ns()) as mesh:
            if memory_id not in mesh.memories:
                return {"error": f"unknown memory_id {memory_id!r}"}
            mesh.resolve_review(memory_id, keep)
            self.svc.save_soon(self._ns())
            return {"ok": True, "action": "kept (re-confirmed)" if keep else "invalidated"}

    # ---------------------------------------------------------------- vocabulary & sources
    def list_attributes(self) -> Dict[str, Any]:
        with self.svc.locked(self._ns()) as mesh:
            used = sorted({m.attribute for m in mesh.memories.values()})
            return {
                "built_in": {
                    a: {"values": s.cardinality, "goes_stale_after_days": s.half_life_days} for a, s in SPECS.items()
                },
                "pattern": "any '<thing>_version' (python_version, node_version…) is single-valued",
                "in_use": {a: spec_for(a).cardinality for a in used},
                "note": "'one' = a new value competes with the old; 'many' = values coexist (e.g. 'uses').",
            }

    def list_sources(self) -> Dict[str, Any]:
        with self.svc.locked(self._ns()) as mesh:
            return {
                "sources": sorted(
                    (
                        {"name": s.name, "trust": round(s.trust, 2), "kind": s.kind}
                        for s in mesh.sources.sources.values()
                    ),
                    key=lambda x: -x["trust"],
                )
            }

    def set_source_trust(self, name: str, trust: float, kind: str = "unknown") -> Dict[str, Any]:
        with self.svc.locked(self._ns()) as mesh:
            mesh.sources.register(name, max(0.0, min(1.0, trust)), kind)
            self.svc.save_soon(self._ns())
            return {"ok": True, "source": name, "trust": trust}

    # ---------------------------------------------------------------- entities & namespaces
    def list_entities(self) -> Dict[str, Any]:
        """Known entities with their aliases, automatic merges and look-alike pairs a human should judge."""
        with self.svc.locked(self._ns()) as mesh:
            by_target: Dict[str, List[str]] = {}
            for alias, target in mesh.aliases.items():
                by_target.setdefault(target, []).append(alias)
            return {
                "namespace": self._ns(),
                "entities": [
                    {"name": name, "aliases": sorted(by_target.get(k, [])), "memories": len(mesh.memories_of(k))}
                    for k, name in mesh.entities.items()
                ],
                "possible_duplicates": mesh.suggest_aliases(10),
                "automatic_merges": mesh.entity_merges[-10:],
            }

    def add_alias(self, alias: str, entity: str) -> Dict[str, Any]:
        with self.svc.locked(self._ns()) as mesh:
            if not alias.strip() or not entity.strip():
                return {"error": "alias and entity must both be non-empty"}
            out = mesh.add_alias(alias, entity)
            self.svc.save_soon(self._ns())
            return {"ok": True, "alias": alias, "entity": mesh.display(mesh._resolve(entity)), **out}

    def find_entity(self, description: str, k: int = 3) -> Dict[str, Any]:
        """Which entity does a description refer to? ('the box in Dublin')"""
        with self.svc.locked(self._ns()) as mesh:
            hits = find_entities(mesh, description, k)
            return {
                "matches": [{"entity": h["name"], "similarity": h["score"]} for h in hits],
                "guidance": "Treat a similarity below ~0.55 as 'not found'. If two scores are close, ask the user."
                if hits
                else "No entity matches that description.",
            }

    def list_namespaces(self) -> Dict[str, Any]:
        return {"current": self._ns(), "namespaces": self.svc.namespaces()}
