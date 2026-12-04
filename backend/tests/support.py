"""Shared test helpers."""

from datetime import datetime

from memorymesh import MemoryMesh

REF = datetime(2024, 6, 1)


def mesh():
    m = MemoryMesh()
    for n, t in {"wiki": 0.65, "engineer": 0.8, "rumor": 0.35, "monitoring": 0.95}.items():
        m.sources.register(n, t)
    return m


def actions(decs):
    return [d.action for d in decs]
