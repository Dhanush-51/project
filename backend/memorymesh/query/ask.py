"""ask(): routes a question to fact / profile / diff and assembles the structured answer."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from memorymesh.core.calibration import probability
from memorymesh.core.engine import MemoryMesh
from memorymesh.core.engine.util import overlap
from memorymesh.core.models import ACTIVE, DISPUTED, INVALIDATED, REJECTED, Memory, iso, parse_iso
from memorymesh.core.schema import pretty_attr
from memorymesh.nlp.extractor import ENVS, _temporal
from memorymesh.query.compose import compose
from memorymesh.query.diff import diff_query
from memorymesh.query.facts import band, fact_dict
from memorymesh.query.lookup import asked_attributes, find_subject, pick_attributes
from memorymesh.query.patterns import DIFF_RE, PROFILE_RE
from memorymesh.query.profile import profile
from memorymesh.query.semantic import confident_entity
from memorymesh.query.text import HISTORY_WORDS, STOP, toks


def _interpreted(mesh: MemoryMesh, text: str, hit: Dict[str, Any]) -> Dict[str, str]:
    return {
        "kind": "interpreted",
        "text": f"Interpreted your description as {mesh.display(str(hit['entity']))} "
        f"(similarity {float(hit['score']):.2f}); use the exact name to be sure.",
    }


def ask(mesh: MemoryMesh, question: str, context: Optional[List[str]] = None, as_of=None, k: int = 5) -> Dict[str, Any]:
    now = mesh.now()
    ql = question.lower()
    if DIFF_RE.search(question):
        return diff_query(mesh, question, now)
    pm = PROFILE_RE.match(question)
    if pm:
        ps = find_subject(mesh, pm.group("rest"))
        hit = None if ps else confident_entity(mesh, pm.group("rest"))
        if hit:
            ps = str(hit["entity"])
        if ps:
            out = profile(mesh, ps, parse_iso(as_of) if as_of else now, context)
            if hit:
                out["caveats"].insert(0, _interpreted(mesh, pm.group("rest"), hit))
            return out
    clean_q, tinfo = _temporal(question, now)
    window = None
    at = parse_iso(as_of) if as_of else now
    if as_of is None and tinfo and tinfo["kind"] in ("at", "until"):
        window = tinfo["p1"]
        at = window[0]
        question = clean_q
    history_mode = any(w in ql for w in HISTORY_WORDS)
    qtok = {t for t in toks(question) if t not in STOP}
    ctxq = set(context or []) | {ENVS[w] for w in re.findall(r"[a-z]+", ql) if w in ENVS}

    subj = find_subject(mesh, question)
    hit = None if subj else confident_entity(mesh, question)
    if hit:
        subj = str(hit["entity"])
    res: Dict[str, Any] = {
        "question": question,
        "at": iso(at),
        "context": sorted(ctxq),
        "facts": [],
        "history": [],
        "other_contexts": [],
        "rejected": [],
        "subject": subj,
        "attribute": None,
        "answer": "",
        "kind": "fact",
        "summary": "",
        "caveats": [],
        "confidence": None,
        "probability": None,
    }
    if not subj:
        scored = []
        for m in mesh.memories.values():
            if m.status in (ACTIVE, DISPUTED):
                s = len(qtok & set(toks(f"{mesh.display(m.subject)} {m.attribute.replace('_', ' ')} {m.value}")))
                if s:
                    scored.append((s, mesh.conf(m, at), m))
        scored.sort(key=lambda x: (-x[0], -x[1]))
        res["facts"] = [fact_dict(mesh, m, at) for _, _, m in scored[:k]]
        res["answer"] = (
            (
                "Closest matches (no known entity in the question): "
                + "; ".join(
                    f"{mesh.display(f['id'] and mesh.memories[f['id']].subject)} {f['pretty_attribute']}: {f['value']}"
                    for f in res["facts"]
                )
            )
            if res["facts"]
            else "I have no memory relevant to that question."
        )
        res["kind"], res["summary"] = "search", res["answer"]
        return res

    attrs = pick_attributes(mesh, subj, qtok)
    res["subject_name"] = mesh.display(subj)
    unknown = None
    if not attrs:  # nothing the entity holds matches: is the question about something it has no record of?
        asked = asked_attributes(qtok)
        if asked and not any(m.attribute in asked for m in mesh.memories_of(subj)):
            unknown = asked[0]
    allm = [m for m in mesh.memories_of(subj) if (not attrs and not unknown) or m.attribute in attrs]
    res["attribute"] = attrs[0] if len(attrs) == 1 else (attrs or None)

    def holds(m: Memory) -> bool:
        if m.status not in (ACTIVE, DISPUTED):
            return False
        if window:
            return overlap(m.valid_from, m.valid_to, window[0], window[1])
        return (m.valid_from is None or m.valid_from <= at) and (m.valid_to is None or m.valid_to > at)

    pool_ctx = [m for m in allm if ctxq and set(m.context) == ctxq]
    note = None
    if ctxq and any(holds(m) for m in pool_ctx):
        pool = pool_ctx
    else:
        if ctxq:
            note = f"no memory specific to {', '.join(sorted(ctxq))}; falling back to general knowledge"
        pool = [m for m in allm if not m.context]
    facts_m = sorted([m for m in pool if holds(m)], key=lambda m: (m.valid_from is None, -mesh.conf(m, at)))
    if history_mode and not window:
        facts_m = facts_m  # current facts still listed first; history below
    res["facts"] = [fact_dict(mesh, m, at) for m in facts_m]
    res["other_contexts"] = [fact_dict(mesh, m, at) for m in allm if m.context and set(m.context) != ctxq and holds(m)]
    res["rejected"] = [fact_dict(mesh, m, at) for m in allm if m.status in (REJECTED, INVALIDATED)]
    hist_pool = [
        m
        for m in allm
        if m.status in (ACTIVE, DISPUTED, INVALIDATED) and (not ctxq or set(m.context) == ctxq or not m.context)
    ]
    hist_pool.sort(key=lambda m: m.valid_from or datetime.min)
    res["history"] = [fact_dict(mesh, m, at) for m in hist_pool]
    res["answer"], res["summary"], res["caveats"] = compose(mesh, res, facts_m, at, window, history_mode, note)
    if unknown:
        known = sorted({pretty_attr(m.attribute) for m in mesh.memories_of(subj) if m.status in (ACTIVE, DISPUTED)})
        res["answer"] = res["summary"] = f"I have no {pretty_attr(unknown)} recorded for {res['subject_name']}." + (
            f" What I do know about it: {', '.join(known)}." if known else ""
        )
        res["caveats"] = [{"kind": "unknown_attribute", "text": f"no {pretty_attr(unknown)} on record"}]
    if hit:
        res["caveats"].insert(0, _interpreted(mesh, question, hit))
    if facts_m:
        res["confidence"] = round(mesh.conf(facts_m[0], at), 3)
        res["confidence_label"] = band(res["confidence"])
        res["probability"] = round(probability(res["confidence"]), 3)
    return res
