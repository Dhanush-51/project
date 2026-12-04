"""FastAPI dependencies."""

from __future__ import annotations

from fastapi import Request

from memorymesh.api.service import MeshService


def get_service(request: Request) -> MeshService:
    return request.app.state.service
