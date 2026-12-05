"""Insight endpoints: compare with naive memories, step-by-step replay, aliases, entity search, namespaces."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from memorymesh.api.deps import get_ns, get_service
from memorymesh.api.schemas import AliasIn, FindIn, NamespaceIn
from memorymesh.api.service import MeshService

router = APIRouter(prefix="/api", tags=["insight"])


@router.get("/compare")
def compare(
    as_of: Optional[str] = Query(None, description="ISO date; compares what each memory believes at that time"),
    svc: MeshService = Depends(get_service),
    ns: str = Depends(get_ns),
):
    """The same stream through an overwrite memory, a latest-timestamp log and MemoryMesh: where do they disagree?"""
    return svc.compare(as_of, ns)


@router.get("/replay")
def replay_index(svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    """One entry per operation (statement, review) in order: the labels for a replay slider."""
    return svc.replay_index(ns)


@router.get("/replay/{step}")
def replay(step: int, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    """The graph exactly as it was after operation `step` (0-based), with that operation's decisions and scores."""
    return svc.replay(step, ns)


@router.get("/aliases")
def aliases(svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    """Entities with their aliases, automatic fuzzy merges, and look-alike pairs worth a human's glance."""
    return svc.aliases(ns)


@router.post("/aliases")
def add_alias(body: AliasIn, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    """Declare `alias` another name for `target`; memories filed under the alias move over."""
    return svc.add_alias(body.alias, body.target, ns)


@router.post("/find")
def find(body: FindIn, svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    """Which entity does this description refer to? ('that box in Dublin') Ranked, with similarity scores."""
    return svc.find(body.query, body.k, ns)


@router.get("/namespaces")
def namespaces(svc: MeshService = Depends(get_service)):
    return {"default": "default", "namespaces": svc.namespaces()}


@router.post("/namespaces")
def create_namespace(body: NamespaceIn, svc: MeshService = Depends(get_service)):
    try:
        return svc.create_namespace(body.name)
    except ValueError as e:
        raise HTTPException(422, str(e))
