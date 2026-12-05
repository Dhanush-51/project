"""Guided-demo and admin endpoints."""

from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter, Depends, Query

from memorymesh.api.deps import get_ns, get_service
from memorymesh.api.service import MeshService

router = APIRouter(prefix="/api", tags=["demo"])


@router.post("/demo/next")
def demo_next(svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    return svc.demo_next(ns)


@router.post("/demo/all")
def demo_all(svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    return svc.demo_all(ns)


@router.post("/reset")
def reset(svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    svc.reset(ns)
    return {"ok": True}


@router.get("/health")
def health(svc: MeshService = Depends(get_service), ns: str = Depends(get_ns)):
    with svc.locked(ns) as mesh:
        return {"status": "ok", "memories": len(mesh.memories), "decisions": len(mesh.decisions)}


@lru_cache(maxsize=4)
def _calibration(n_worlds: int):
    from memorymesh.eval.calibration import calibration
    from memorymesh.eval.simulate import TEST

    return calibration(TEST[:n_worlds])


@router.get("/calibration", tags=["eval"])
def calibration_report(worlds: int = Query(12, ge=2, le=24)):
    """Is confidence honest? Reliability tables on held-out simulated worlds (cached; first call takes a few seconds)."""
    return _calibration(worlds)
