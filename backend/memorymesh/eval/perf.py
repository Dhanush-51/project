"""Throughput / latency benchmark.   python -m memorymesh.perf [N ...]"""

from __future__ import annotations

import random
import sys
import time
from datetime import datetime, timedelta

from memorymesh.core.engine import MemoryMesh
from memorymesh.demo.story import SOURCES
from memorymesh.query import ask

CITIES = ["Paris", "Berlin", "Tokyo", "Austin", "Dublin", "Lima", "Oslo"]


def statements(n: int, seed: int = 1, per_entity: int = 12):
    rng = random.Random(seed)
    n_ent = max(5, n // per_entity)
    t = datetime(2024, 1, 1)
    out = []
    for _ in range(n):
        e = f"Node {rng.randrange(n_ent)}"
        t += timedelta(hours=rng.choice([0, 1, 6, 24, 72]))
        k = rng.choice(["use", "migrate", "host", "status", "mem", "hedge", "ctx"])
        v = rng.choice(["3.9", "3.10", "3.11", "3.12", "3.13"])
        text = {
            "use": f"{e} uses Python {v}.",
            "migrate": f"{e} migrated to Python {v}.",
            "host": f"{e} is hosted in {rng.choice(CITIES)}.",
            "status": f"{e} is {rng.choice(['up', 'down'])}.",
            "mem": f"{e} has {rng.choice([16, 32, 64])} GB of memory.",
            "hedge": f"I think {e} uses Python {v}.",
            "ctx": f"In staging, {e} uses Python {v}.",
        }[k]
        out.append((text, rng.choice([s[0] for s in SOURCES]), t.isoformat(timespec="seconds"), e))
    return out


def run(sizes=(1000, 4000, 16000)) -> list:
    rows = []
    for n in sizes:
        mesh = MemoryMesh()
        for name, tr, kind in SOURCES:
            mesh.sources.register(name, tr, kind)
        data = statements(n)
        t0 = time.perf_counter()
        for text, src, at, _ in data:
            mesh.ingest(text, src, at)
        ing = time.perf_counter() - t0
        ents = list({d[3] for d in data})[:100]
        t0 = time.perf_counter()
        for e in ents:
            ask(mesh, f"What Python version does {e} use?")
        q = (time.perf_counter() - t0) / len(ents) * 1000
        t0 = time.perf_counter()
        for text, src, at, _ in data[-30:]:
            mesh.preview(text, src, at)
        pv = (time.perf_counter() - t0) / 30 * 1000
        rows.append((n, len(mesh.memories), n / ing, ing / n * 1000, q, pv))
    return rows


def main():
    sizes = tuple(int(a) for a in sys.argv[1:]) or (1000, 4000, 16000)
    print(f"{'statements':>10} {'memories':>9} {'ingest/s':>9} {'ms/ingest':>10} {'ask ms':>8} {'preview ms':>11}")
    for n, m, ps, ms, q, pv in run(sizes):
        print(f"{n:>10} {m:>9} {ps:>9.0f} {ms:>10.2f} {q:>8.2f} {pv:>11.2f}")


if __name__ == "__main__":
    main()
