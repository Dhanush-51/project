"""Chaos generator: a stream of random, deliberately colliding statements to stress the engine."""

from __future__ import annotations

import random
from datetime import timedelta
from typing import Any, Dict, List, Optional

SERVERS = ["Server B", "Server C", "Gateway"]
PEOPLE = ["Bob", "Carol", "Dave"]
CITIES = ["Paris", "Berlin", "Tokyo", "Austin", "Dublin"]
VERSIONS = ["3.9", "3.10", "3.11", "3.12", "3.13"]


def _sentence(rng: random.Random) -> str:
    s, p, city, v = rng.choice(SERVERS), rng.choice(PEOPLE), rng.choice(CITIES), rng.choice(VERSIONS)
    kind = rng.choice(
        [
            "use",
            "use",
            "migrate",
            "host",
            "correct",
            "status",
            "live",
            "move",
            "mem",
            "hedge",
            "staging",
            "left",
            "owner",
        ]
    )
    return {
        "use": f"{s} uses Python {v}.",
        "migrate": f"{s} migrated to Python {v}.",
        "host": f"{s} is hosted in {city}.",
        "correct": f"Correction: {s} is hosted in {city}.",
        "status": f"{s} is {rng.choice(['up', 'down', 'degraded'])}.",
        "live": f"{p} lives in {city}.",
        "move": f"{p} moved to {city}.",
        "mem": f"{s} has {rng.choice([16, 32, 64])} GB of memory.",
        "hedge": f"I think {s} uses Python {v}.",
        "staging": f"In staging, {s} uses Python {v}.",
        "left": f"{p} no longer lives in {city}.",
        "owner": f"{s} is managed by {p}.",
    }[kind]


def generate(mesh, n: int = 10, seed: Optional[int] = None) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    srcs = list(mesh.sources.sources) or ["unknown"]
    t = mesh.now()
    out = []
    for _ in range(max(1, min(int(n), 60))):
        t += timedelta(days=rng.choice([0, 0, 1, 2, 5, 14, 30]))
        text, src = _sentence(rng), rng.choice(srcs)
        decs = mesh.ingest(text, src, t.isoformat(timespec="seconds"))
        out.append({"text": text, "source": src, "at": t.date().isoformat(), "decisions": [d.to_dict() for d in decs]})
    return out
