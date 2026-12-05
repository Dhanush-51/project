"""FastAPI dependencies."""

from __future__ import annotations

from fastapi import Query, Request

from memorymesh.api.service import DEFAULT_NS, NS_PATTERN, MeshService


def get_service(request: Request) -> MeshService:
    return request.app.state.service


def get_ns(
    ns: str = Query(DEFAULT_NS, pattern=NS_PATTERN, description="Namespace (isolated memory) to operate on"),
) -> str:
    return ns
