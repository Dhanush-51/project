"""Request bodies. Responses are the engine's own JSON-able dicts (see /docs for the live schema)."""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class Statement(BaseModel):
    text: str = ""
    source: Optional[str] = "unknown"
    observed_at: Optional[str] = None
    context: Optional[List[str]] = None


class Talk(Statement):
    as_of: Optional[str] = None


class Question(BaseModel):
    question: str = ""
    context: Optional[List[str]] = None
    as_of: Optional[str] = None


class ContextRequest(BaseModel):
    question: Optional[str] = None
    entity: Optional[str] = None
    max_tokens: int = Field(400, ge=60, le=4000)
    as_of: Optional[str] = None


class Chaos(BaseModel):
    n: int = Field(10, ge=1, le=200)
    seed: Optional[int] = None


class Review(BaseModel):
    id: str
    keep: bool = False


class Advance(BaseModel):
    days: float = Field(30, gt=0, le=3650)


class SourceIn(BaseModel):
    name: str = Field(min_length=1)
    trust: float = Field(ge=0.0, le=1.0)
    kind: str = "unknown"


class AliasIn(BaseModel):
    alias: str = Field(min_length=1)
    target: str = Field(min_length=1)


class FindIn(BaseModel):
    query: str = Field(min_length=1)
    k: int = Field(3, ge=1, le=10)


class NamespaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
