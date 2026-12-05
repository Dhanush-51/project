"""Memory read/write endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from memorymesh.api.deps import get_ns, get_service
from memorymesh.api.schemas import Advance, Chaos, ContextRequest, Question, Review, SourceIn, Statement, Talk
from memorymesh.api.service import MeshService

router = APIRouter(prefix="/api", tags=["memory"])


@router.get("/state")
def state(svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    return svc.state(ns)


@router.get("/explain")
def explain(id: str, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    out = svc.explain(id, ns)
    if out is None:
        raise HTTPException(404, "unknown memory")
    return out


@router.post("/ingest")
def ingest(body: Statement, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    return {"decisions": svc.ingest(body.text, body.source, body.observed_at, body.context, ns)}


@router.post("/preview")
def preview(body: Statement, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    return svc.preview(body.text, body.source, body.observed_at, body.context, ns)


@router.post("/talk")
def talk(body: Talk, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    return svc.talk(body.text, body.source, body.observed_at, body.context, body.as_of, ns)


@router.post("/ask")
def ask(body: Question, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    return svc.ask(body.question, body.context, body.as_of, ns)


@router.post("/review")
def review(body: Review, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    try:
        svc.review(body.id, body.keep, ns)
    except KeyError:
        raise HTTPException(404, "unknown memory")
    return {"ok": True}


@router.post("/advance")
def advance(body: Advance, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    return {"now": svc.advance(body.days, ns)}


@router.post("/source")
def source(body: SourceIn, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    svc.register_source(body.name, body.trust, body.kind, ns)
    return {"ok": True}


@router.post("/chaos")
def chaos(body: Chaos, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    return {"items": svc.chaos(body.n, body.seed, ns)}


@router.post("/context")
def context(body: ContextRequest, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    """Token-budgeted, LLM-ready Markdown: what an agent may assert, and what it must hedge."""
    return svc.context(body.question, body.entity, body.max_tokens, body.as_of, ns)


@router.get("/counterfactual")
def counterfactual(id: str, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    """What cheapest contradicting evidence would flip this belief?"""
    out = svc.counterfactual(id, ns)
    if out.get("reason") == "unknown memory":
        raise HTTPException(404, "unknown memory")
    return out
