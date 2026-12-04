"""Tiny DSL for writing scenarios: S(step) and Q(query)."""

from __future__ import annotations

SOURCES = {"wiki": 0.65, "engineer": 0.8, "rumor": 0.35, "monitoring": 0.95, "hr": 0.9, "intern": 0.5, "ops": 0.7}


def S(t, s, d, expect=None, q=None, **kw):
    return dict(t=t, s=s, d=d, expect=expect, q=q or [], **kw)


def Q(q, attr, subj, expect, ctx=None, at=None, **flags):
    return dict(q=q, attr=attr, subj=subj, expect=expect, ctx=ctx, at=at, flags=flags)


PY = "python_version"
